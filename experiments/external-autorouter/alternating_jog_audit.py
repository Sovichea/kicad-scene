"""Screen ordinary routed nets for independently checkable, length-neutral cleanup."""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import pairwise
import json
import math
from pathlib import Path
import re
import uuid

from shapely.geometry import Point
from shapely.ops import unary_union
from shapely.strtree import STRtree

from kicad_scene import sexpr
from kicad_scene.pcb_model import load
from kicad_scene.track_geometry import track_copper

EPS = 1e-7
ESCAPE_MM = .4


def turn(a, b, c):
    u, v = (b[0]-a[0], b[1]-a[1]), (c[0]-b[0], c[1]-b[1])
    return math.degrees(math.atan2(u[0]*v[1]-u[1]*v[0], u[0]*v[0]+u[1]*v[1]))


def octilinear_routes(a, b):
    """Sample axis / diagonal / axis stations; include both end positions."""
    total = [abs(y-x) for x,y in zip(a,b)]
    maj = 0 if total[0] >= total[1] else 1
    diag, spare = total[1-maj], total[maj]-total[1-maj]
    if min(diag,spare) <= EPS:
        yield a,b
        return
    direction = 1 if b[maj] >= a[maj] else -1
    for step in range(21):
        first,last = list(a),list(b)
        first[maj] = round(a[maj]+direction*spare*step/20,6)
        last[maj] = round(first[maj]+direction*diag,6)
        points = a,tuple(first),tuple(last),b
        yield tuple(p for i,p in enumerate(points) if i == 0 or points[i-1] != p)


def native_rows(path, nets, layer):
    tree = sexpr.parse_file(path)
    names = {r[1]:r[2] for r in sexpr.child_all(tree,"net") if len(r)==3}
    for row in sexpr.child_all(tree,"segment"):
        n = sexpr.value(row,"net")
        n = names.get(n,n)
        if n in nets and sexpr.value(row,"layer")==layer:
            yield (n,*(tuple(map(float,sexpr.child(row,k)[1:])) for k in ("start","end")),
                   float(sexpr.value(row,"width")),sexpr.value(row,"uuid"))


def candidate_windows(rows, inc):
    seen = set()
    for i,(net,a,b,width,ident) in enumerate(rows):
        for size in (3,4,5):
            for p,q in ((a,b),(b,a)):
                pts, indexes = [p,q],[i]
                while len(indexes)<size:
                    follow = [r for r in inc[net,pts[-1]] if r[0]!=indexes[-1]]
                    if len(follow)!=1 or follow[0][0] in indexes or rows[follow[0][0]][3]!=width:
                        break
                    j,q = follow[0]
                    indexes.append(j)
                    pts.append(q)
                if len(indexes)!=size:
                    continue
                key=tuple(sorted(indexes))
                if key in seen:
                    continue
                seen.add(key)
                lens = [math.dist(x,y) for x,y in pairwise(pts)]
                angles = [turn(*pts[j:j+3]) for j in range(size-1)]
                middle=lens[1:-1]
                if (all(44.75<=abs(x)<=45.25 for x in angles)
                    and all(x*y<0 for x,y in pairwise(angles))
                    and sum(middle)<=1.25 and max(middle)<=.8 and min(middle)<=.5):
                    yield net,width,pts,indexes,sum(lens)


def witness(path, nets, layer, minimum, edge_clearance, refill_nets):
    board = load(path)
    if board.unsupported or not board.outline_closed or board.outline is None:
        raise ValueError("unsupported native geometry")
    if not set(refill_nets) <= {z.net for z in board.zones if not z.is_keepout and layer in z.layers}:
        raise ValueError("refill allowance must name existing unrelated zones on the selected layer")
    edge = board.outline.buffer(-edge_clearance)
    rows = list(native_rows(path,nets,layer))
    ids = {r[-1] for r in rows}
    if nets-{r[0] for r in rows} or None in ids or len(ids)!=len(rows):
        raise ValueError("selected native tracks missing or their UUIDs are not unique")
    objects = [o for o in board.copper_objects() if layer in o.layers and
               (o.kind in {"track","pad","via"} or (o.kind=="zone" and o.net not in refill_nets))]
    indexed = {o.id:o for o in objects}
    if not ids <= indexed.keys():
        raise ValueError("unrepresented selected copper")
    spatial=STRtree([o.geometry for o in objects])
    rule_areas=[z.outline for z in board.zones if layer in z.layers and z.is_keepout
                and z.keepout.get("tracks","not_allowed")!="allowed"]
    if any(g is None for g in rule_areas):
        raise ValueError("unrepresented track keepout")
    inc=defaultdict(list)
    for i,(n,a,b,_,_) in enumerate(rows):
        inc[n,a].append((i,b))
        inc[n,b].append((i,a))

    def after(net,p,last):
        rest=[r for r in inc[net,p] if r[0]!=last]
        return rest[0] if len(rest)==1 else None

    def nearby(g,radius):
        envelope = g.buffer(radius+EPS) if radius else g
        return (objects[j] for j in spatial.query(envelope))

    hits,screened=[],[]
    for n,width,pts,indexes,length in candidate_windows(rows,inc):
        remove={rows[j][-1] for j in indexes}
        old=unary_union([indexed[i].geometry for i in sorted(remove)])
        reasons=Counter()
        screened.append(dict(net=n,old=pts,rejection_counts=reasons))
        allowed=set(remove)
        directions,ends=[],[]
        for end,adj,i in ((pts[0],pts[1],indexes[0]),(pts[-1],pts[-2],indexes[-1])):
            outer=after(n,end,i)
            if outer is not None and outer[0] not in indexes:
                allowed.add(rows[outer[0]][-1])
                retained=after(n,outer[1],outer[0])
                if retained is not None and retained[0] not in indexes:
                    ident=rows[retained[0]][-1]
                    contact=old.intersection(indexed[ident].geometry)
                    if not contact.is_empty and Point(end).buffer(2*width).covers(contact):
                        allowed.add(ident)
                directions.append(outer[1])
                ends.append(set())
            elif len(inc[n,end])==1:
                anchors={o.id for o in nearby(Point(end),0)
                         if o.net==n and o.kind in {"pad","via"} and o.geometry.covers(Point(end))}
                if not anchors:
                    break
                allowed.update(anchors)
                ends.append(anchors)
                directions.append(tuple(2*a-b for a,b in zip(end,adj)))
            else:
                break
        if len(ends)!=2:
            reasons["unknown-endpoint-attachment"]+=1
            continue

        def undesired_contact(g,o):
            return o.net==n and o.id not in allowed and (g.intersects(o.geometry)
                or (o.kind in {"pad","via"} and g.distance(o.geometry)<ESCAPE_MM-EPS))

        if any(undesired_contact(old,o) for o in nearby(old,ESCAPE_MM)):
            reasons["same-net-attachment-or-launch"]+=1
            continue
        for new in octilinear_routes(pts[0],pts[-1]):
            lens=[math.dist(a,b) for a,b in pairwise(new)]
            if len(new)<2 or len(new)>len(indexes) or min(lens)<width-EPS:
                reasons["short-segment-or-no-reduction"]+=1
                continue
            if abs(sum(lens)-length)>1e-5:
                reasons["length-change"]+=1
                continue
            signs=(abs(turn(directions[0],*new[:2])),abs(turn(*new[-2:],directions[1])))
            if any(a>(.25 if endpoint else 45.25) for a,endpoint in zip(signs,ends)):
                reasons["terminal-heading"]+=1
                continue
            geom=unary_union([track_copper(dict(net=n,layer=layer,a=a,b=b,width_mm=width)) for a,b in pairwise(new)])
            if not edge.covers(geom) or any(area.intersects(geom) for area in rule_areas):
                reasons["edge-or-keepout"]+=1
                continue
            diff=old.symmetric_difference(geom)
            if any(diff.distance(indexed[i].geometry)<ESCAPE_MM-EPS for end in ends for i in end):
                reasons["terminal-copper-changed"]+=1
                continue
            if any(undesired_contact(geom,o) or (o.net!=n and geom.distance(o.geometry)<minimum-EPS)
                   for o in nearby(geom,max(minimum,ESCAPE_MM))):
                reasons["foreign-clearance-or-same-net-touch"]+=1
                continue
            hits.append(dict(net=n,layer=layer,width_mm=width,old=pts,new=new,
                             removed=sorted(remove),clearance_mm=minimum))
            break
    return dict(alternating_windows=len(screened),witnesses=hits,screened=screened)


def materialize(text, change):
    chunks=re.split(r"(?m)(?=^\t\([a-z_]+\b)",text)
    remove=set(change["removed"])
    kept, matched=[],[]
    for chunk in chunks:
        m=re.search(r'\(uuid "([^"]+)"\)',chunk) if chunk.startswith("\t(segment") else None
        if m and m[1] in remove:
            matched.append(m[1])
        else:
            kept.append(chunk)
    if sorted(matched)!=sorted(remove):
        raise ValueError("native segment UUID missing, non-unique or formatted differently")
    names={r[2]:r[1] for r in sexpr.child_all(sexpr.parse(text),"net") if len(r)==3}
    net=names.get(change["net"],json.dumps(change["net"],ensure_ascii=False))
    new=[]
    for a,b in pairwise(change["new"]):
        ident=uuid.uuid5(uuid.NAMESPACE_URL,"scene-alt-jog:"+json.dumps((change["removed"],a,b)))
        new.append(f'\t(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width {change["width_mm"]}) '
                   f'(layer {json.dumps(change["layer"])}) (net {net}) (uuid "{ident}"))\n')
    return "".join(kept).rstrip()[:-1]+"".join(new)+")\n"


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("board",type=Path)
    ap.add_argument("--net",action="append",required=True,help="Explicit ordinary signals only; exclude timing/power/RF.")
    ap.add_argument("--layer",required=True)
    ap.add_argument("--minimum",type=float,required=True)
    ap.add_argument("--edge-clearance",type=float,required=True)
    ap.add_argument("--refill-net",action="append",default=[])
    ap.add_argument("--first-candidate",type=Path,help="Write at most one witnessed edit; fails if file exists.")
    args=ap.parse_args()
    if any(not math.isfinite(x) or x<=0 for x in (args.minimum,args.edge_clearance)) or set(args.net)&set(args.refill_net):
        ap.error("invalid thresholds or selected net also listed as refill")
    try:
        raw=args.board.read_bytes()
        report=witness(args.board,set(args.net),args.layer,args.minimum,args.edge_clearance,set(args.refill_net))
        report["input_sha256"]=hashlib.sha256(raw).hexdigest()
        if args.first_candidate:
            if not report["witnesses"]:
                raise ValueError("no witnessed shortcut; candidate not written")
            candidate=materialize(raw.decode(),report["witnesses"][0])
            with args.first_candidate.open("x",encoding="utf-8") as out:
                out.write(candidate)
            report["output_sha256"]=hashlib.sha256(candidate.encode()).hexdigest()
    except (ValueError,OSError) as exc:
        ap.error(str(exc))
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    main()
