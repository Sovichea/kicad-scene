"""Deterministic outward package escapes with audited, staggered via rows."""
from __future__ import annotations

import copy
import math

from shapely.geometry import Point

from .geometry import audit, constraint_layer, positive, shape, smd_lands, smd_drill_policy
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


def plan_fanout(base, request, protected_nets=(), protected_layers=()):
    """Reserve selected same-side escapes before ordinary branch routing.

    The caller chooses physical pads. Each successful launch is an ordinary
    track and full-stack via; no artificial pads or fake electrical terminals.
    Optional failures remain reported; required failures block board acceptance.
    """
    pad_ids=request["pads"]
    if not isinstance(request.get("id"),str) or not request["id"]:
        raise ValueError("fanout id required")
    if not 1<=len(pad_ids)<=128 or len(set(pad_ids))!=len(pad_ids):
        raise ValueError("invalid fanout pad count")
    pads={p["id"]:p for p in base["pads"]}
    parts={p["id"]:p for p in base["parts"]}
    layer=request["layer"]
    target=request["target_layer"]
    if layer==target or not {layer,target}<=set(base["layers"]) or {layer,target}&set(protected_layers):
        raise ValueError("invalid fanout layer selection")
    width=positive(request["width_mm"])
    vd,dr=positive(request["diameter_mm"]),positive(request["drill_mm"])
    step=positive(request.get("step_mm",.1))
    start=positive(request.get("start_mm",.45))
    stagger=positive(request.get("stagger_mm",.25),True)
    tries=request.get("max_candidates",16)
    if type(tries) is not int or not 1<=tries<=32 or vd<=dr:
        raise ValueError("invalid fanout via or search budget")
    constraints=base.get("constraints") or {}
    min_width=max(constraints.get("track_width_mm") or 0,
                  (constraint_layer(base,layer) or {}).get("min_track_width") or 0)
    if width<min_width-1e-9 or vd<(constraints.get("via_diameter_mm") or 0)-1e-9 or dr<(constraints.get("via_drill_mm") or 0)-1e-9 or (vd-dr)/2<(constraints.get("via_ring_mm") or 0)-1e-9:
        raise ValueError("fanout dimensions below effective manufacturing minimum")
    rows=[]
    for identifier in pad_ids:
        pad=pads.get(identifier)
        if pad is None or pad["drill_mm"] or pad["plated"] or layer not in pad["layers"] or not pad["net"] or pad["net"] in protected_nets:
            raise ValueError(f"invalid or protected fanout pad: {identifier}")
        direction=_directions(pad,parts[pad["part"]],request.get("directions",{}).get(identifier))
        side_coordinate=pad["at"][1] if direction[0] else pad["at"][0]
        rows.append((pad["part"],direction,side_coordinate,identifier,pad))
    rows.sort(key=lambda row:row[:4])
    board=copy.deepcopy(base); reports=[]
    count={}
    lands=smd_lands(base)
    minimum=smd_drill_policy(base)
    minimum=minimum if minimum is not None else 0.0
    for part,direction,_,identifier,pad in rows:
        key=(part,direction)
        rank=count.get(key,0);count[key]=rank+1
        current=audit(board)
        normal=(-direction[1],direction[0])
        net=pad["net"]; launch=None
        # Longer and shorter alternating rows; lateral offsets are secondary.
        for attempt in range(tries):
            distance=start+(rank%2)*stagger+(attempt//3)*step
            shift=(0,step,-step)[attempt%3]
            at=[round(pad["at"][i]+direction[i]*distance+normal[i]*shift,6) for i in range(2)]
            drill=Point(*at).buffer(dr/2,quad_segs=32)
            if any(drill.intersects(g) or drill.distance(g)<minimum-1e-6 for _,g in lands):
                continue
            via_id="fanout:v:"+identifier
            track_id="fanout:t:"+identifier
            if _new_id(board,via_id)!=via_id or _new_id(board,track_id)!=track_id:
                raise ValueError(f"duplicate fanout launch for {identifier}")
            via={"id":via_id,"net":net,"at":at,"diameter_mm":vd,"drill_mm":dr,
                 "layers":list(board["layers"]),"fanout_target_layer":target}
            track={"id":track_id,"net":net,"layer":layer,"a":list(pad["at"]),"b":at,"width_mm":width}
            board["tracks"].append(track);board["vias"].append(via)
            after=audit(board)
            if (not any(f not in current["findings"] for f in after["findings"])
                    and after["baseline_pad_findings"]==current["baseline_pad_findings"]
                    and after["fixed_overlap"]==current["fixed_overlap"]
                    and all(after["nets"][n]==current["nets"][n] for n in base["nets"] if n!=net)):
                launch={"pad":identifier,"net":net,"status":"accepted","via":via_id,"at":at,
                        "target_layer":target,"direction":list(direction)}
                break
            board["tracks"].pop();board["vias"].pop()
        reports.append(launch or {"pad":identifier,"net":net,"status":"blocked",
                                  "reason":"no legal outward launch within candidate budget"})
    ok=all(r["status"]=="accepted" for r in reports)
    # Required blocks are transactional at request level.
    if not ok and request.get("required",True):
        return base,{"id":request["id"],"status":"blocked","pads":reports,"rolled_back":True}
    return board,{"id":request["id"],"status":"accepted" if ok else "partial","pads":reports}
