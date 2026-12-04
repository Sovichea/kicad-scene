"""Compact candidate evaluation using the final DRC constraint resolver.

Placement, routing and zone candidates can call this module without loading the
full DRC report.  Every result contains the measured value, the effective
constraint and its provenance.
"""
from __future__ import annotations

from shapely.geometry import LineString, Point

from . import constraints, drc, pcb_model

SCHEMA = "kicad-scene-candidate/1"


def _reason(rule, message, measured=None, required=None, constraint=None):
    return {
        "rule": rule,
        "message": message,
        "measured": measured,
        "required": required,
        "constraint": constraint.to_dict() if constraint is not None else None,
    }


def _keepout_blocks(board, geometry, layers, kind):
    for zone in board.zones:
        if not zone.is_keepout or zone.outline is None:
            continue
        if not set(zone.layers) & set(layers):
            continue
        if (zone.keepout or {}).get(kind) != "not_allowed":
            continue
        if zone.outline.intersects(geometry):
            return zone
    return None


def check_track(board: pcb_model.Board, resolver: constraints.ConstraintResolver, *,
                net: str, layer: str, width: float,
                start, end) -> dict:
    reasons = []
    if net not in board.nets:
        reasons.append(_reason("unknown-net", f"unknown net {net!r}"))
    if layer not in board.copper_layers:
        reasons.append(_reason("unknown-layer", f"unknown layer {layer!r}"))
    if not (isinstance(width, (int, float)) and width > 0):
        reasons.append(_reason("invalid-width", "track width must be positive"))
        return {"schema": SCHEMA, "status": "rejected", "reasons": reasons}
    geometry = LineString([start, end]).buffer(width / 2, cap_style=1, quad_segs=16)
    track_object = type("CandidateTrack", (), {
        "kind": "track", "id": "candidate:track", "net": net, "layer": layer,
        "layers": (layer,), "geometry": geometry, "pad_type": "", "size": (0.0, 0.0),
    })()
    context = drc._context(track_object, resolver, layer)
    track_rule = resolver.minimum("track_width", layer=layer, net=net, context=context)
    if track_rule is None:
        reasons.append(_reason("missing-constraint", f"no track-width rule for {layer}"))
    elif width < track_rule.value - drc.TOL:
        reasons.append(_reason(
            "track-width", f"track width {width:.3f} mm below {track_rule.value:.3f} mm",
            width, track_rule.value, track_rule,
        ))
    if board.outline is not None:
        edge = resolver.minimum("edge_clearance", layer=layer, net=net, context=context)
        if edge is None:
            reasons.append(_reason("missing-constraint", f"no edge-clearance rule for {layer}"))
        elif not board.outline.buffer(drc.TOL).covers(geometry):
            reasons.append(_reason("outside-board", "track leaves the board outline"))
        else:
            distance = geometry.distance(board.outline.boundary)
            if distance < edge.value - drc.TOL:
                reasons.append(_reason(
                    "edge-clearance", f"track is {distance:.3f} mm from the board edge",
                    distance, edge.value, edge,
                ))
    keepout = _keepout_blocks(board, geometry, (layer,), "tracks")
    if keepout is not None:
        reasons.append(_reason("keepout", f"track enters keepout {keepout.name or keepout.id}"))
    for item in board.copper_objects():
        if layer not in item.layers or item.id.startswith("candidate:"):
            continue
        if item.net == net:
            continue
        effective = drc._effective_clearance(board, resolver, track_object, item, layer, drc._Builder())
        if effective is None:
            continue
        distance = geometry.distance(item.geometry)
        if distance < effective.value - drc.TOL:
            reasons.append(_reason(
                "clearance", f"track to {item.kind} {item.id} is {distance:.3f} mm",
                distance, effective.value, effective,
            ))
    for hole in board.holes:
        owner = next((pad for pad in board.pads if pad.id == hole.id), None)
        if owner is not None and owner.net == net and hole.plated:
            continue
        effective = resolver.minimum("hole_clearance", net=net, other_net=getattr(owner, "net", None))
        if effective is None:
            continue
        distance = geometry.distance(hole.geometry)
        if distance < effective.value - drc.TOL:
            reasons.append(_reason(
                "hole-clearance", f"track to hole is {distance:.3f} mm",
                distance, effective.value, effective,
            ))
    return {
        "schema": SCHEMA,
        "status": "rejected" if reasons else "accepted",
        "kind": "track",
        "net": net,
        "layer": layer,
        "width": width,
        "reasons": reasons,
        "unsupported": list(resolver.unsupported),
    }


def check_via(board: pcb_model.Board, resolver: constraints.ConstraintResolver, *,
              net: str, at, diameter: float, drill: float,
              layers=None) -> dict:
    reasons = []
    layers = tuple(layers or board.copper_layers)
    if net not in board.nets:
        reasons.append(_reason("unknown-net", f"unknown net {net!r}"))
    if not all(layer in board.copper_layers for layer in layers):
        reasons.append(_reason("unknown-layer", "via uses an unknown copper layer"))
    geometry = Point(at).buffer(diameter / 2, quad_segs=48)
    hole = Point(at).buffer(drill / 2, quad_segs=48)
    via_object = type("CandidateVia", (), {
        "kind": "via", "id": "candidate:via", "net": net, "at": at,
        "diameter": diameter, "drill": drill, "layers": layers,
        "geometry": geometry, "pad_type": "", "size": (0.0, 0.0),
    })()
    context = drc._context(via_object, resolver)
    for kind, value in (("via_diameter", diameter), ("via_drill", drill)):
        effective = resolver.minimum(kind, net=net, context=context)
        if effective is None:
            reasons.append(_reason("missing-constraint", f"no {kind} rule"))
        elif value < effective.value - drc.TOL:
            reasons.append(_reason(kind, f"{kind} {value:.3f} mm below {effective.value:.3f} mm",
                                   value, effective.value, effective))
    ring = resolver.minimum("via_ring", net=net, context=context)
    actual_ring = (diameter - drill) / 2
    if ring is None:
        reasons.append(_reason("missing-constraint", "no via annular-ring rule"))
    elif actual_ring < ring.value - drc.TOL:
        reasons.append(_reason("via-ring", f"via ring {actual_ring:.3f} mm below {ring.value:.3f} mm",
                               actual_ring, ring.value, ring))
    if drill >= diameter:
        reasons.append(_reason("invalid-via", "via drill is not smaller than diameter"))
    if board.outline is not None:
        edge = resolver.minimum("edge_clearance", net=net, context=context)
        if edge is not None:
            if not board.outline.buffer(drc.TOL).covers(geometry):
                reasons.append(_reason("outside-board", "via leaves the board outline"))
            else:
                distance = geometry.distance(board.outline.boundary)
                if distance < edge.value - drc.TOL:
                    reasons.append(_reason("edge-clearance",
                                           f"via is {distance:.3f} mm from the board edge",
                                           distance, edge.value, edge))
    keepout = _keepout_blocks(board, geometry, layers, "vias")
    if keepout is not None:
        reasons.append(_reason("keepout", f"via enters keepout {keepout.name or keepout.id}"))
    for item in board.copper_objects():
        if not set(item.layers) & set(layers):
            continue
        if item.net == net:
            continue
        layer = next(layer for layer in layers if layer in item.layers)
        effective = drc._effective_clearance(board, resolver, via_object, item, layer, drc._Builder())
        if effective is None:
            continue
        distance = geometry.distance(item.geometry)
        if distance < effective.value - drc.TOL:
            reasons.append(_reason("clearance", f"via to {item.kind} {item.id} is {distance:.3f} mm",
                                   distance, effective.value, effective))
    for existing in board.holes:
        owner = next((pad for pad in board.pads if pad.id == existing.id), None)
        owner_net = getattr(owner, "net", None)
        if owner_net == net and existing.plated:
            continue
        hole_rule = resolver.minimum("hole_clearance", net=net, other_net=owner_net)
        if hole_rule is not None:
            distance = hole.distance(existing.geometry)
            if distance < hole_rule.value - drc.TOL:
                reasons.append(_reason("hole-clearance",
                                       f"via hole to existing hole is {distance:.3f} mm",
                                       distance, hole_rule.value, hole_rule))
        spacing_rule = resolver.minimum("hole_to_hole", context={
            "A.Type": "Via", "B.Type": "Pad" if owner is not None else "Hole",
            "A.Net": net, "B.Net": owner_net or "",
        })
        if spacing_rule is not None:
            distance = hole.distance(existing.geometry)
            if distance < spacing_rule.value - drc.TOL:
                reasons.append(_reason("hole-to-hole",
                                       f"via hole spacing {distance:.3f} mm",
                                       distance, spacing_rule.value, spacing_rule))
    return {
        "schema": SCHEMA,
        "status": "rejected" if reasons else "accepted",
        "kind": "via",
        "net": net,
        "diameter": diameter,
        "drill": drill,
        "reasons": reasons,
        "unsupported": list(resolver.unsupported),
    }


def evaluate(board: pcb_model.Board, resolver: constraints.ConstraintResolver, *,
             tracks=(), vias=()) -> dict:
    results = []
    for item in tracks:
        results.append(check_track(board, resolver, **item))
    for item in vias:
        results.append(check_via(board, resolver, **item))
    rejected = [item for item in results if item["status"] != "accepted"]
    return {
        "schema": "kicad-scene-candidate-batch/1",
        "status": "rejected" if rejected else "accepted",
        "candidates": len(results),
        "rejected": len(rejected),
        "results": results,
        "unsupported": sorted({value for item in results for value in item["unsupported"]}),
    }
