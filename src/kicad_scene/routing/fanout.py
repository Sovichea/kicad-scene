"""Bounded launch generator, not a complete fanout acceptance proof.

The default launch direction is a heuristic; explicit inward and tangential
choices are supported. Use fanout_audit for simultaneous onward access.
"""
from __future__ import annotations

import copy

from shapely.geometry import Point

from .geometry import audit, constraint_layer, positive, smd_lands, smd_drill_policy
from .group import _new_id


def _directions(pad, part, explicit):
    if explicit is not None:
        if explicit not in ("left","right","up","down"):
            raise ValueError("invalid explicit fanout direction")
        return {"left":(-1,0),"right":(1,0),"up":(0,-1),"down":(0,1)}[explicit]
    dx,dy = (pad["at"][i]-part["origin"][i] for i in range(2))
    if abs(dx)+abs(dy)<1e-8:
        raise ValueError("pad at package origin requires explicit fanout direction")
    return ((1 if dx>0 else -1,0) if abs(dx)>=abs(dy) else (0,1 if dy>0 else -1))


def _dimensions(base, layer, spec):
    width=positive(spec["width_mm"])
    vd,dr=positive(spec["diameter_mm"]),positive(spec["drill_mm"])
    constraints=base.get("constraints") or {}
    min_width=max(constraints.get("track_width_mm") or 0,
                  (constraint_layer(base,layer) or {}).get("min_track_width") or 0)
    if vd<=dr or width<min_width-1e-9 or vd<(constraints.get("via_diameter_mm") or 0)-1e-9 or dr<(constraints.get("via_drill_mm") or 0)-1e-9 or (vd-dr)/2<(constraints.get("via_ring_mm") or 0)-1e-9:
        raise ValueError("fanout dimensions below effective manufacturing minimum or invalid via")
    return width,vd,dr


def _prepare(base, request, protected_nets, protected_layers):
    pad_ids=request["pads"]
    if not isinstance(request.get("id"),str) or not request["id"]:
        raise ValueError("fanout id required")
    if not isinstance(pad_ids,list) or not 1<=len(pad_ids)<=128 or len(set(pad_ids))!=len(pad_ids):
        raise ValueError("invalid fanout pad count")
    pads={p["id"]:p for p in base["pads"]}
    parts={p["id"]:p for p in base["parts"]}
    layer,target=request["layer"],request["target_layer"]
    if layer==target or not {layer,target}<=set(base["layers"]) or {layer,target}&set(protected_layers):
        raise ValueError("invalid fanout layer selection")
    step=positive(request.get("step_mm",.1))
    start=positive(request.get("start_mm",.45))
    stagger=positive(request.get("stagger_mm",.25),True)
    tries=request.get("max_candidates",16)
    if type(tries) is not int or not 1<=tries<=32:
        raise ValueError("invalid fanout search budget")
    shared="pad_dimensions" in request
    if shared:
        dimensions=request["pad_dimensions"]
        if not isinstance(dimensions,dict) or set(dimensions)!=set(pad_ids) or any(k in request for k in ("width_mm","diameter_mm","drill_mm")):
            raise ValueError("shared fanout requires exactly one dimension record per pad")
    else:
        dimensions={p:request for p in pad_ids}
    rows=[]
    for identifier in pad_ids:
        pad=pads.get(identifier)
        if pad is None or pad["drill_mm"] or pad["plated"] or layer not in pad["layers"] or not pad["net"] or pad["net"] in protected_nets:
            raise ValueError(f"invalid or protected fanout pad: {identifier}")
        direction=_directions(pad,parts[pad["part"]],request.get("directions",{}).get(identifier))
        side_coordinate=pad["at"][1] if direction[0] else pad["at"][0]
        dims=_dimensions(base,layer,dimensions[identifier])
        rows.append((pad["part"],direction,side_coordinate,identifier,pad,dims))
    rows.sort(key=lambda row:row[:4])
    count={}; ranked=[]
    for part,direction,_,identifier,pad,dims in rows:
        key=(part,direction)
        rank=count.get(key,0);count[key]=rank+1
        ranked.append((direction,identifier,pad,dims,rank))
    return ranked,(layer,target,start,stagger,step,tries)


def _launch(board, current, row, settings, attempt, lands, minimum):
    direction,identifier,pad,(width,vd,dr),rank=row
    layer,target,start,stagger,step,_=settings
    normal=(-direction[1],direction[0])
    distance=start+(rank%2)*stagger+(attempt//3)*step
    shift=(0,step,-step)[attempt%3]
    at=[round(pad["at"][i]+direction[i]*distance+normal[i]*shift,6) for i in range(2)]
    drill=Point(*at).buffer(dr/2,quad_segs=32)
    if any(drill.intersects(g) or drill.distance(g)<minimum-1e-6 for _,g in lands):
        return None
    via_id="fanout:v:"+identifier
    track_id="fanout:t:"+identifier
    if _new_id(board,via_id)!=via_id or _new_id(board,track_id)!=track_id:
        raise ValueError(f"duplicate fanout launch for {identifier}")
    net=pad["net"]
    via={"id":via_id,"net":net,"at":at,"diameter_mm":vd,"drill_mm":dr,
         "layers":list(board["layers"]),"fanout_target_layer":target}
    track={"id":track_id,"net":net,"layer":layer,"a":list(pad["at"]),"b":at,"width_mm":width}
    board["tracks"].append(track);board["vias"].append(via)
    after=audit(board)
    if (not any(f not in current["findings"] for f in after["findings"])
            and after["baseline_pad_findings"]==current["baseline_pad_findings"]
            and after["fixed_overlap"]==current["fixed_overlap"]
            and all(after["nets"][n]==current["nets"][n] for n in board["nets"] if n!=net)):
        return {"pad":identifier,"net":net,"status":"accepted","via":via_id,"at":at,
                "target_layer":target,"direction":list(direction)},after
    board["tracks"].pop();board["vias"].pop()
    return None


def _shared(base, request, rows, settings, lands, minimum):
    """Find one joint assignment; backtrack real copper under a hard budget."""
    budget=request.get("max_search_states",1024)
    if type(budget) is not int or not 1<=budget<=4096:
        raise ValueError("invalid shared fanout search-state budget")
    board=copy.deepcopy(base); reports=[]
    evaluations=backtracks=depth=0
    def search(index,current):
        nonlocal evaluations,backtracks,depth
        depth=max(depth,index)
        if index==len(rows):
            return True
        for attempt in range(settings[-1]):
            if evaluations>=budget:
                return False
            evaluations+=1
            result=_launch(board,current,rows[index],settings,attempt,lands,minimum)
            if result is None:
                continue
            launch,after=result
            reports.append(launch)
            if search(index+1,after):
                return True
            reports.pop();board["tracks"].pop();board["vias"].pop();backtracks+=1
        return False
    ok=search(0,audit(board))
    report={"id":request["id"],"status":"accepted" if ok else "blocked","shared":True,
            "candidate_evaluations":evaluations,"search_state_budget":budget,
            "backtracks":backtracks,"maximum_allocated_pads":depth,"rolled_back":not ok}
    if ok:
        report["pads"]=reports
        return board,report
    report["reason"]="shared fanout search budget exhausted" if evaluations>=budget else "no complete allocation within per-pad candidate budget"
    report["pads"]=[{"pad":row[1],"net":row[2]["net"],"status":"blocked","reason":report["reason"]} for row in rows]
    return base,report


def plan_fanout(base, request, protected_nets=(), protected_layers=()):
    """Reserve real escapes; per-pad dimensions opt into atomic joint search.

    Legacy uniform requests retain their sequential allocation semantics.
    Shared requests roll back the entire allocation on failure, including
    optional requests. All vias are full-stack; no artificial terminals.
    """
    rows,settings=_prepare(base,request,protected_nets,protected_layers)
    lands=smd_lands(base)
    minimum=smd_drill_policy(base)
    minimum=minimum if minimum is not None else 0.0
    if "pad_dimensions" in request:
        return _shared(base,request,rows,settings,lands,minimum)
    board=copy.deepcopy(base);reports=[]
    for row in rows:
        current=audit(board);launch=None
        for attempt in range(settings[-1]):
            result=_launch(board,current,row,settings,attempt,lands,minimum)
            if result is not None:
                launch,_=result
                break
        reports.append(launch or {"pad":row[1],"net":row[2]["net"],"status":"blocked",
                                  "reason":"no legal outward launch within candidate budget"})
    ok=all(r["status"]=="accepted" for r in reports)
    if not ok and request.get("required",True):
        return base,{"id":request["id"],"status":"blocked","pads":reports,"rolled_back":True}
    return board,{"id":request["id"],"status":"accepted" if ok else "partial","pads":reports}
