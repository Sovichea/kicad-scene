"""Bounded engineering-intent-driven placement of an unrouted inventory.

Produce an unapproved geometry candidate; never mutate connectivity or commit
trial copper. Source poses of explicitly movable components are templates only.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from copy import deepcopy
import json
import math
from pathlib import Path

from shapely.geometry import box
from shapely.strtree import STRtree

from .geometry import audit, clearance, digest, hole_spacing, holes, positive, shape, validate
from .loop_geometry import annotate_loops, loop_metrics, validate_loops
from .placement import moved_board
from .planning import analyze, render_svg
from .preflight import courtyard_overhangs, evaluate


def _unique(values, allowed, label):
    if not isinstance(values, list) or len(values) != len(set(values)) or not set(values) <= set(allowed):
        raise ValueError(f"invalid {label}")
    return set(values)


def _integer(value, low, high, label):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"invalid {label}")
    return value


def _partial(base, parts, pads):
    return {**base, "parts": parts, "pads": pads}


def _same_side(a, b):
    return {a.get("layer"), b.get("layer")} != {"F.Cu", "B.Cu"}


def _compatible(a, b, gap):
    if not _same_side(a[0], b[0]):
        return True
    return (a[1].intersection(b[1]).area <= 1e-8
            and a[1].distance(b[1]) >= gap-1e-8)


def _clusters(parts, pads, selected):
    """Connectivity candidates using explicit clustering nets, not inferred rail names."""
    graph = {r: set() for r in parts}
    by_net = defaultdict(set)
    for pad in pads:
        if pad["net"] in selected:
            by_net[pad["net"]].add(pad["part"])
    for refs in by_net.values():
        for ref in refs:
            graph[ref].update(refs-{ref})
    result, seen = [], set()
    for root in sorted(parts):
        if root in seen:
            continue
        members, pending = set(), [root]
        while pending:
            ref = pending.pop()
            if ref in members:
                continue
            members.add(ref)
            pending.extend(sorted(graph[ref]-members))
        seen.update(members)
        result.append(sorted(members))
    return result


def _check(board, policy):
    validate(board)
    if policy.get("schema") != "pcb-autoplace/1" or policy.get("baseline_digest") != digest(board):
        raise ValueError("invalid or stale automatic placement policy")
    if board["tracks"] or board["vias"] or board["regions"]:
        raise ValueError("automatic placement requires unrouted, unfilled inventory")
    parts = {p["id"]: p for p in board["parts"]}
    anchors = _unique(policy["anchors"], parts, "anchors")
    overhangs=policy.get("anchor_overhangs", {})
    if not isinstance(overhangs,dict) or not set(overhangs)<=anchors:
        raise ValueError("courtyard overhang allowances must identify approved anchors")
    for region in overhangs.values():shape(region)
    movable = policy["movable"]
    if not isinstance(movable, dict) or not movable or set(movable)&anchors or set(movable)|anchors != set(parts):
        raise ValueError("classify every component exactly once as anchor or movable")
    pads = {p["id"]: p for p in board["pads"]}
    for ref, request in movable.items():
        if parts[ref]["fixed"]:
            raise ValueError(f"locked component must be an anchor: {ref}")
        drilled=any(p["part"] == ref and p["drill_mm"] for p in pads.values())
        if drilled and request.get("allow_drilled") is not True:
            raise ValueError(f"drilled component must be an anchor or explicitly movable: {ref}")
        angles = request["angles"]
        if not isinstance(angles, list) or not 1 <= len(angles) <= 4 or len(set(angles)) != len(angles):
            raise ValueError(f"invalid permitted rotations: {ref}")
        if any(type(a) not in (int, float) or not math.isfinite(a) or (a-parts[ref].get("angle", 0))%90 for a in angles):
            raise ValueError(f"noncardinal relative rotation: {ref}")
        if "region_mm" in request:
            shape({"kind": "rect", "bounds": request["region_mm"]})
    clustered=set()
    for cluster in policy.get("clusters", []):
        members=_unique(cluster["members"],parts,"cluster members")
        if not members or clustered&members or cluster["root"] not in members:
            raise ValueError("empty, overlapping or rootless engineering cluster")
        clustered|=members
        if "bounds_mm" in cluster:
            shape({"kind":"rect","bounds":cluster["bounds_mm"]})
    chosen = _unique(policy.get("cluster_nets", []), board["nets"], "clustering nets")
    weights = policy.get("net_weights", {})
    if not set(weights) <= set(board["nets"]):
        raise ValueError("unknown weighted net")
    for v in weights.values():
        positive(v, True)
    for link in policy.get("critical_links", []):
        ids = link["pads"]
        if len(ids) != 2 or len(set(ids)) != 2 or not set(ids)<=set(pads):
            raise ValueError("invalid critical pad pair")
        positive(link["max_distance_mm"])
        positive(link.get("weight", 1), True)
    validate_loops(policy.get("critical_loops", []), pads)
    for area in policy.get("placement_keepouts", []):
        shape(area["shape"])
        if not area.get("sides") or not set(area["sides"]) <= {"F.Cu", "B.Cu"}:
            raise ValueError("invalid placement keepout sides")
    positive(policy["grid_mm"])
    positive(policy["courtyard_gap_mm"], True)
    positive(policy["outline_margin_mm"], True)
    _integer(policy.get("beam_width", 4), 1, 16, "beam width")
    _integer(policy.get("max_pose_evaluations", 50000), 1, 200000, "pose budget")
    _integer(policy.get("max_grid_poses_per_part", 4096), 1, 16384, "grid pose budget")
    _integer(policy.get("routing_candidates", 3), 1, 16, "routing candidate budget")
    return parts, pads, anchors, chosen


def _grid(region, step, angles, limit):
    x,y,X,Y = region
    nx,ny = math.floor((X-x)/step+1e-8)+1, math.floor((Y-y)/step+1e-8)+1
    if nx*ny*len(angles)>limit:
        raise ValueError("placement grid exceeds per-part budget; narrow region or increase grid spacing")
    for ix in range(nx):
        for iy in range(ny):
            for angle in sorted(angles):
                yield {"origin": [round(x+ix*step,6),round(y+iy*step,6)], "angle": angle%360}


def _pose_inventory(base, part, owned, request, policy):
    outline=shape(base["outline"])
    region=request.get("region_mm", list(outline.bounds))
    # Assembly margin is applied to the full courtyard; fixed edge connectors
    # remain exact anchors and may have intentionally different margins.
    interior=outline.buffer(-policy["outline_margin_mm"])
    # Only transformation inputs are copied for every pose. Preserve all
    # original native metadata in the returned full-board candidate.
    small={k:base[k] for k in ("outline","rules","layers","keepouts")}
    small.update(constraints=base.get("constraints"),tuning_windows=base.get("tuning_windows",[]),nets=base["nets"],parts=[part],pads=owned,vias=[])
    reserved=[(r["sides"],shape(r["shape"])) for r in policy.get("placement_keepouts", [])]
    cluster=next((c for c in policy.get("clusters",[]) if part["id"] in c["members"] and "bounds_mm" in c),None)
    if cluster:
        area=shape({"kind":"rect","bounds":cluster["bounds_mm"]})
        interior=interior.intersection(area)
        region=[max(region[0],area.bounds[0]),max(region[1],area.bounds[1]),min(region[2],area.bounds[2]),min(region[3],area.bounds[3])]
        if region[0]>=region[2] or region[1]>=region[3]:
            return []
    poses=[]
    for pose in _grid(region, policy["grid_mm"], request["angles"], policy.get("max_grid_poses_per_part",4096)):
        try:
            trial=moved_board(small,{part["id"]:pose},{part["id"]},allow_drilled=request.get("allow_drilled") is True)
        except ValueError:
            continue
        p=trial["parts"][0]; envelope=shape(p["envelope"])
        if not interior.covers(envelope):
            continue
        if any((p.get("layer") in sides or p.get("layer") not in {"F.Cu","B.Cu"}) and envelope.intersects(g) for sides,g in reserved):
            continue
        drilled=holes(trial)
        if any(not interior.covers(g) for _,g,_ in drilled):
            continue
        poses.append((p,envelope,[(q,shape(q["shape"])) for q in trial["pads"]],drilled))
    return poses


def _query_window(geometry, distance):
    # STRtree.query without a predicate uses bounding boxes only. Construct
    # the same conservative broad-phase window without buffering detailed
    # copper outlines or circular drills on every candidate comparison.
    x,y,X,Y=geometry.bounds
    return box(x-distance,y-distance,X+distance,Y+distance)


def _pad_compatible(base, p, q):
    a,g=p; b,h=q
    if not set(a["layers"])&set(b["layers"]):
        return True
    # Even same-net pads on different components must not overlap by accident.
    d=g.distance(h)
    if d<1e-7:
        return False
    if a["net"]==b["net"] and a["net"] is not None:
        return True
    return all(d>=clearance(base,a["net"],b["net"],l)-1e-5 for l in set(a["layers"])&set(b["layers"]))


def _score(parts, pads, policy):
    """Explicit critical distance plus weighted local net spans, no area term."""
    by_id={p["id"]:p for p in pads}
    by_net=defaultdict(list)
    for pad in pads:
        if pad["net"] is not None:
            by_net[pad["net"]].append(pad)
    critical=0.
    for link in policy.get("critical_links",[]):
        a,b=link["pads"]
        if a not in by_id or b not in by_id:
            continue
        d=math.dist(by_id[a]["at"],by_id[b]["at"])
        if d>link["max_distance_mm"]+1e-8:
            return None
        critical+=link.get("weight",1)*d
    span=0.
    for n, row in by_net.items():
        if len({p["part"] for p in row})<2:
            continue
        # Bounding-box half perimeter is a cheap connectivity surrogate.
        # Multi-terminal nets are not interpreted as high-priority buses.
        span+=policy.get("net_weights",{}).get(n,1)*sum(max(p["at"][i] for p in row)-min(p["at"][i] for p in row) for i in range(2))
    # Inversion count for distinct two-terminal nets between placed parts.
    origins={p["id"]:p["origin"] for p in parts}; bundles=defaultdict(list)
    for row in by_net.values():
        if len(row)==2 and row[0]["part"]!=row[1]["part"]:
            a,b=sorted(row,key=lambda p:p["part"]); bundles[a["part"],b["part"]].append((a,b))
    inversions=0
    for (a,b),rows in bundles.items():
        if len(rows)<2:continue
        x,y=origins[a];X,Y=origins[b]; length=math.hypot(X-x,Y-y)
        if length<1e-8:continue
        transverse=(-(Y-y)/length,(X-x)/length)
        project=lambda p:sum(v*w for v,w in zip(p["at"],transverse))
        left=sorted(rows,key=lambda row:(project(row[0]),row[0]["id"]))
        right=[project(r[1]) for r in left]
        inversions+=sum(a>b+1e-8 for i,a in enumerate(right) for b in right[i+1:])
    loops = loop_metrics(pads, policy.get("critical_loops", []))
    if any(not loop["within_limits"] for loop in loops):
        return None
    return sum(loop["score"] for loop in loops),critical,inversions,span


def _order(parts,pads,anchors,movable,policy):
    nets=defaultdict(set)
    for p in pads.values():
        if p["net"] is not None:nets[p["part"]].add(p["net"])
    critical={p for link in policy.get("critical_links",[]) for p in (pads[i]["part"] for i in link["pads"])}
    critical.update(pads[i]["part"] for loop in policy.get("critical_loops", []) for i in loop["pads"])
    roots={c["root"] for c in policy.get("clusters",[])}
    done=set(anchors); remaining=set(movable); order=[]
    while remaining:
        attached=set().union(*(nets[r] for r in done)) if done else set()
        ref=min(remaining,key=lambda r:(-int(r in roots),-int(r in critical),-len(nets[r]&attached),-len(nets[r]),-shape(parts[r]["envelope"]).area,r))
        order.append(ref);remaining.remove(ref);done.add(ref)
    return order


def place(board,policy,kernel=None):
    parts,pads,anchors,cluster_nets=_check(board,policy)
    if any(k.get('blocks_footprints') or k.get('owner_footprint') in policy['movable']
           for k in board['keepouts']):
        raise ValueError('native footprint placement rules or movable keepout owners require manual verification')
    owned=defaultdict(list)
    for p in pads.values():owned[p["part"]].append(p)
    order=_order(parts,pads,anchors,policy["movable"],policy)
    fixed=[parts[r] for r in sorted(anchors)];fixed_pads=[p for p in board["pads"] if p["part"] in anchors]
    initial=_partial(board,fixed,fixed_pads)
    initial_check=audit({**initial,"rules":{**initial["rules"],"strict_pad_checks":True}})
    if any(initial_check[k] for k in ("findings","baseline_pad_findings","fixed_overlap")):
        raise ValueError("anchor geometry has unresolved conflicts")
    outside, authorized_overhangs=courtyard_overhangs(initial,policy.get("anchor_overhangs"))
    if outside:
        raise ValueError(f"anchor courtyard outside board: {', '.join(outside)}")
    for p in fixed:
        envelope=shape(p["envelope"])
        if any((p.get("layer") in r["sides"] or p.get("layer") not in {"F.Cu","B.Cu"}) and envelope.intersects(shape(r["shape"])) for r in policy.get("placement_keepouts",[])):
            raise ValueError(f"anchor intersects placement keepout: {p['id']}")
        if any(p["id"] in c["members"] and "bounds_mm" in c and not shape({"kind":"rect","bounds":c["bounds_mm"]}).covers(envelope) for c in policy.get("clusters",[])):
            raise ValueError(f"anchor outside engineering cluster: {p['id']}")
    start_score=_score(fixed,fixed_pads,policy)
    if start_score is None:raise ValueError("fixed anchors violate critical pad distance or loop limits")
    # State holds real geometries and no original placeholder pads.
    beam=[(start_score,fixed,fixed_pads)]
    attempts=0; budget=policy.get("max_pose_evaluations",50000); stages=[]
    width=policy.get("beam_width",4)
    failure=None
    for ref in order:
        candidates=_pose_inventory(board,parts[ref],owned[ref],policy["movable"][ref],policy)
        next_beam=[]; valid=0
        for _, existing, existing_pads in beam:
            existing_shapes=[(p,shape(p["envelope"])) for p in existing]
            existing_copper=[(p,shape(p["shape"])) for p in existing_pads]
            copper_index=STRtree([g for _,g in existing_copper])
            c=board.get("constraints") or {}
            max_gap=max(board["rules"]["clearance_mm"],c.get("clearance_mm") or 0,
                        *board["rules"]["net_clearance_mm"].values(),*c.get("net_clearance_mm",{}).values(),
                        *(v.get("clearance") or 0 for v in c.get("layers",{}).values()))
            drilled=holes(_partial(board,existing,existing_pads))
            drill_index=STRtree([g for _,g,_ in drilled])
            envelope_index=STRtree([g for _,g in existing_shapes])
            gap=policy["courtyard_gap_mm"]
            drill_gap=board["rules"].get("smd_drill_clearance_mm",board["rules"]["hole_clearance_mm"])
            hole_gap=hole_spacing(board)
            for p,env,pad_shapes,new_drills in candidates:
                if attempts>=budget:break
                attempts+=1
                if not all(_compatible((p,env),existing_shapes[int(j)],gap) for j in envelope_index.query(_query_window(env,gap+1e-8))):continue
                if not all(_pad_compatible(board,a,existing_copper[int(j)]) for a in pad_shapes
                           for j in copper_index.query(_query_window(a[1],max_gap+1e-5))):continue
                if any(g.distance(drilled[int(j)][1])<drill_gap-1e-5 or g.intersects(drilled[int(j)][1]) for _,g in pad_shapes for j in drill_index.query(_query_window(g,drill_gap+1e-5))):continue
                if any(g.distance(drilled[int(j)][1])<hole_gap-1e-5 or g.intersects(drilled[int(j)][1]) for _,g,_ in new_drills for j in drill_index.query(_query_window(g,hole_gap+1e-5))):continue
                if any(g.distance(existing_copper[int(j)][1])<drill_gap-1e-5 or g.intersects(existing_copper[int(j)][1]) for _,g,_ in new_drills for j in copper_index.query(_query_window(g,drill_gap+1e-5))):continue
                ps=existing+[p];qs=existing_pads+[q for q,_ in pad_shapes]
                score=_score(ps,qs,policy)
                if score is None:continue
                valid+=1
                # Keep only the bounded best states; explicit stable tie break.
                key=(score,tuple((q["id"],*q["origin"],q.get("angle",0)) for q in ps))
                next_beam.append((key,ps,qs))
                next_beam.sort(key=lambda row:row[0])
                del next_beam[width:]
            if attempts>=budget:break
        stages.append({"ref":ref,"legal_template_poses":len(candidates),"valid_extensions":valid,"retained":len(next_beam)})
        if not next_beam:
            failure=f"{'pose budget exhausted' if attempts>=budget else 'no legal bounded pose'}: {ref}";break
        beam=[(key[0],ps,qs) for key,ps,qs in next_beam]
    report={"schema":"pcb-autoplace-report/1","baseline_digest":digest(board),"policy_digest":digest(policy),
            "anchors":sorted(anchors),"authorized_courtyard_overhangs":authorized_overhangs,"placement_order":order,"cluster_candidates":_clusters(parts,board["pads"],cluster_nets),
            "engineering_clusters":deepcopy(policy.get("clusters",[])),"stages":stages,"pose_evaluations":attempts,"pose_budget":budget,"candidate_trials":[],"production_approved":False}
    if failure:
        report.update(status="blocked",reason=failure,candidate_digest=None)
        return None,report
    complete=[]
    for score,ps,qs in beam:
        by_part={p["id"]:p for p in ps};by_pad={p["id"]:p for p in qs}
        candidate=deepcopy(_partial(board,[by_part[p["id"]] for p in board["parts"]],[by_pad[p["id"]] for p in board["pads"]]))
        # Strict independent audit before any expensive routing trial.
        check=deepcopy(candidate);check["rules"]["strict_pad_checks"]=True
        findings=audit(check)
        if any(findings[k] for k in ("findings","baseline_pad_findings","fixed_overlap")):
            continue
        complete.append((score,candidate))
    if not complete:
        report.update(status="blocked",reason="no complete candidate passes strict geometry audit",candidate_digest=None)
        return None,report
    winner=None; best=None; winning_evidence=None
    for score,candidate in complete[:policy.get("routing_candidates",3)]:
        row={"candidate_digest":digest(candidate),"geometric_score":list(score),"critical_loops":loop_metrics(candidate["pads"],policy.get("critical_loops",[])),"poses":{p["id"]:{"origin":p["origin"],"angle":p.get("angle",0)} for p in candidate["parts"]}}
        rank=(1,0,0,*score)
        if "preflight" in policy:
            p=deepcopy(policy["preflight"]);p["baseline_digest"]=digest(candidate)
            p["outline"]["anchor_overhangs"]=deepcopy(policy.get("anchor_overhangs",{}))
            trial,evidence=evaluate(candidate,p,kernel)
            row["preflight"]=evidence
            rank=({"candidate_connected":0,"marginal_or_untested":1,"geometry_conflict":2}[evidence["status"]],
                  -evidence["joined_links_trial"],len(trial["vias"]),*score)
        report["candidate_trials"].append(row)
        if best is None or rank<best:
            best=rank;winner=candidate;winning_evidence=row.get("preflight")
    report.update(status="candidate",candidate_digest=digest(winner),routing_tested="preflight" in policy,
                  selected_preflight_status=winning_evidence["status"] if winning_evidence else None,
                  remaining_limitations=["Bounded cardinal placement; drilled moves require explicit permission.","No automatic schematic remap, side change, native DRC or electrical acceptance.","Open or untested routing remains subject to engineering review; no trial copper is committed."])
    return winner,report


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry");parser.add_argument("--policy",required=True)
    parser.add_argument("--candidate",required=True);parser.add_argument("--report",required=True);parser.add_argument("--svg",required=True)
    parser.add_argument("--trial-svg",help="private diagnostic copper SVG; requires preflight policy")
    args=parser.parse_args(argv)
    paths=[Path(getattr(args,k)) for k in ("geometry","policy","candidate","report","svg")]
    trial_path=Path(args.trial_svg) if args.trial_svg else None
    if trial_path:paths.append(trial_path)
    if len({p.resolve() for p in paths})!=len(paths):parser.error("input and output paths must differ")
    if any(p.exists() for p in paths[2:]):parser.error("output paths must not already exist")
    policy=json.loads(paths[1].read_text(encoding="utf-8"))
    if trial_path and "preflight" not in policy:parser.error("--trial-svg requires preflight policy")
    candidate,report=place(json.loads(paths[0].read_text(encoding="utf-8")),policy)
    paths[3].write_text(json.dumps(report,indent=2,allow_nan=False)+"\n")
    if candidate is None:return 2
    paths[2].write_text(json.dumps(candidate,indent=2,allow_nan=False)+"\n")
    screening=analyze(candidate)
    x,y,X,Y=shape(candidate["outline"]).bounds
    svg=render_svg(candidate,screening).replace("</svg>",f'<text x="{x}" y="{y-(Y-y)*.02}" font-size="{max(X-x,Y-y)*.016}">Outline bounds: {X-x:.2f} x {Y-y:.2f} mm; candidate only</text>\n</svg>')
    paths[4].write_text(annotate_loops(svg,candidate["pads"],policy.get("critical_loops",[])),encoding="utf-8")
    if trial_path:
        from .checkpoint import checkpoint_state, render_review
        preflight=deepcopy(policy["preflight"]);preflight["baseline_digest"]=digest(candidate);preflight["outline"]["anchor_overhangs"]=deepcopy(policy.get("anchor_overhangs",{}))
        trial,evidence=evaluate(candidate,preflight)
        expected=next(r["preflight"]["trial_digest"] for r in report["candidate_trials"] if r["candidate_digest"]==digest(candidate))
        if evidence["trial_digest"]!=expected:raise ValueError("diagnostic trial was not reproducible")
        trial_path.write_text(render_review(trial,checkpoint_state(candidate,trial)).replace("Routing checkpoint |","Private automatic placement trial |"),encoding="utf-8")
    return 0


if __name__=="__main__":
    raise SystemExit(main())
