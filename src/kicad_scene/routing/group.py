"""Atomic ordered signal groups: shared corridor, explicit symmetric transitions.

Geometry-only routing. The single-layer corridor uses the existing kernel;
multilayer centerlines are explicitly supplied by the caller. No impedance
synthesis, reference-change capacitor synthesis, or SI qualification.
"""
from __future__ import annotations

from ..track_geometry import accordion_amplitude, accordion_dimensions, accordion_train_dimensions, arc_meander, arc_parameters, track_centerline, track_copper, track_length, track_tangent

import copy
import math

import numpy as np
from shapely import intersects_xy
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from .geometry import audit, clearance, constraint_layer, copper, digest, holes, positive, shape, xy
from .kernel import load_kernel
from .transaction import compact
from .tuning_windows import obstacles as tuning_obstacles, group_windows, window_owners as tuning_owners


def _unit(a, b):
    length = math.dist(a, b)
    if length < 1e-9:
        raise ValueError("zero length group centerline segment")
    return [(b[i]-a[i])/length for i in range(2)]


def _normal(a, b):
    x, y = _unit(a, b)
    return [-y, x]


def _add(a, b, scale):
    return [round(a[i]+b[i]*scale, 6) for i in range(2)]


def _mid(points):
    return [sum(p[i] for p in points)/len(points) for i in range(2)]


def group_nets(spec):
    return {m["net"] for m in spec["members"]}


def validate_group(board, spec, protected_nets=(), protected_layers=()):
    members = spec["members"]
    if not isinstance(spec.get("id"), str) or not spec["id"]:
        raise ValueError("group id is required")
    nets = group_nets(spec)
    if not 2 <= len(members) <= 8 or len(nets) != len(members):
        raise ValueError("group requires 2 to 8 distinct member nets")
    if not nets <= set(board["nets"]) or nets & set(protected_nets):
        raise ValueError("unknown or protected group net")
    pads = {p["id"]: p for p in board["pads"]}
    for member in members:
        if member["from"] == member["to"]:
            raise ValueError("group terminals must differ")
        for key in ("from", "to"):
            pad = pads.get(member[key])
            if pad is None or pad["net"] != member["net"]:
                raise ValueError("group terminal does not belong to member net")
    width, gap = positive(spec["width_mm"]), positive(spec["gap_mm"])
    positive(spec["max_skew_mm"], True)
    spacing = spec.get("pair_spacing")
    if spacing is not None:
        if len(members)!=2 or not isinstance(spacing,dict) or set(spacing)!={"max_gap_mm","max_separated_mm"}:
            raise ValueError("pair_spacing requires two members, max_gap_mm and max_separated_mm")
        if positive(spacing["max_gap_mm"])<gap:
            raise ValueError("pair maximum gap below minimum gap")
        positive(spacing["max_separated_mm"], True)
    if spec.get("max_length_mm") is not None:
        positive(spec["max_length_mm"])
    layers = spec.get("allowed_layers")
    if not layers or len(set(layers)) != len(layers) or not set(layers) <= set(board["layers"]) or set(layers) & set(protected_layers):
        raise ValueError("invalid group allowed layers")
    constraints = board.get("constraints") or {}
    for layer in layers:
        minimum = max(constraints.get("track_width_mm") or 0,
                      (constraint_layer(board,layer) or {}).get("min_track_width") or 0)
        if width < minimum-1e-9:
            raise ValueError("group width below effective layer minimum")
        for n in nets:
            for m in nets-{n}:
                if gap < clearance(board,n,m,layer)-1e-9:
                    raise ValueError("group gap below effective clearance")
    if spec.get("sections") is None and len(layers) != 1:
        raise ValueError("automatic group search requires one layer; supply explicit multilayer sections")
    access = spec.get("access_points")
    if access is not None:
        if spec.get("sections") is not None or not isinstance(access, dict) or set(access) != {"from", "to"}:
            raise ValueError("access_points require automatic routing and two explicit anchors")
        xy(access["from"]); xy(access["to"])
        outline = shape(board["outline"])
        if any(not outline.covers(Point(*access[k])) for k in ("from", "to")) or math.dist(access["from"],access["to"])<1e-6:
            raise ValueError("invalid group access anchors")
    if type(spec.get("require_all_terminals",False)) is not bool:
        raise ValueError("require_all_terminals must be boolean")
    escape_width = positive(spec.get("escape_width_mm", width))
    for layer in layers:
        minimum = max(constraints.get("track_width_mm") or 0,
                      (constraint_layer(board,layer) or {}).get("min_track_width") or 0)
        if escape_width < minimum-1e-9:
            raise ValueError("escape width below effective layer minimum")
    for member in members:
        escapes = member.get("escapes", {})
        if not isinstance(escapes,dict) or not set(escapes)<= {"from","to"}:
            raise ValueError("invalid group escape keys")
        for points in escapes.values():
            if not isinstance(points,list) or len(points)>32:
                raise ValueError("invalid escape waypoint budget")
            for point in points:
                xy(point)
        auxiliary = member.get("auxiliary", [])
        if not isinstance(auxiliary,list) or len(auxiliary)>16:
            raise ValueError("invalid auxiliary branch budget")
        for branch in auxiliary:
            a,b = pads.get(branch["from"]),pads.get(branch["to"])
            layer = branch["layer"]
            if a is None or b is None or a is b or a["net"]!=member["net"] or b["net"]!=member["net"] or layer not in layers or layer not in a["layers"] or layer not in b["layers"]:
                raise ValueError("invalid auxiliary pad or layer")
            bw=positive(branch.get("width_mm",escape_width))
            minimum=max(constraints.get("track_width_mm") or 0,
                        (constraint_layer(board,layer) or {}).get("min_track_width") or 0)
            if bw<minimum-1e-9:
                raise ValueError("auxiliary width below effective layer minimum")
            positive(branch["max_length_mm"])
            points=branch.get("points",[])
            if not isinstance(points,list) or len(points)>32:
                raise ValueError("invalid auxiliary waypoint budget")
            for point in points:
                xy(point)
    ref = spec.get("reference")
    if ref is not None:
        if ref["net"] not in board["nets"] or ref["net"] in nets:
            raise ValueError("invalid reference net")
        if not set(layers) <= set(ref["layers"]):
            raise ValueError("missing reference-layer mapping")
        for layer in layers:
            if ref["layers"][layer] not in board["layers"] or ref["layers"][layer] == layer:
                raise ValueError("invalid reference layer")
        positive(ref["max_uncovered_mm"], True)
    group_windows(board,spec)
    return pads


def _automatic_center(board, spec, pads, kernel):
    """Search an inflated corridor on one layer, with exact terminal midpoint anchors."""
    layer = spec["allowed_layers"][0]
    members = spec["members"]
    start = _mid([pads[m["from"]]["at"] for m in members])
    end = _mid([pads[m["to"]]["at"] for m in members])
    # The coupled trunk may start outside a dense package/connector pad row.
    # The generator still connects every real pad to its offset anchor and
    # the ordinary group geometry/spacing/skew gates cover those escapes.
    access = spec.get("access_points")
    if access is not None:
        start,end = access["from"],access["to"]
    if math.dist(start,end)<1e-6:
        return None
    step = positive(spec.get("grid_mm", .1))
    if step > .25:
        raise ValueError("group grid exceeds 0.25 mm")
    max_cells = spec.get("max_cells", 250000)
    if type(max_cells) is not int or not 4 <= max_cells <= 500000:
        raise ValueError("invalid group cell budget")
    extent = shape(board["outline"]).bounds
    bounds = spec.get("region_mm", list(extent))
    shape({"kind":"rect","bounds":bounds})
    x0,y0,x1,y1 = bounds
    W,H = math.floor((x1-x0)/step+1e-8)+1, math.floor((y1-y0)/step+1e-8)+1
    if W<2 or H<2 or W*H>max_cells:
        return None
    width, gap = spec["width_mm"], spec["gap_mm"]
    radius = ((len(members)-1)*(width+gap)+width)/2
    # A 90-degree miter needs a larger conservative envelope than a straight line.
    radius *= math.sqrt(2)
    nets = group_nets(spec)
    excluded = {m[k] for m in members for k in ("from","to")}
    obstacles = [
        geometry.buffer(radius+max(clearance(board,n,other,layer) for n in nets)+.015)
        for identifier,other,geometry,_,_ in copper(board)[layer] if identifier not in excluded
    ]
    obstacles += [shape(k["shape"]).buffer(radius+.015) for k in board["keepouts"] if layer in k["layers"]]
    obstacles += [g.buffer(radius+.015) for g in tuning_obstacles(board,layer,owners=nets)]
    npth = {p["id"] for p in board["pads"] if p["drill_mm"] and not p["plated"]}
    obstacles += [g.buffer(radius+board["rules"]["hole_clearance_mm"]+.015)
                  for identifier,g,_ in holes(board) if identifier in npth]
    edge = max(board["rules"]["edge_clearance_mm"], (board.get("constraints") or {}).get("edge_clearance_mm") or 0,
               (constraint_layer(board,layer) or {}).get("min_edge_clearance") or 0)
    X,Y = x0+step*np.arange(W)[None,:], y0+step*np.arange(H)[:,None]
    def mark(g):
        return intersects_xy(g,X,Y)
    masks = np.ones((3,H,W),np.uint8)
    masks[0] = mark(unary_union(obstacles)) | ~mark(shape(board["outline"]).buffer(-edge-radius-.015))
    def grid(p):
        return round((p[0]-x0)/step),round((p[1]-y0)/step)
    sx,sy = grid(start); tx,ty = grid(end)
    if not (0<=sx<W and 0<=sy<H and 0<=tx<W and 0<=ty<H) or masks[0,sy,sx] or masks[0,ty,tx]:
        return None
    buf = np.zeros(20000,np.int32)
    costs = np.array([1,1,1.65,30,12,5,3],np.float32)
    count = kernel.corridor_multi(masks,np.zeros((H,W),np.uint8),W,H,sx,sy,0,tx,ty,0,0,buf,len(buf),costs)
    if count<2:
        return None
    points = [[round(x0+(int(q)%W)*step,6),round(y0+(int(q)//W)*step,6)] for q in buf[:count]]
    points = compact(points)
    # Replace snapped endpoints, not extra short segments that reverse direction.
    points[0],points[-1] = start,end
    return [{"layer":layer,"points":points}]


def _offset(points, distance, start_distance=None, end_distance=None, taper=0):
    """Mitered offset, with optional straight symmetric via-pitch taper."""
    if len(points)<2:
        raise ValueError("group section needs at least two points")
    points = [list(xy(p)) for p in points]
    normals = [_normal(a,b) for a,b in zip(points,points[1:])]
    out = []
    start_distance = distance if start_distance is None else start_distance
    end_distance = distance if end_distance is None else end_distance
    needs_start,needs_end = abs(start_distance-distance)>1e-8,abs(end_distance-distance)>1e-8
    if needs_start and (taper<=0 or math.dist(points[0],points[1])<=taper+1e-6):
        raise ValueError("insufficient straight entry for via taper")
    if needs_end and (taper<=0 or math.dist(points[-2],points[-1])<=taper+1e-6):
        raise ValueError("insufficient straight exit for via taper")
    if len(points)==2 and needs_start and needs_end and math.dist(*points)<=2*taper+1e-6:
        raise ValueError("overlapping transition tapers")
    out.append(_add(points[0],normals[0],start_distance))
    if needs_start:
        out.append(_add(_add(points[0],_unit(points[0],points[1]),taper),normals[0],distance))
    for i in range(1,len(points)-1):
        a,b = normals[i-1],normals[i]
        dot = sum(a[j]*b[j] for j in range(2))
        if dot < -1e-7:
            raise ValueError("group bend exceeds 90 degrees")
        out.append(_add(points[i],[a[j]+b[j] for j in range(2)],distance/(1+dot)))
    if needs_end:
        out.append(_add(_add(points[-1],_unit(points[-1],points[-2]),taper),normals[-1],distance))
    out.append(_add(points[-1],normals[-1],end_distance))
    return compact(out)


def _transition_settings(board,spec,sections):
    count = len(sections)-1
    if not count:
        return None
    t = spec.get("transitions") or {}
    if len(spec["members"])!=2 or t.get("type")!="through" or type(t.get("max_transitions")) is not int or count>t["max_transitions"]:
        raise ValueError("multilayer group requires bounded paired through-via policy")
    if t.get("return_topology")!="GSSG" or not spec.get("reference"):
        raise ValueError("multilayer group requires explicit same-net GSSG reference policy")
    vd,dr = positive(t["diameter_mm"]),positive(t["drill_mm"])
    pitch = positive(t["pitch_mm"])
    ground_spacing = positive(t["ground_spacing_mm"])
    positive(t.get("taper_mm",0),True)
    if vd<=dr or pitch<vd or ground_spacing<vd:
        raise ValueError("invalid transition via dimensions or pitch")
    c=board.get("constraints") or {}
    if vd<(c.get("via_diameter_mm") or 0)-1e-9 or dr<(c.get("via_drill_mm") or 0)-1e-9 or (vd-dr)/2<(c.get("via_ring_mm") or 0)-1e-9:
        raise ValueError("transition via below effective manufacturing minimum")
    for a,b in zip(sections,sections[1:]):
        if a["layer"]==b["layer"] or a["points"][-1]!=b["points"][0]:
            raise ValueError("transition sections must join at one center on different layers")
        u,v = _unit(*a["points"][-2:]),_unit(*b["points"][:2])
        if math.dist(u,v)>1e-6:
            raise ValueError("transition requires straight symmetric entry and exit")
    # Physical stub length is zero for an outer-to-outer through transition.
    # Inner-layer transitions need actual z coordinates and a separate SI model.
    outer={board["layers"][0],board["layers"][-1]}
    if any(s["layer"] not in outer for s in sections):
        raise ValueError("through-via group transition supports outer layers only")
    return t


def _new_id(board,prefix):
    occupied = {o["id"] for key in ("pads","tracks","vias","regions") for o in board[key]}
    while prefix in occupied:
        prefix += ":"
    return prefix


def _emit(board,net,layer,points,width,prefix):
    for i,(a,b) in enumerate(zip(points,points[1:])):
        if math.dist(a,b)>1e-7:
            board["tracks"].append({"id":_new_id(board,f"{prefix}:{i}"),"net":net,"layer":layer,
                                    "a":list(a),"b":list(b),"width_mm":width})


def _via(board,net,at,t,prefix):
    identifier=_new_id(board,prefix)
    board["vias"].append({"id":identifier,"net":net,"at":at,"diameter_mm":t["diameter_mm"],
                          "drill_mm":t["drill_mm"],"layers":list(board["layers"])})
    return identifier


def _spacing_ok(board,spec,tracks):
    by_id={x["id"]:x for x in board["tracks"]}
    width,gap=spec["width_mm"],spec["gap_mm"]
    for i,n in enumerate(tracks):
        for m in list(tracks)[i+1:]:
            for layer in spec["allowed_layers"]:
                def member_geometry(net):
                    return unary_union([track_copper(by_id[t])
                                        for t in tracks[net] if by_id[t]["layer"]==layer])
                a,b=member_geometry(n),member_geometry(m)
                if not a.is_empty and not b.is_empty and a.distance(b)<gap-1e-5:
                    return False
    return True


def pair_spacing_measurement(board, spec, tracks):
    """Length of each main path outside the declared same-layer proximity band.

    Compare each track centerline against the opposite member's actual copper
    expanded by the allowed edge gap and this track's radius. Auxiliary branches
    are excluded. Proximity is not parallelism, field coupling or impedance.
    """
    policy=spec.get("pair_spacing")
    if policy is None:
        return None
    by_id={t["id"]:t for t in board["tracks"]}
    nets=[m["net"] for m in spec["members"]]
    members={n:[by_id[i] for i in tracks[n]] for n in nets}
    copper_by_layer={}
    for net in nets:
        for layer in spec["allowed_layers"]:
            copper_by_layer[net,layer]=unary_union([
                track_copper(t)
                for t in members[net] if t["layer"]==layer])
    measured={}
    for net,other in (nets,nets[::-1]):
        total=separated=0.0
        for track in members[net]:
            line=track_centerline(track)
            total+=track_length(track)
            band=copper_by_layer[other,track["layer"]].buffer(
                policy["max_gap_mm"]+track["width_mm"]/2+1e-5,quad_segs=32)
            separated+=line.difference(band).length*track_length(track)/line.length
        measured[net]={"path_mm":total,"separated_mm":separated,
                       "within_band_mm":max(0.,total-separated)}
    return {"max_gap_mm":policy["max_gap_mm"],"max_separated_mm":policy["max_separated_mm"],
            "members":measured,
            "pass":all(m["separated_mm"]<=policy["max_separated_mm"]+1e-5 for m in measured.values()),
            "scope":"main-path same-layer geometric proximity only; not electrical coupling or impedance"}


def _tune(board,spec,tracks,lengths,escape_ids=()):
    """Insert rounded accordion meanders in explicitly authorized space."""
    options=spec.get("tuning")
    if not options:
        return board,tracks,lengths,[]
    max_amplitude=positive(options["max_amplitude_mm"])
    min_leg=positive(options.get("min_leg_mm",.3))
    reservations=group_windows(board,spec)
    region=shape({"kind":"rect","bounds":options["region_mm"]}) if not reservations else None
    attempts=options.get("max_attempts",24)
    if type(attempts) is not int or not 1<=attempts<=64:
        raise ValueError("invalid tuning attempt budget")
    reference=options.get("layer")
    if reference is not None and reference not in spec["allowed_layers"]:
        raise ValueError("invalid tuning layer")
    board=copy.deepcopy(board);tracks=copy.deepcopy(tracks);lengths=dict(lengths)
    history=[]
    for _ in range(attempts):
        remaining_cells=attempts-sum(row["cells"] for row in history)
        if remaining_cells<=0:
            break
        net=min(lengths,key=lambda n:(lengths[n],n))
        mismatch=max(lengths.values())-lengths[net]
        if mismatch<=spec["max_skew_mm"]+1e-6:
            break
        existing=audit(board)
        eligible=[t for t in board["tracks"] if t["id"] in tracks[net] and t["id"] not in escape_ids
                  and "mid" not in t
                  and ":tune:" not in t["id"]
                  and (reference is None or t["layer"]==reference)]
        eligible.sort(key=lambda t:(-math.dist(t["a"],t["b"]),t["id"]))
        accepted=False
        for t in eligible:
            a,b=t["a"],t["b"];length=math.dist(a,b)
            u=_unit(a,b)
            choices=[]
            def add_choices(w, usable, lo, hi):
                separation = w.get('leg_separation_mm') if w else options.get('leg_separation_mm')
                ratio = w.get('corner_radius_ratio',1.) if w else options.get('corner_radius_ratio',1.)
                limit = min(max_amplitude,w['amplitude_mm']) if w else max_amplitude
                leg = max(min_leg,w['min_leg_mm']) if w else min_leg
                # Prefer fewer cells, but try smaller consecutive cells when
                # the high-amplitude alternative does not fit the actual lane.
                for cells in range(1,remaining_cells+1):
                    amp = accordion_amplitude(mismatch/cells,limit,separation,ratio)
                    radius,span,extra = accordion_train_dimensions(amp,separation,ratio,cells)
                    if extra < mismatch-1e-6:
                        continue
                    low=max(lo,leg);high=min(hi-span,length-span-leg)
                    if high>=low:
                        choices.extend((low+(high-low)*f,amp,leg,usable,w,separation,ratio,cells) for f in (.5,.3,.7))
            if reservations:
                axis='x' if abs(u[1])<1e-8 else 'y' if abs(u[0])<1e-8 else None
                line=LineString([a,b])
                for w,g in reservations:
                    if 'sweep_radius_mm' in w or 'partner_net' in w or w['net']!=net or w['layer']!=t['layer'] or w['axis']!=axis:
                        continue
                    usable=g.buffer(-w['guard_mm'])
                    crossing=line.intersection(usable.buffer(-t['width_mm']/2))
                    if crossing.geom_type!='LineString' or crossing.is_empty:
                        continue
                    lo,hi=sorted(line.project(Point(q)) for q in (crossing.coords[0],crossing.coords[-1]))
                    add_choices(w,usable,lo,hi)
            else:
                add_choices(None,region,0,length)
            for offset,trial_amplitude,leg,trial_region,window,separation,ratio,cells in choices:
                min_radius=max(t['width_mm']/2,positive(options.get('min_radius_mm',t['width_mm']/2)),
                               window.get('min_radius_mm',0) if window else 0,
                               (t['width_mm']+window['self_gap_mm'])/2 if window else t['width_mm']/2)
                radius,span,_=accordion_train_dimensions(trial_amplitude,separation,ratio,cells)
                if radius < min_radius-1e-9:
                    continue
                if offset<leg or length-offset-span<leg:
                    continue
                first=_add(a,u,offset);last=_add(first,u,span)
                for sign in (-1,1):
                    pieces=arc_meander(first,u,sign,trial_amplitude,separation,ratio,cells)
                    pieces=[{**p,'width_mm':t['width_mm']} for p in pieces]
                    # Use the same serialized endpoints for the entry/exit.
                    first,last=pieces[0]['a'],pieces[-1]['b']
                    tuned=unary_union([track_copper(p) for p in pieces])
                    if not trial_region.covers(tuned):
                        continue
                    if window and any(identifier!=t['id'] and other==net and tuned.distance(g)<window['self_gap_mm']-1e-6
                                      for identifier,other,g,_,_ in copper(board)[t['layer']]):
                        continue
                    candidate=copy.deepcopy(board)
                    candidate["tracks"]=[x for x in candidate["tracks"] if x["id"]!=t["id"]]
                    position=len(candidate["tracks"])
                    detour=[{'a':a,'b':first,'width_mm':t['width_mm']},*pieces,
                            {'a':last,'b':b,'width_mm':t['width_mm']}]
                    for index,piece in enumerate(detour):
                        suffix="lead-in" if index==0 else "lead-out" if index==len(detour)-1 else f"cell-{index}"
                        candidate['tracks'].append({**piece,'net':net,'layer':t['layer'],
                            'id':_new_id(candidate,f"{t['id']}:tune:{suffix}")})
                    updated={**tracks,net:[x for x in tracks[net] if x!=t["id"]]+[x["id"] for x in candidate["tracks"][position:]]}
                    if not _spacing_ok(candidate,spec,updated):
                        continue
                    result=audit(candidate)
                    if (result["findings"]!=existing["findings"] or result["baseline_pad_findings"]!=existing["baseline_pad_findings"]
                            or result["fixed_overlap"]!=existing["fixed_overlap"] or result["nets"]!=existing["nets"]):
                        continue
                    added=sum(track_length(p) for p in detour)-length
                    lengths[net]+=added
                    board,tracks=candidate,updated
                    history.append({"net":net,"replaced_track":t["id"],"added_mm":added,"style":"semicircular" if abs(trial_amplitude-2*radius)<1e-9 and abs((separation if separation is not None else trial_amplitude)-2*radius)<1e-9 else "rounded_accordion",
                                    "arc_radius_mm":radius,"amplitude_mm":trial_amplitude,
                                    "leg_separation_mm":separation if separation is not None else trial_amplitude,"corner_radius_ratio":ratio,
                                    "cells":cells,"train_span_mm":span,
                                    **({"reservation_id":window["id"]} if window else {})})
                    accepted=True
                    break
                if accepted:
                    break
            if accepted:
                break
        if not accepted:
            break
    return board,tracks,lengths,history


def _blocked(base,spec,reason):
    return base,{"id":spec["id"],"status":"blocked","reason":reason,"candidate_digest":digest(base)}


def route_group(base,spec,kernel=None,protected_nets=(),protected_layers=()):
    """Generate all members together; never leave a partial group on failure."""
    pads=validate_group(base,spec,protected_nets,protected_layers)
    before=audit(base)
    sections=copy.deepcopy(spec.get("sections"))
    if sections is None:
        sections=_automatic_center(base,spec,pads,kernel or load_kernel())
    if not sections:
        return _blocked(base,spec,"no legal shared corridor within search budget")
    if len(sections)>9:
        raise ValueError("group section budget exceeded")
    for section in sections:
        if section["layer"] not in spec["allowed_layers"] or len(section["points"])<2:
            raise ValueError("invalid group section")
        if len(section["points"])>20000:
            raise ValueError("group point budget exceeded")
        for p in section["points"]:
            xy(p)
    for m in spec["members"]:
        if sections[0]["layer"] not in pads[m["from"]]["layers"] or sections[-1]["layer"] not in pads[m["to"]]["layers"]:
            raise ValueError("group endpoint not on section layer")
    try:
        t=_transition_settings(base,spec,sections)
        board=copy.deepcopy(base)
        width,gap=spec["width_mm"],spec["gap_mm"]
        pitch=width+gap
        lengths={}
        tracks={}
        escape_ids=[]
        transition_rows=[]
        for index,m in enumerate(spec["members"]):
            n=m["net"]; rank=index-(len(spec["members"])-1)/2
            total=0.; member_tracks=[]
            for j,section in enumerate(sections):
                transition_pitch=t["pitch_mm"]*rank if t else None
                path=_offset(section["points"],rank*pitch,
                             transition_pitch if j else None,
                             transition_pitch if j<len(sections)-1 else None,
                             t.get("taper_mm",0) if t else 0)
                ew=spec.get("escape_width_mm",width)
                escapes=m.get("escapes",{})
                # Keep the old compact path for implicit equal-width escapes.
                # Explicit paths keep the width change at the trunk anchor.
                start_escape = j==0 and ("from" in escapes or ew!=width)
                end_escape = j==len(sections)-1 and ("to" in escapes or ew!=width)
                first=compact([pads[m["from"]]["at"],*escapes.get("from",[]),path[0]]) if start_escape else []
                last=compact([path[-1],*escapes.get("to",[]),pads[m["to"]]["at"]]) if end_escape else []
                if j==0 and not start_escape:
                    path=compact([pads[m["from"]]["at"],*path])
                if j==len(sections)-1 and not end_escape:
                    path=compact([*path,pads[m["to"]]["at"]])
                full=compact([*first,*path,*last])
                if not LineString(full).is_simple:
                    return _blocked(base,spec,"member path self-intersects")
                start=len(board["tracks"])
                for side,points,tw in (("from",first,ew),("trunk",path,width),("to",last,ew)):
                    if len(points)<2:
                        continue
                    position=len(board["tracks"])
                    _emit(board,n,section["layer"],points,tw,f"group:{spec['id']}:{index}:{j}:{side}")
                    if side!="trunk":
                        escape_ids.extend(x["id"] for x in board["tracks"][position:])
                member_tracks.extend(x["id"] for x in board["tracks"][start:])
                total+=LineString(full).length
                if j<len(sections)-1:
                    at=path[-1]
                    via_id=_via(board,n,at,t,f"group:{spec['id']}:via:{index}:{j}")
                    if index==0:
                        transition_rows.append({"from_layer":section["layer"],"to_layer":sections[j+1]["layer"],
                                                "signal_vias":[],"return_vias":[]})
                    transition_rows[j]["signal_vias"].append(via_id)
            lengths[n]=total
            tracks[n]=member_tracks
        if t:
            for j,row in enumerate(transition_rows):
                section=sections[j]; center=section["points"][-1]
                normal=_normal(*section["points"][-2:])
                distance=t["pitch_mm"]/2+t["ground_spacing_mm"]
                for sign in (-1,1):
                    row["return_vias"].append(_via(board,spec["reference"]["net"],_add(center,normal,sign*distance),t,
                                                   f"group:{spec['id']}:return:{j}:{sign}"))
        board,tracks,lengths,tuning=_tune(board,spec,tracks,lengths,escape_ids)
        skew=max(lengths.values())-min(lengths.values())
        if skew>spec["max_skew_mm"]+1e-6:
            return _blocked(base,spec,f"group skew {skew:.6f} mm exceeds limit")
        if spec.get("max_length_mm") is not None and max(lengths.values())>spec["max_length_mm"]+1e-6:
            return _blocked(base,spec,"group path length exceeds limit")
        if not _spacing_ok(board,spec,tracks):
            return _blocked(base,spec,"group track spacing below requested gap")
        pair_spacing=pair_spacing_measurement(board,spec,tracks)
        if pair_spacing is not None and not pair_spacing["pass"]:
            return _blocked(base,spec,"pair separated length exceeds budget")
        after=audit(board)
        if any(x not in before["findings"] for x in after["findings"]) or after["baseline_pad_findings"]!=before["baseline_pad_findings"] or after["fixed_overlap"]!=before["fixed_overlap"]:
            return _blocked(base,spec,"independent geometry audit rejected group")
        for m in spec["members"]:
            if not any({m["from"],m["to"]}<=set(g) for g in after["nets"][m["net"]]["groups"]):
                return _blocked(base,spec,"group terminal connectivity failed")
        if any(after["nets"][n]!=before["nets"][n] for n in base["nets"] if n not in group_nets(spec) and n!=(spec.get("reference") or {}).get("net")):
            return _blocked(base,spec,"unrelated connectivity changed")
        auxiliary=[]
        for index,m in enumerate(spec["members"]):
            for k,branch in enumerate(m.get("auxiliary",[])):
                n=m["net"]
                # Attach only to a terminal already connected to the trunk.
                if not any({m["from"],branch["to"]}<=set(g) for g in after["nets"][n]["groups"]):
                    return _blocked(base,spec,"auxiliary attachment not connected to trunk")
                points=compact([pads[branch["from"]]["at"],*branch.get("points",[]),pads[branch["to"]]["at"]])
                if len(points)<2 or not LineString(points).is_simple or LineString(points).length>branch["max_length_mm"]+1e-6:
                    return _blocked(base,spec,"auxiliary path invalid or exceeds length limit")
                pos=len(board["tracks"])
                _emit(board,n,branch["layer"],points,branch.get("width_mm",spec.get("escape_width_mm",width)),f"group:{spec['id']}:{index}:aux:{k}")
                ids=[x["id"] for x in board["tracks"][pos:]]
                candidate_audit=audit(board)
                if (candidate_audit["findings"]!=after["findings"] or candidate_audit["baseline_pad_findings"]!=after["baseline_pad_findings"] or candidate_audit["fixed_overlap"]!=after["fixed_overlap"] or any(candidate_audit["nets"][q]!=after["nets"][q] for q in base["nets"] if q!=n) or not any({m["from"],branch["from"],branch["to"]}<=set(g) for g in candidate_audit["nets"][n]["groups"])):
                    return _blocked(base,spec,"auxiliary geometry or connectivity rejected")
                after=candidate_audit
                auxiliary.append({"net":n,"index":k,"tracks":ids,"length_mm":LineString(points).length})
        all_tracks={n:list(ids) for n,ids in tracks.items()}
        for branch in auxiliary:
            all_tracks[branch["net"]].extend(branch["tracks"])
        if not _spacing_ok(board,spec,all_tracks):
            return _blocked(base,spec,"auxiliary spacing below requested gap")
        if spec.get("require_all_terminals",False) and any(after["nets"][n]["components"]>1 for n in group_nets(spec)):
            return _blocked(base,spec,"unconnected group terminals remain")
        report={"id":spec["id"],"status":"accepted","lengths_mm":lengths,"skew_mm":skew,
                "tracks":tracks,"escape_tracks":escape_ids,"auxiliary":auxiliary,"transitions":transition_rows,"tuning":tuning,"candidate_digest":digest(board),
                "scope":"group geometry only; outer-to-outer through vias have equal vertical lengths and no unused barrel; no impedance or SI claim"}
        if pair_spacing is not None:
            report["pair_spacing"]=pair_spacing
        return board,report
    except ValueError as error:
        return _blocked(base,spec,str(error))


def verify_reference(board,spec,report,*,require_final=False):
    """Recheck reference projection and GSSG copper contact after plane generation."""
    if report["status"] not in ("accepted","incomplete") or not spec.get("reference") or "tracks" not in report:
        return report
    ref=spec["reference"]; issues=[]; coverage={}; provisional=False
    from .geometry import region_copper
    actual_regions = list(region_copper(board, actual=True))
    planes={}
    for layer,reference in ref["layers"].items():
        polygons=[]
        for r in board["regions"]:
            if r["net"]!=ref["net"] or r["layer"]!=reference:
                continue
            if r.get("fill_status") in ("generated","stored"):
                polygons.extend(shape(p["shape"]) for p in r.get("fills",[]) if "shape" in p)
            elif r.get("fill_status")=="unfilled":
                polygons.extend(g for z, _, g in actual_regions if z["id"] == r["id"])
            elif r.get("fill_status")=="provisional" and not require_final:
                polygons.append(shape(r["shape"])); provisional=True
        planes[layer]=unary_union(polygons)
        if planes[layer].is_empty:
            issues.append(f"missing reference copper for {layer}")
    tracks={x["id"]:x for x in board["tracks"]}
    vias={x["id"]:x for x in board["vias"]}
    all_tracks={n:list(ids) for n,ids in report["tracks"].items()}
    for branch in report.get("auxiliary",[]):
        all_tracks[branch["net"]].extend(branch["tracks"])
    for n,ids in all_tracks.items():
        uncovered=0.
        for identifier in ids:
            if identifier not in tracks:
                issues.append(f"group track missing: {identifier}"); continue
            track=tracks[identifier]
            line=track_centerline(track)
            uncovered+=line.difference(planes[track["layer"]]).length*track_length(track)/line.length
        coverage[n]=uncovered
        if uncovered>ref["max_uncovered_mm"]+1e-6:
            issues.append(f"{n}: reference projection exceeds limit")
    for row in report["transitions"]:
        for identifier in row["return_vias"]:
            via=vias.get(identifier)
            if via is None:
                issues.append(f"missing ground return via {identifier}");continue
            land=Point(*via["at"]).buffer(via["diameter_mm"]/2)
            for layer in (row["from_layer"],row["to_layer"]):
                if land.intersection(planes[layer]).area<1e-8:
                    issues.append(f"{identifier}: no contact with reference copper for {layer}")
    result={**report,"reference":{"uncovered_mm":coverage,"issues":issues,
                                  "evidence":"provisional" if provisional else "stored/generated"}}
    result["status"]="incomplete" if issues else "accepted"
    return result


def audit_group(board,spec,report,*,require_final=False):
    """Reconstruct each emitted path from real board geometry and via records.

    The report supplies object IDs, not authoritative lengths or dimensions.
    This is a geometry acceptance gate, separate from an impedance model.
    """
    if "tracks" not in report:
        return report
    pads=validate_group(board,spec)
    tracks={t["id"]:t for t in board["tracks"]}
    vias={v["id"]:v for v in board["vias"]}
    issues=[];lengths={}
    rows=report.get("transitions",[])
    expected=(spec.get("sections") or [])
    if expected and len(rows)!=len(expected)-1:
        issues.append("transition count differs from intent")
    t=spec.get("transitions") or {}
    if rows and (not t or not spec.get("reference") or len(spec["members"])!=2):
        return {**report,"status":"blocked","group_audit_issues":["unexpected transitions"]}
    tol=1e-5
    def equal(a,b):
        return abs(a-b)<=tol
    for j,row in enumerate(rows):
        if expected and j<len(expected)-1 and (row["from_layer"],row["to_layer"])!=(expected[j]["layer"],expected[j+1]["layer"]):
            issues.append("transition layer sequence differs from intent")
        signal=[vias.get(v) for v in row["signal_vias"]]
        returns=[vias.get(v) for v in row["return_vias"]]
        if len(signal)!=2 or len(returns)!=2 or any(v is None for v in signal+returns):
            issues.append("missing paired signal/return via")
            continue
        if any(v["net"]!=m["net"] for v,m in zip(signal,spec["members"])) or any(v["net"]!=spec["reference"]["net"] for v in returns):
            issues.append("transition via net mismatch")
        if any(not equal(v["diameter_mm"],t["diameter_mm"]) or not equal(v["drill_mm"],t["drill_mm"])
               or v["layers"]!=board["layers"] for v in signal+returns):
            issues.append("transition via geometry mismatch")
        if not equal(math.dist(signal[0]["at"],signal[1]["at"]),t["pitch_mm"]):
            issues.append("signal via pitch mismatch")
        center=_mid([v["at"] for v in signal])
        if math.dist(signal[0]["at"],signal[1]["at"])<tol:
            issues.append("coincident signal vias")
            continue
        axis=_unit(signal[0]["at"],signal[1]["at"])
        expected_ground=[_add(center,axis,sign*(t["pitch_mm"]/2+t["ground_spacing_mm"])) for sign in (-1,1)]
        actual_ground=sorted(tuple(v["at"]) for v in returns)
        if any(math.dist(a,b)>tol for a,b in zip(actual_ground,sorted(tuple(p) for p in expected_ground))):
            issues.append("GSSG return-via asymmetry")
        for layer in (row["from_layer"],row["to_layer"]):
            tangents=[]
            for via in signal:
                adjacent=[]
                for identifier in report["tracks"].get(via["net"],[]):
                    track=tracks.get(identifier)
                    if not track or track["layer"]!=layer:
                        continue
                    for start,end in ((track["a"],track["b"]),(track["b"],track["a"])):
                        if math.dist(start,via["at"])<=tol:
                            adjacent.append(track_tangent(track,at_start=start==track["a"]))
                if len(adjacent)!=1:
                    issues.append("transition has missing or multiple entry/exit tracks")
                    break
                tangents.append(adjacent[0])
            if len(tangents)==2:
                a,b=tangents
                reflected=[a[i]-2*sum(a[k]*axis[k] for k in range(2))*axis[i] for i in range(2)]
                if math.dist(reflected,b)>.02:
                    issues.append("transition entry/exit is not symmetric")
    escape_ids=set(report.get("escape_tracks",[]))
    actual_escape_ids={t["id"] for t in board["tracks"]
                       if t["id"].startswith(f"group:{spec['id']}:")
                       and t["id"].split(":")[-2] in ("from","to")}
    if escape_ids!=actual_escape_ids:
        issues.append("escape track inventory differs from geometry")
    all_tracks={n:list(ids) for n,ids in report["tracks"].items()}
    declared={(m["net"],k):(m,b) for m in spec["members"] for k,b in enumerate(m.get("auxiliary",[]))}
    seen_branches=set()
    for row in report.get("auxiliary",[]):
        key=(row["net"],row["index"])
        if key not in declared or key in seen_branches:
            issues.append("unexpected or duplicate auxiliary branch")
            continue
        seen_branches.add(key)
        member,branch=declared[key]
        points=compact([pads[branch["from"]]["at"],*branch.get("points",[]),pads[branch["to"]]["at"]])
        expected_segments=list(zip(points,points[1:]))
        records=[tracks.get(i) for i in row["tracks"]]
        bw=branch.get("width_mm",spec.get("escape_width_mm",spec["width_mm"]))
        if len(records)!=len(expected_segments) or any(t is None or t["net"]!=key[0] or t["layer"]!=branch["layer"] or not equal(t["width_mm"],bw) or "mid" in t or t["a"]!=a or t["b"]!=b for t,(a,b) in zip(records,expected_segments)):
            issues.append("auxiliary branch geometry differs from intent")
        elif sum(track_length(t) for t in records)>branch["max_length_mm"]+tol:
            issues.append("measured auxiliary branch exceeds length limit")
        all_tracks[key[0]].extend(row["tracks"])
    if seen_branches!=set(declared):
        issues.append("missing declared auxiliary branch")
    listed=[identifier for ids in all_tracks.values() for identifier in ids]
    generated={t["id"] for t in board["tracks"] if t["id"].startswith(f"group:{spec['id']}:")}
    if len(listed)!=len(set(listed)) or not generated<=set(listed):
        issues.append("duplicate or omitted generated group tracks")
    reservations=group_windows(board,spec)
    for index,member in enumerate(spec["members"]):
        net=member["net"];edges={};length=0.;tangents={};arc_nodes=set()
        def node(layer,point):
            return layer,tuple(round(x,6) for x in point)
        def connect(a,b):
            edges.setdefault(a,[]).append(b)
            edges.setdefault(b,[]).append(a)
        for identifier in report["tracks"].get(net,[]):
            track=tracks.get(identifier)
            if track is None or track["net"]!=net or track["layer"] not in spec["allowed_layers"] or not equal(track["width_mm"],spec.get("escape_width_mm",spec["width_mm"]) if identifier in escape_ids else spec["width_mm"]):
                issues.append(f"{net}: missing or invalid group track {identifier}")
                continue
            a,b=node(track["layer"],track["a"]),node(track["layer"],track["b"])
            connect(a,b)
            tangents.setdefault(a,[]).append(track_tangent(track))
            tangents.setdefault(b,[]).append(track_tangent(track,at_start=False))
            if "mid" in track:
                arc_nodes.update((a,b))
                options=spec.get("tuning") or {}
                _,radius,_,_=arc_parameters(track["a"],track["mid"],track["b"])
                minimum=max(track["width_mm"]/2,options.get("min_radius_mm",0))
                geometry=track_copper(track)
                if reservations:
                    legal=any(net in tuning_owners(w) and w["layer"]==track["layer"]
                              and radius>=max(minimum,w.get("min_radius_mm",0))-tol
                              and region.buffer(-w["guard_mm"]).covers(geometry)
                              for w,region in reservations)
                else:
                    legal=bool(options.get("region_mm") and radius>=minimum-tol
                               and options.get("layer",track["layer"])==track["layer"]
                               and shape({"kind":"rect","bounds":options["region_mm"]}).covers(geometry))
                if not legal:
                    issues.append(f"{net}: arc outside authorized tuning space or minimum radius")
            length+=track_length(track)
        for p in arc_nodes:
            directions=tangents[p]
            if len(directions)!=2 or math.hypot(*(directions[0][i]+directions[1][i] for i in range(2)))>1e-4:
                issues.append(f"{net}: non-tangent tuning arc joint")
        for row in rows:
            if index>=len(row["signal_vias"]):
                continue
            via=vias.get(row["signal_vias"][index])
            if via and via["net"]==net:
                connect(node(row["from_layer"],via["at"]),node(row["to_layer"],via["at"]))
        start_layer=expected[0]["layer"] if expected else spec["allowed_layers"][0]
        end_layer=expected[-1]["layer"] if expected else spec["allowed_layers"][0]
        start=node(start_layer,pads[member["from"]]["at"])
        end=node(end_layer,pads[member["to"]]["at"])
        seen=set();stack=[start]
        while stack:
            current=stack.pop()
            if current in seen:
                continue
            seen.add(current);stack.extend(edges.get(current,[]))
        if end not in seen or set(edges)!=seen or any(len(adj)!=(1 if p in (start,end) else 2) for p,adj in edges.items()):
            issues.append(f"{net}: emitted geometry is not a single connected terminal path")
        lengths[net]=length
    skew=max(lengths.values())-min(lengths.values())
    if skew>spec["max_skew_mm"]+tol:
        issues.append("measured group skew exceeds limit")
    if spec.get("max_length_mm") is not None and max(lengths.values())>spec["max_length_mm"]+tol:
        issues.append("measured group path length exceeds limit")
    if not issues and not _spacing_ok(board,spec,all_tracks):
        issues.append("measured group minimum spacing below limit")
    if not issues and (declared or spec.get("require_all_terminals",False)):
        physical=audit(board)
        for member,branch in declared.values():
            if not any({member["from"],branch["from"],branch["to"]}<=set(g) for g in physical["nets"][member["net"]]["groups"]):
                issues.append("auxiliary branch is not connected to trunk")
        if spec.get("require_all_terminals",False) and any(physical["nets"][n]["components"]>1 for n in group_nets(spec)):
            issues.append("unconnected group terminals remain")
    result={**report,"lengths_mm":lengths,"skew_mm":skew,"group_audit_issues":issues,
            "status":"blocked" if issues else "accepted"}
    if not issues:
        spacing=pair_spacing_measurement(board,spec,report["tracks"])
        if spacing is not None:
            result["pair_spacing"]=spacing
            if not spacing["pass"]:
                issues.append("measured pair separated length exceeds budget")
                result["status"]="blocked"
    return verify_reference(board,spec,result,require_final=require_final)
