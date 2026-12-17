"""Read-only native PCB projection into the existing routing contract.

The native board remains authoritative. Unsupported geometry fails closed;
this adapter does not rebuild footprints or treat stored zone outlines as
verified filled copper.
"""
from __future__ import annotations

import math
import re
from hashlib import sha256
from pathlib import Path

from shapely.geometry import LineString, Point, Polygon
from shapely.ops import polygonize_full, unary_union

from .. import constraint_bundle, drc, pcb, pcb_model, sexpr
from ..geom import Poly, Seg
from .constraints import apply
from .geometry import validate


def _polygon(geometry, label):
    if (geometry is None or geometry.geom_type != "Polygon"
            or geometry.is_empty or not geometry.is_valid):
        raise ValueError(f"{label}: routing requires one valid polygon")
    return {"kind": "polygon", "outer": [list(p) for p in list(geometry.exterior.coords)[:-1]],
            "holes": [[list(p) for p in list(r.coords)[:-1]] for r in geometry.interiors]}


def _courtyard(node, part):
    polygons, lines = [], []
    side = part["layer"][0]
    for child in node[1:]:
        if not isinstance(child, list) or not child:
            continue
        if sexpr.value(child, "layer", "") not in (side + ".CrtYd", side + ".Courtyard"):
            continue
        if child[0] == "fp_circle":
            center, end = sexpr.floats(child, "center"), sexpr.floats(child, "end")
            if len(center) < 2 or len(end) < 2:
                raise ValueError(f"invalid courtyard circle: {part['id']}")
            radius = math.dist(center[:2], end[:2])
            # Use the physical radius, not a bounding square or the scene's
            # coarser display tessellation.
            at = pcb._to_global(center[:2], part["at"], part["angle"])
            polygons.append(Point(at).buffer(radius, quad_segs=64))
            continue
        if child[0] not in ("fp_line", "fp_rect", "fp_poly", "fp_arc"):
            raise ValueError(f"unsupported courtyard primitive {child[0]}: {part['id']}")
        primitives = pcb._shape_prims(child, *part["at"], part["angle"])
        if not primitives:
            raise ValueError(f"invalid courtyard primitive: {part['id']}")
        rounded = lambda point: tuple(round(v, 6) for v in point)
        for primitive in primitives:
            if isinstance(primitive, Poly) and primitive.closed:
                polygons.append(Polygon([rounded(p) for p in primitive.points]))
            elif isinstance(primitive, Seg):
                lines.append(LineString([rounded(primitive.a), rounded(primitive.b)]))
            else:
                lines.append(LineString([rounded(p) for p in primitive.points]))
    if lines:
        areas, cuts, dangles, invalid = polygonize_full(lines)
        if any(not item.is_empty for item in (cuts, dangles, invalid)):
            raise ValueError(f"open or invalid courtyard: {part['id']}")
        polygons.extend(areas.geoms)
    if not polygons or any(not item.is_valid for item in polygons):
        raise ValueError(f"missing or invalid courtyard: {part['id']}")
    return _polygon(unary_union(polygons), f"courtyard {part['id']}")



def _bare_testpad_envelope(node, part, pad_items):
    """Exact routing-only exception for a reviewed bare, bodyless test pad."""
    side = part["layer"][0]
    if len(pad_items) != 1:
        return None
    if any(
        isinstance(field, list) and field and (
            field[0] in {"model", "zone", "image", "group"}
            or (field[0].startswith("fp_") and not (
                field[:3] == ["fp_text", "user", "${REFERENCE}"]
                and sexpr.value(field, "layer", "") == side + ".Fab"
            ))
            or sexpr.value(field, "layer", "") in
            {"F.CrtYd", "B.CrtYd", "F.Courtyard", "B.Courtyard"}
        )
        for field in node[1:]
    ):
        return None
    pad = pad_items[0]
    pad_nodes = sexpr.child_all(node, "pad")
    if len(pad_nodes) != 1 or set((sexpr.child(pad_nodes[0], "layers") or [])[1:]) != {
        side + ".Cu", side + ".Mask",
    }:
        return None
    if not (
        pad.number == "1" and pad.terminal and pad.pad_type == "smd"
        and pad.shape == "circle" and tuple(pad.size) == (0.5, 0.5)
        and pad.status == "exact" and pad.drill_mm == 0
        and pad.layers == (side + ".Cu",)
        and pad.mask_layers == (side + ".Mask",)
        and math.dist(pad.at, part["at"]) <= 1e-9
    ):
        return None
    return _polygon(pad.geometry, f"bare routing test pad {part['id']}")


def _pad_record(pad):
    if any(abs(value) > 1e-9 for value in pad.drill_offset):
        raise ValueError(f"offset drill is not supported by routing: {pad.id}")
    if pad.pad_type == "connect":
        raise ValueError(f"connect/net-tie pad is not supported by routing: {pad.id}")
    result = {
        "id": pad.id, "part": pad.part, "pin": pad.number, "at": list(pad.at),
        "net": pad.net, "layers": list(pad.layers), "shape": _polygon(pad.geometry, pad.id),
        "drill_mm": pad.drill_mm, "plated": pad.plated, "pad_type": pad.pad_type,
        "pad_shape": pad.shape, "size_mm": list(pad.size), "angle_deg": pad.angle,
        "geometry_status": pad.status, "pinfunction": pad.pinfunction, "pintype": pad.pintype,
        "drill_offset_mm": list(pad.drill_offset), "mask_margin_mm": pad.mask_margin,
        "mask_layers": list(pad.mask_layers or ()), "zone_connect": pad.zone_connect,
        "thermal_gap": pad.thermal_gap, "thermal_bridge_width": pad.thermal_bridge_width,
        "clearance_mm": pad.local_clearance,
    }
    if pad.drill_mm and pad.drill_size_mm[0] != pad.drill_size_mm[1]:
        result["drill_slot"] = {"size_mm": list(pad.drill_size_mm), "angle_deg": -pad.angle}
    return result


def prepare_native(input_path, *, manufacturer_name=None, profile_id=None,
                   stackup_id=None, dataset_path=None, preserve_fill=False, board_path=None,
                   native_bare_testpads=()):
    """Prepare a portable, constraint-bound routing snapshot, without editing KiCad."""
    source = Path(input_path)
    if source.suffix.lower() not in (".kicad_pcb", ".kicad_pro"):
        raise ValueError("route --prepare requires a native PCB or project")
    board_file, project_path = drc._resolve(source, board_path)
    board, resolver = constraint_bundle.resolver_context(
        source, manufacturer_name=manufacturer_name, profile_id=profile_id,
        stackup_id=stackup_id, dataset_path=dataset_path, board_path=board_path,
    )
    if board.unsupported or board.net_ties:
        raise ValueError("unsupported native routing geometry: " + "; ".join(
            [*board.unsupported, *(f"net tie {tie.part}" for tie in board.net_ties)]))
    if not board.outline_closed:
        raise ValueError("native routing requires a closed board outline")
    if any(item.kind == "copper_graphic" for item in board.copper):
        raise ValueError("native copper graphics are not supported by routing")
    if any(via.layers != board.copper_layers for via in board.vias):
        raise ValueError("native routing supports full-stack through vias only")
    # A compact bundle probes conditional rules without object context. Capture
    # the original rule inputs before those advisory search probes run.
    context = constraint_bundle.snapshot_context(source, resolver, dataset_path, board_path=board_path)
    bundle = constraint_bundle.build(board, resolver)
    tree = sexpr.parse_file(board_file)
    footprints = {pcb._property(node, "Reference"): node for node in sexpr.child_all(tree, "footprint")}
    if len(footprints) != len(board.parts):
        raise ValueError("duplicate or missing native footprint references")
    if not isinstance(native_bare_testpads, (list, tuple)) or any(
        not isinstance(ref, str) or not re.fullmatch(r"TP[0-9]+", ref)
        for ref in native_bare_testpads
    ) or len(set(native_bare_testpads)) != len(native_bare_testpads):
        raise ValueError("reviewed bare testpads must be a unique list of TP references")
    reviewed = set(native_bare_testpads)
    if reviewed - footprints.keys():
        raise ValueError("unknown reviewed bare testpads: " + ", ".join(sorted(reviewed - footprints.keys())))
    pads_by_part = {}
    for pad in board.pads:
        pads_by_part.setdefault(pad.part, []).append(pad)
    parts = []
    for part in board.parts:
        node = footprints[part["id"]]
        try:
            envelope = _courtyard(node, part)
            bare_testpad = False
        except ValueError:
            if part["id"] not in reviewed:
                raise
            envelope = _bare_testpad_envelope(node, part, pads_by_part.get(part["id"], []))
            if envelope is None:
                raise
            bare_testpad = True
        if part["id"] in reviewed and not bare_testpad:
            raise ValueError(f"reviewed bare testpad already has a native courtyard: {part['id']}")
        # The existing authoring/routing angle convention is clockwise; the
        # native pad and courtyard coordinates are already in board space.
        parts.append({"id": part["id"], "reference": part["reference"],
                      "footprint": part["library"], "value": part["value"],
                      "origin": part["at"], "angle": (-part["angle"]) % 360,
                      "native_angle_deg": part["angle"], "layer": part["layer"],
                      "fixed": bare_testpad or sexpr.flag(node, "locked") or "locked" in node,
                      "native_uuid": part["uuid"], "sheet_instance": str(sexpr.value(node, "path", "")),
                      "envelope": envelope,
                      **({"envelope_origin": "native_bare_testpad_copper"} if bare_testpad else {})})
    segments = [node for node in tree[1:] if isinstance(node,list) and node and node[0] in ("segment","arc")]
    if len(segments) != len(board.tracks):
        raise ValueError("native track inventory does not match canonical PCB model")
    tracks = [{"id": track.id or f"native-track:{i}", "net": track.net, "layer": track.layer,
               "a": list(sexpr.floats(node, "start")[:2]), "b": list(sexpr.floats(node, "end")[:2]),
               "width_mm": track.width,
               **({"mid": list(sexpr.floats(node, "mid")[:2])} if track.arc else {})}
              for i, (track, node) in enumerate(zip(board.tracks, segments))]
    vias = [{"id": via.id or f"native-via:{i}", "net": via.net, "at": list(via.at),
             "diameter_mm": via.diameter, "drill_mm": via.drill, "layers": list(via.layers)}
            for i, via in enumerate(board.vias)]
    placement_zones = {
        sexpr.value(node, "uuid") or sexpr.value(node, "tstamp")
        for node in sexpr.child_all(tree, "zone")
        if (placement := sexpr.child(node, "placement")) is not None
        and sexpr.value(placement, "enabled") != "no"
    }
    regions, keepouts, pour_exclusions = [], [], []
    for i, zone in enumerate(board.zones):
        identifier = zone.id or f"native-zone:{i}"
        outline = _polygon(zone.outline, identifier)
        if zone.is_keepout:
            if (zone.owner_footprint is None and zone.id not in placement_zones
                    and not zone.net and not zone.fills
                    and zone.keepout.get("copperpour") == "not_allowed"
                    and all(kind == "copperpour" or (kind in ("pads", "tracks", "vias", "footprints")
                                                       and value == "allowed")
                            for kind, value in zone.keepout.items())):
                pour_exclusions.append({"id": identifier, "layers": list(zone.layers),
                                        "shape": outline, "name": zone.name})
                continue
            if not all(zone.keepout.get(kind) == "not_allowed" for kind in ("pads", "tracks", "vias", "copperpour")):
                raise ValueError(f"partial native keepout is not representable by routing: {identifier}")
            keepouts.append({"id": identifier, "layers": list(zone.layers), "shape": outline,
                             **({"owner_footprint": zone.owner_footprint} if zone.owner_footprint else {}),
                             **({"blocks_footprints": True} if zone.keepout.get("footprints") == "not_allowed" else {})})
        else:
            for layer in zone.layers:
                regions.append({"id": identifier if len(zone.layers) == 1 else f"{identifier}:{layer}",
                                "net": zone.net, "layer": layer, "shape": outline,
                                "name": zone.name, "priority": zone.priority, "fill_status": "unfilled",
                                "connect_pads": zone.connect_pads, "pad_connection": zone.pad_connection,
                                "connect_clearance": zone.connect_clearance, "thermal_gap": zone.thermal_gap,
                                "thermal_bridge_width": zone.thermal_bridge,
                                "island_removal_mode": zone.island_removal_mode,
                                "island_removal_area_threshold": zone.island_removal_area_threshold,
                                "min_thickness": zone.min_thickness})
                if preserve_fill:
                    polygons = []
                    for fill_layer, geometry in zip(zone.fill_layers, zone.fills):
                        if fill_layer != layer:
                            continue
                        for polygon in ([geometry] if geometry.geom_type == "Polygon" else getattr(geometry, "geoms", ())):
                            polygons.append({"layer": layer, "shape": _polygon(polygon, identifier + ":fill")})
                    if polygons:
                        regions[-1].update(fill_status="stored", fills=polygons)
    routing = bundle["routing"]
    raw = {"schema": "pcb-geometry/1", "units": "mm", "outline": _polygon(board.outline, "board outline"),
           "layers": list(board.copper_layers), "nets": list(board.nets), "parts": parts,
           "pads": [_pad_record(pad) for pad in board.pads], "tracks": tracks, "vias": vias,
           "regions": regions, "keepouts": keepouts, "project_context": context,
           "native_source": {"name": board_file.name, "sha256": sha256(board_file.read_bytes()).hexdigest(),
                             "limitations": ["routing projection, not a native footprint or silkscreen export",
                                             ("stored native fill is retained when present" if preserve_fill else
                                              "native zone outlines are refillable; stored fills are discarded and regenerated for audit and checkpoint verification")]},
           "rules": {"clearance_mm": routing["clearance_mm"] or 0.0,
                     "net_clearance_mm": {net: values["clearance"] for net, values in routing["nets"].items()
                                          if values.get("clearance") is not None},
                     "hole_clearance_mm": routing["hole_clearance_mm"] or 0.0,
                     "edge_clearance_mm": routing["edge_clearance_mm"] or 0.0,
                     "strict_pad_checks": True},
           "stackup": board.stackup, "thickness_mm": board.thickness_mm, "material": board.material}
    if pour_exclusions:
        raw["pour_exclusions"] = pour_exclusions
    result = apply(raw, bundle)
    validate(result)
    return result
