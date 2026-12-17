"""Gate a single route-style proposal against two fresh native KiCad DRC reports."""
import argparse
from collections import Counter
import hashlib
import json
from itertools import pairwise
from pathlib import Path

from shapely.ops import unary_union

from kicad_scene import sexpr
from kicad_scene.pcb_model import load


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(report, key):
    return Counter(json.dumps(r, sort_keys=True) for r in report[key])


def segments(tree):
    ids = [sexpr.value(r, "uuid") for r in sexpr.child_all(tree, "segment")]
    if not all(ids) or len(set(ids)) != len(ids):
        raise ValueError("native segment UUIDs missing or ambiguous")
    return dict(zip(ids, sexpr.child_all(tree, "segment")))


def track_keys(records, tree):
    nets = {r[1]: r[2] for r in sexpr.child_all(tree, "net") if len(r) == 3}
    return Counter((nets.get(n,n), sexpr.value(r,"layer"), float(sexpr.value(r,"width")),
                    tuple(sorted(tuple(map(float,sexpr.child(r,k)[1:])) for k in ("start","end"))))
                   for r in records if (n:=sexpr.value(r,"net")) is not None)


def validate(base,candidate,base_drc,candidate_drc,witness,permitted_fills=()):
    reports=[json.loads(p.read_text()) for p in (base_drc,candidate_drc)]
    if any(r.get("coordinate_units")!="mm" for r in reports) or reports[0]["kicad_version"]!=reports[1]["kicad_version"]:
        raise ValueError("native DRC reports use different versions or unexpected units")
    for key in ("included_severities","ignored_checks"):
        if sorted(map(repr,reports[0][key]))!=sorted(map(repr,reports[1][key])):
            raise ValueError("native DRC options differ")
    for r in reports:
        if r["unconnected_items"] or r["schematic_parity"]:
            raise ValueError("opens or schematic parity issues")
    if rows(reports[0],"violations") != rows(reports[1],"violations"):
        raise ValueError("native DRC findings changed")
    evidence=json.loads(witness.read_text())
    if evidence["input_sha256"]!=digest(base):
        raise ValueError("baseline board does not match the exact audited input")
    change=evidence["witnesses"][0]
    before,after=map(sexpr.parse_file,(base,candidate))
    a,b=map(segments,(before,after))
    removes=set(a)-set(b)
    if removes!=set(change["removed"]) or any(a[k]!=b[k] for k in a.keys()&b.keys()):
        raise ValueError("changed retained or unauthorized segments")
    expected=Counter((change["net"],change["layer"],change["width_mm"],
                      tuple(sorted((tuple(u),tuple(v))))) for u,v in pairwise(change["new"]))
    if track_keys((b[k] for k in b.keys()-a.keys()),after)!=expected:
        raise ValueError("added track geometry does not match selected witness")
    def protected(tree):
        # Fill geometry is checked separately below; preserve every zone setting and contour.
        def authored(rec):
            if rec[0]=="zone":
                return [c for c in rec if not (isinstance(c,list) and c[0] in {"filled_polygon","fill_segments"})]
            return rec
        return Counter(repr(authored(r)) for r in tree[1:] if isinstance(r,list)
                       and r[0] not in {"segment","generator","generator_version"})
    if protected(before)!=protected(after):
        raise ValueError("native footprint/via/outline/zone definition or settings changed")
    first,last=map(load,(base,candidate))
    fills=defaultdict_for_fills(first),defaultdict_for_fills(last)
    fill_delta={}
    for key in fills[0].keys() | fills[1].keys():
        geom=lambda d: unary_union(d.get(key,[]))
        difference=geom(fills[0]).symmetric_difference(geom(fills[1]))
        if difference.is_empty:
            continue
        if key not in permitted_fills:
            raise ValueError(f"protected fill changed for {key}")
        fill_delta[str(key)]=difference.area
    return dict(baseline_sha256=digest(base),candidate_sha256=digest(candidate),
                opens=0,parity=0,inherited_findings=len(reports[0]["violations"]),
                removed_tracks=len(removes),added_tracks=sum(expected.values()),allowed_fill_changes_mm2=fill_delta)


def defaultdict_for_fills(board):
    result={}
    for o in board.copper_objects():
        if o.kind=="zone":
            for layer in o.layers:
                result.setdefault((layer,o.net),[]).append(o.geometry)
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("baseline","candidate","baseline_drc","candidate_drc","witness"):
        p.add_argument(name,type=Path)
    p.add_argument("--allow-fill-change",nargs=2,action="append",default=[],metavar=("LAYER","NET"))
    s=p.parse_args()
    try:
        out=validate(s.baseline,s.candidate,s.baseline_drc,s.candidate_drc,s.witness,
                     {tuple(a) for a in s.allow_fill_change})
    except (KeyError,IndexError,OSError,ValueError) as exc:
        p.error(str(exc))
    print(json.dumps(out,indent=2))


if __name__=="__main__":
    main()
