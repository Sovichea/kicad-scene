"""Standalone PCB design rule checking.

Findings are derived from canonical geometry, physical connectivity and the
effective constraint resolver.  The engine never calls KiCad and never treats
an unfilled zone outline or an unsupported construct as clean copper.
"""
from __future__ import annotations

import math
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

from shapely.strtree import STRtree

from . import (
    constraints,
    fill_io,
    manufacturer,
    pcb_connectivity,
    pcb_model,
    project,
    project_config,
    zone_fill,
)

SCHEMA = "kicad-scene-drc/1"
TOL = 1e-6
COPPER_KIND = {"pad": "Pad", "track": "Track", "via": "Via", "zone": "Zone", "copper_graphic": "Graphic"}
SEVERITY_KEY = {
    "DRC-SHORT": "shorting_items",
    "DRC-OPEN": "unconnected_items",
    "DRC-TRACK-WIDTH": "track_width",
    "DRC-VIA-DIAMETER": "via_diameter",
    "DRC-VIA-DRILL": "drill_out_of_range",
    "DRC-VIA-ANNULAR": "annular_width",
    "DRC-VIA-INVALID": "drill_out_of_range",
    "DRC-HOLE-SIZE": "drill_out_of_range",
    "DRC-PTH-ANNULAR": "annular_width",
    "DRC-HOLE-HOLE": "hole_to_hole",
    "DRC-HOLE-COPPER": "hole_clearance",
    "DRC-CLEARANCE": "clearance",
    "DRC-COPPER-EDGE": "copper_edge_clearance",
    "DRC-KEEPOUT": "items_not_allowed",
    "DRC-DISALLOW": "items_not_allowed",
    "DRC-SILK-WIDTH": "silk_overlap",
    "DRC-SILK-TEXT": "text_height",
    "DRC-SILK-PAD": "silk_over_copper",
    "DRC-MASK-WEB": "solder_mask_bridge",
    "DRC-MASK-COPPER": "solder_mask_bridge",
}


def _finding_id(rule: str, keys) -> str:
    return sha256(repr((rule, tuple(sorted(keys)))).encode()).hexdigest()[:20]


def _pad_type(value: str) -> str:
    return {
        "smd": "SMD",
        "thru_hole": "Through-hole",
        "np_thru_hole": "NPTH, mechanical",
    }.get(value, value)


def _object_record(obj) -> dict:
    record = {
        "kind": obj.kind,
        "id": obj.id,
        "net": obj.net,
        "layers": list(obj.layers),
    }
    if obj.kind == "pad":
        record.update({"reference": obj.part, "pad": obj.pad})
    if obj.geometry is not None:
        point = obj.geometry.representative_point()
        record["position"] = [round(point.x, 6), round(point.y, 6)]
    return record


def _context(obj, resolver, layer=None, other=None) -> dict:
    def one(prefix, item):
        if item is None:
            return {}
        kind = getattr(item, "kind", None)
        if hasattr(item, "layers"):
            layers = list(item.layers)
        elif hasattr(item, "layer"):
            layers = [item.layer]
        else:
            layers = []
        if kind is None:
            if isinstance(item, pcb_model.Pad) or hasattr(item, "pad_type"):
                kind = "pad"
            elif isinstance(item, pcb_model.Via):
                kind = "via"
            elif isinstance(item, pcb_model.Track) or hasattr(item, "layer"):
                kind = "track"
            else:
                kind = "object"
        width = 0.0
        height = 0.0
        if kind == "pad":
            size = getattr(item, "size", (0.0, 0.0))
            width, height = size if len(size) == 2 else (0.0, 0.0)
        elif kind == "via":
            width = height = getattr(item, "drill", 0.0)
        values = {
            f"{prefix}.Type": COPPER_KIND.get(kind, kind),
            f"{prefix}.Layer": layer or (layers[0] if layers else ""),
            f"{prefix}.Net": getattr(item, "net", None) or "",
            f"{prefix}.NetClass": resolver.netclass_for(item.net)[0] if getattr(item, "net", None) else "Default",
            f"{prefix}.Pad_Type": _pad_type(getattr(item, "pad_type", "")) if kind == "pad" else "",
            f"{prefix}.Hole_Size_X": width,
            f"{prefix}.Hole_Size_Y": height,
        }
        return values

    context = one("A", obj)
    context.update(one("B", other))
    return context


class _Builder:
    def __init__(self):
        self.findings = []
        self.near_misses = []
        self.unsupported = set()
        self.checked = set()
        self.not_run = set()

    def add(self, rule, severity, message, objects, *, measured=None, required=None,
            constraint=None, geometry_status="exact", details=None, id_keys=None):
        keys = list(id_keys) if id_keys is not None else [obj.get("id", "") for obj in objects]
        record = {
            "id": _finding_id(rule, keys),
            "rule": rule,
            "severity": severity,
            "message": message,
            "objects": objects,
            "measured": measured,
            "required": required,
            "constraint": constraint.to_dict() if constraint is not None else None,
            "geometry_status": geometry_status,
        }
        if details:
            record["details"] = details
        self.findings.append(record)

    def unsupported_add(self, message):
        self.unsupported.add(message)

    def check(self, name):
        self.checked.add(name)


def _resolve(input_path, board_path):
    path = Path(input_path)
    project_path = None
    if path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(path, board_path=board_path)
        if resolution.board is None:
            raise ValueError("project has no board")
        project_path = resolution.project
        board_path = Path(board_path) if board_path is not None else resolution.board
    elif path.suffix.lower() in (".kicad_sch", ".kicad_pcb", ".json"):
        candidate = path.with_suffix(".kicad_pro")
        if candidate.is_file():
            project_path = candidate
        if path.suffix.lower() in (".kicad_pcb", ".json"):
            board_path = Path(board_path) if board_path is not None else path
        elif board_path is None:
            if project_path is not None:
                resolution = project.resolve(project_path)
                board_path = resolution.board
            if board_path is None:
                board_path = path.with_suffix(".kicad_pcb")
    else:
        raise ValueError("DRC requires a .kicad_pcb, .kicad_pro, .kicad_sch or pcb-geometry/1 JSON")
    if board_path is None or not Path(board_path).is_file():
        raise ValueError(f"board not found: {board_path}")
    return Path(board_path), project_path


def _manufacturer(input_path, project_path, name, profile_id, stackup_id, dataset_path, *, project_context=None):
    selection = (project_context["manufacturer"] if project_context is not None
                 else project_config.manufacturer_selection(project_path or input_path))
    name = name or selection.get("name")
    profile_id = profile_id or selection.get("profile")
    stackup_id = stackup_id or selection.get("stackup")
    dataset_path = dataset_path or selection.get("dataset")
    if not name and not profile_id:
        return None, None, None, None
    if dataset_path:
        dataset_path = Path(dataset_path)
        if not dataset_path.is_absolute():
            base = project_path.parent if project_path is not None else Path(input_path).parent
            dataset_path = base / dataset_path
    catalog = manufacturer.load_catalog(name or "jlcpcb", dataset_path)
    profile, stackup = manufacturer.select_profile(catalog, profile_id, stackup_id=stackup_id)
    return catalog, profile, stackup, selection


def _zone_connect_clearance(board, first, second) -> float | None:
    zone_obj = None
    if first.kind == "zone":
        zone_obj = first
    elif second.kind == "zone":
        zone_obj = second
    if zone_obj is None:
        return None
    zone_id = zone_obj.id.rsplit(":fill:", 1)[0]
    for zone in board.zones:
        if zone.id == zone_id and zone.connect_clearance > 0:
            return float(zone.connect_clearance)
    return None


def _effective_clearance(board, resolver, first, second, layer, builder):
    context = _context(first, resolver, layer, second)
    local = [item.local_clearance for item in (first, second)
             if getattr(item, "local_clearance", None) is not None]
    project_clearance = max(local) if local else None
    zone_clearance = _zone_connect_clearance(board, first, second)
    if zone_clearance is not None:
        project_clearance = max(project_clearance or 0.0, zone_clearance)
    effective = resolver.clearance(
        first.net, second.net, layer, context,
        project_clearance=project_clearance,
    )
    if effective is None:
        builder.unsupported_add(f"no clearance constraint for {layer}")
    return effective


def _check_outline(board, builder):
    builder.check("outline")
    if board.outline is None:
        builder.unsupported_add("board outline is absent or invalid")
        return
    if not board.outline_closed:
        builder.unsupported_add("board outline is open; boundary checks are conservative")
    if not board.outline.is_valid:
        builder.unsupported_add("board outline is not a valid polygon")


def _check_connectivity(connectivity, builder):
    builder.check("connectivity")
    for short in connectivity.shorts:
        objects = [{"id": name, "kind": "copper", "net": None} for name in short["objects"]]
        for obj in objects:
            copper = next((item for item in connectivity.board.copper_objects() if item.id == obj["id"]), None)
            if copper is not None:
                obj.update(_object_record(copper))
        builder.add(
            "DRC-SHORT", "error",
            f"copper shorts unrelated nets: {', '.join(short['nets'])}",
            objects,
            measured=0.0,
            required=0.0,
            details={"nets": short["nets"], "layers": short["layers"]},
        )
    for open_net in connectivity.opens:
        builder.add(
            "DRC-OPEN", "error",
            f"net {open_net['net']} has {open_net['missing_connections']} missing physical connection(s)",
            [{"id": pad, "kind": "pad", "net": open_net["net"]} for pad in open_net["terminals"]],
            measured=open_net["missing_connections"],
            required=0,
            details=open_net,
        )
    for item in connectivity.unsupported:
        builder.unsupported_add(item)


def _check_tracks(board, resolver, builder):
    builder.check("track_width")
    for track in board.tracks:
        effective = resolver.minimum("track_width", layer=track.layer, net=track.net,
                                     context=_context(track, resolver, track.layer))
        if effective is None:
            builder.unsupported_add(f"no track-width constraint for {track.layer}")
            continue
        if track.width < effective.value - TOL:
            point = track.geometry.representative_point() if track.geometry is not None else None
            builder.add(
                "DRC-TRACK-WIDTH", "error",
                f"track width {track.width:.3f} mm is below {effective.value:.3f} mm",
                [{
                    "id": track.id, "kind": "track", "net": track.net, "layer": track.layer,
                    "position": [round(point.x, 6), round(point.y, 6)] if point is not None else None,
                }],
                measured=track.width, required=effective.value, constraint=effective,
                geometry_status=track.status,
            )


def _check_vias(board, resolver, builder):
    builder.check("via")
    all_layers = len(board.copper_layers)
    for via in board.vias:
        if len(via.layers) != all_layers:
            builder.unsupported_add(f"via {via.id} is blind or buried; through-via rule coverage is incomplete")
        diameter = resolver.minimum("via_diameter", net=via.net, context=_context(via, resolver))
        if diameter is not None and via.diameter < diameter.value - TOL:
            builder.add("DRC-VIA-DIAMETER", "error",
                        f"via diameter {via.diameter:.3f} mm is below {diameter.value:.3f} mm",
                        [{"id": via.id, "kind": "via", "net": via.net, "layers": list(via.layers)}],
                        measured=via.diameter, required=diameter.value, constraint=diameter)
        drill = resolver.minimum("via_drill", net=via.net, context=_context(via, resolver))
        if drill is not None and via.drill < drill.value - TOL:
            builder.add("DRC-VIA-DRILL", "error",
                        f"via drill {via.drill:.3f} mm is below {drill.value:.3f} mm",
                        [{"id": via.id, "kind": "via", "net": via.net, "layers": list(via.layers)}],
                        measured=via.drill, required=drill.value, constraint=drill)
        ring = resolver.minimum("via_ring", net=via.net, context=_context(via, resolver))
        actual_ring = (via.diameter - via.drill) / 2
        if ring is not None and actual_ring < ring.value - TOL:
            builder.add("DRC-VIA-ANNULAR", "error",
                        f"via annular ring {actual_ring:.3f} mm is below {ring.value:.3f} mm",
                        [{"id": via.id, "kind": "via", "net": via.net, "layers": list(via.layers)}],
                        measured=actual_ring, required=ring.value, constraint=ring)
        if via.drill >= via.diameter:
            builder.add("DRC-VIA-INVALID", "error",
                        "via drill is not smaller than via diameter",
                        [{"id": via.id, "kind": "via", "net": via.net, "layers": list(via.layers)}],
                        measured=via.drill, required=via.diameter)


def _pad_ring(pad) -> float:
    if pad.drill_mm <= 0:
        return math.inf
    if _is_slot(pad) and pad.geometry is not None and pad.drill_geometry is not None:
        if not pad.geometry.covers(pad.drill_geometry):
            return -max(1e-6, pad.drill_geometry.difference(pad.geometry).area ** 0.5)
        return pad.geometry.boundary.distance(pad.drill_geometry)
    width, height = pad.size
    if width <= 0 or height <= 0:
        bounds = pad.geometry.bounds if pad.geometry is not None else (0, 0, 0, 0)
        width, height = bounds[2] - bounds[0], bounds[3] - bounds[1]
    return (min(width, height) - pad.drill_mm) / 2


def _is_slot(pad) -> bool:
    if pad.drill_geometry is None:
        return False
    width, height = pad.drill_size_mm
    return min(width, height) > 0 and abs(width-height) > 1e-6


def _via_in_pad_ids(board) -> set[str]:
    """Find plated drills fully enclosed by an SMD pad of the same terminal.

    KiCad footprints implement thermal and via-in-pad structures as drilled
    pads that share a pad number with a larger SMD land. They are vias for
    fabrication purposes even though the file represents them as pads.
    """
    groups: dict[tuple[str, str], list] = {}
    for pad in board.pads:
        groups.setdefault((pad.part, pad.number), []).append(pad)
    result = set()
    for pads in groups.values():
        smd = [pad for pad in pads if pad.pad_type == "smd" and pad.geometry is not None]
        for pad in pads:
            if pad.pad_type != "thru_hole" or pad.drill_mm <= 0 or pad.geometry is None:
                continue
            if any(other.geometry.buffer(TOL * 4).covers(pad.geometry) for other in smd):
                result.add(pad.id)
    return result


def _check_holes(board, resolver, builder):
    builder.check("holes")
    via_in_pad = _via_in_pad_ids(board)
    for pad in board.pads:
        if pad.drill_mm <= 0:
            continue
        context = _context(pad, resolver)
        slot = _is_slot(pad)
        via_like = pad.id in via_in_pad
        if pad.pad_type == "np_thru_hole":
            effective = resolver.minimum("npth_slot" if slot else "npth_drill", net=None, context=context)
            ring_kind = "npth_ring"
        elif via_like:
            effective = resolver.minimum("via_drill", net=pad.net, context=context)
            ring_kind = "via_ring"
        else:
            effective = resolver.minimum("slot" if slot else "pth_drill", net=pad.net, context=context)
            ring_kind = "pth_ring"
        if effective is not None and pad.drill_mm < effective.value - TOL:
            builder.add("DRC-HOLE-SIZE", "error",
                        f"hole {pad.drill_mm:.3f} mm is below {effective.value:.3f} mm",
                        [{"id": pad.id, "kind": "pad", "reference": pad.part, "pad": pad.number, "net": pad.net}],
                        measured=pad.drill_mm, required=effective.value, constraint=effective,
                        details={"slot": slot, "pad_type": pad.pad_type,
                                 "via_in_pad": via_like})
        if pad.plated:
            ring = resolver.minimum(ring_kind, net=pad.net, context=context)
            actual = _pad_ring(pad)
            if ring is not None and actual < ring.value - TOL:
                builder.add("DRC-PTH-ANNULAR", "error",
                            f"annular ring {actual:.3f} mm is below {ring.value:.3f} mm",
                            [{"id": pad.id, "kind": "pad", "reference": pad.part, "pad": pad.number, "net": pad.net}],
                            measured=actual, required=ring.value, constraint=ring,
                            details={"via_in_pad": via_like})
    holes = board.holes
    via_ids = {via.id for via in board.vias}
    pad_by_id = {pad.id: pad for pad in board.pads}
    via_by_id = {via.id: via for via in board.vias}
    for index, hole in enumerate(holes):
        owner = pad_by_id.get(hole.id) or via_by_id.get(hole.id)
        for other in holes[index + 1:]:
            other_owner = pad_by_id.get(other.id) or via_by_id.get(other.id)
            context = {}
            for prefix, candidate, candidate_owner in (("A", hole, owner), ("B", other, other_owner)):
                net = candidate_owner.net if candidate_owner is not None else None
                is_via = candidate.id in via_ids or candidate.id in via_in_pad
                context[f"{prefix}.Type"] = "Via" if is_via else ("Pad" if candidate_owner is not None else "Hole")
                context[f"{prefix}.Pad_Type"] = _pad_type(getattr(candidate_owner, "pad_type", "")) if candidate_owner is not None else ""
                context[f"{prefix}.Net"] = net or ""
                context[f"{prefix}.NetClass"] = resolver.netclass_for(net)[0] if net else "Default"
                context[f"{prefix}.Layer"] = ""
                context[f"{prefix}.Hole_Size_X"], context[f"{prefix}.Hole_Size_Y"] = candidate.size_mm or (candidate.diameter, candidate.diameter)
            spacing = hole.geometry.distance(other.geometry) if hole.geometry is not None and other.geometry is not None else 0.0
            effective = resolver.minimum("hole_to_hole", context=context)
            if effective is not None and spacing < effective.value - TOL:
                builder.add("DRC-HOLE-HOLE", "warning",
                            f"hole spacing {spacing:.3f} mm is below {effective.value:.3f} mm",
                            [{"id": hole.id, "kind": "hole"}, {"id": other.id, "kind": "hole"}],
                            measured=spacing, required=effective.value, constraint=effective)
    # Hole-to-copper excludes the owning pad/via and same-net copper.
    owner_pads = pad_by_id
    owner_vias = via_by_id
    copper = [obj for obj in board.copper_objects() if obj.geometry is not None]
    copper_tree = STRtree([obj.geometry for obj in copper])
    search_radius = max(0.5, (resolver.maximum_known("hole_clearance") or 0.0) + 0.01)
    for hole in holes:
        owner = owner_pads.get(hole.id) or owner_vias.get(hole.id)
        owner_net = getattr(owner, "net", None) if owner is not None else None
        if hole.geometry is None:
            continue
        worst = None
        nearby = copper_tree.query(hole.geometry.buffer(search_radius), predicate="intersects")
        for nearby_index in nearby:
            obj = copper[int(nearby_index)]
            if obj.id == hole.id:
                continue
            if owner_net and obj.net == owner_net:
                continue
            if obj.geometry is None:
                continue
            if owner is not None and not (set(getattr(owner, "layers", ())) & set(obj.layers)):
                continue
            spacing = hole.geometry.distance(obj.geometry)
            a_type = "Via" if hole.id in owner_vias else ("Pad" if owner is not None else "Hole")
            a_pad_type = _pad_type(getattr(owner, "pad_type", "")) if owner is not None else ""
            b_pad_type = _pad_type(obj.pad_type) if obj.kind == "pad" else ""
            other_pad = owner_pads.get(obj.id)
            other_via = owner_vias.get(obj.id)
            if other_pad is not None:
                b_hole_x, b_hole_y = other_pad.drill_size_mm
            elif other_via is not None:
                b_hole_x = b_hole_y = other_via.drill
            else:
                b_hole_x = b_hole_y = 0.0
            context = {
                "A.Type": a_type, "A.Layer": "", "A.Net": owner_net or "",
                "A.NetClass": resolver.netclass_for(owner_net)[0] if owner_net else "Default",
                "A.Pad_Type": a_pad_type,
                "A.Hole_Size_X": (hole.size_mm or (hole.diameter, hole.diameter))[0], "A.Hole_Size_Y": (hole.size_mm or (hole.diameter, hole.diameter))[1],
                "B.Type": COPPER_KIND.get(obj.kind, obj.kind), "B.Layer": "",
                "B.Net": obj.net or "",
                "B.NetClass": resolver.netclass_for(obj.net)[0] if obj.net else "Default",
                "B.Pad_Type": b_pad_type,
                "B.Hole_Size_X": b_hole_x, "B.Hole_Size_Y": b_hole_y,
            }
            effective = None
            for layer in obj.layers or (None,):
                layer_context = dict(context)
                layer_context["A.Layer"] = layer or ""
                layer_context["B.Layer"] = layer or ""
                candidate = resolver.minimum(
                    "hole_clearance", layer=layer, net=owner_net, other_net=obj.net,
                    context=layer_context,
                )
                if candidate is not None and (effective is None or candidate.value > effective.value):
                    effective = candidate
            if effective is None:
                continue
            if spacing < effective.value - TOL and (worst is None or spacing < worst[0]):
                worst = (spacing, obj, effective)
        if worst is not None:
            builder.add("DRC-HOLE-COPPER", "error",
                        f"hole to copper {worst[0]:.3f} mm is below {worst[2].value:.3f} mm",
                        [{"id": hole.id, "kind": "hole"},
                         {"id": worst[1].id, "kind": worst[1].kind, "net": worst[1].net}],
                        measured=worst[0], required=worst[2].value, constraint=worst[2])


def _check_clearance(board, resolver, builder):
    builder.check("clearance")
    by_layer = defaultdict(list)
    for obj in board.copper_objects():
        if obj.geometry is None:
            continue
        for layer in obj.layers:
            by_layer[layer].append((obj, layer))
    seen_pairs = set()
    for layer, entries in sorted(by_layer.items()):
        geometries = [obj.geometry for obj, _ in entries]
        tree = STRtree(geometries)
        radius = max(0.5, resolver.maximum_known("clearance") + 0.01)
        for index, (first, _) in enumerate(entries):
            for other_index in tree.query(first.geometry.buffer(radius), predicate="intersects"):
                other_index = int(other_index)
                if other_index <= index:
                    continue
                second, _ = entries[other_index]
                if first.id == second.id:
                    continue
                key = tuple(sorted((first.id, second.id))) + (layer,)
                if key in seen_pairs:
                    continue
                seen_pairs.add(key)
                if first.net == second.net:
                    continue
                # KiCad does not apply clearance rules to unassigned copper or
                # between pads of the same footprint. Unassigned pads remain
                # visible as unassigned rather than silently promoted to a net.
                if first.net is None or second.net is None:
                    continue
                # Manufacturer pad-spacing rules still apply inside footprints.
                if first.kind == second.kind == "pad" and first.part == second.part:
                    continue
                # KiCad trusts stored zone geometry for pad-to-zone clearance.
                # Generated fills have already been checked by zone_fill.verify.
                if first.kind == "pad" or second.kind == "pad":
                    zone_obj = first if first.kind == "zone" else second if second.kind == "zone" else None
                    if zone_obj is not None:
                        zone_id = zone_obj.id.rsplit(":fill:", 1)[0]
                        zone = next((item for item in board.zones if item.id == zone_id), None)
                        if zone is None or zone.status != "generated":
                            continue
                distance = first.geometry.distance(second.geometry)
                if distance <= TOL:
                    continue
                effective = _effective_clearance(board, resolver, first, second, layer, builder)
                if effective is None:
                    continue
                if distance < effective.value:
                    geometry_status = (
                        "exact" if first.status == second.status == "exact" else "bounded"
                    )
                    uncertainty = (
                        0.0 if geometry_status == "exact" else pcb_model.GEOMETRY_ERROR
                    )
                    record = {
                        "measured": distance,
                        "required": effective.value,
                        "constraint": effective.to_dict(),
                        "objects": [_object_record(first), _object_record(second)],
                        "layer": layer,
                        "geometry_status": geometry_status,
                        "uncertainty_mm": uncertainty,
                    }
                    if distance < effective.value - max(TOL, uncertainty):
                        builder.add(
                            "DRC-CLEARANCE", "error" if distance < effective.value / 2 else "warning",
                            f"copper clearance {distance:.3f} mm is below {effective.value:.3f} mm",
                            record["objects"],
                            measured=distance, required=effective.value, constraint=effective,
                            geometry_status=geometry_status,
                            id_keys=[first.id, second.id, layer],
                        )
                    elif uncertainty > TOL:
                        builder.near_misses.append(record)
    if builder.near_misses:
        builder.unsupported_add(
            f"{len(builder.near_misses)} clearance measurements are within the "
            f"{pcb_model.GEOMETRY_ERROR:g} mm geometry uncertainty band"
        )


def _check_edges(board, resolver, builder):
    builder.check("edge_clearance")
    if board.outline is None:
        return
    boundary = board.outline.boundary
    for obj in board.copper_objects():
        if obj.geometry is None or obj.kind == "copper_graphic":
            continue
        if not board.outline.buffer(TOL).covers(obj.geometry):
            effective = resolver.minimum("edge_clearance", layer=obj.layers[0] if obj.layers else None,
                                         net=obj.net, context=_context(obj, resolver))
            builder.add("DRC-COPPER-EDGE", "error",
                        "copper extends outside the board outline",
                        [_object_record(obj)], measured=0.0,
                        required=effective.value if effective else None, constraint=effective)
            continue
        distance = obj.geometry.distance(boundary)
        for layer in obj.layers:
            effective = resolver.minimum("edge_clearance", layer=layer, net=obj.net,
                                         context=_context(obj, resolver, layer))
            if effective is not None and distance < effective.value - TOL:
                builder.add("DRC-COPPER-EDGE", "error",
                            f"copper is {distance:.3f} mm from the board edge, below {effective.value:.3f} mm",
                            [_object_record(obj)], measured=distance, required=effective.value,
                            constraint=effective, geometry_status=obj.status)
                break


def _check_keepouts(board, builder):
    builder.check("keepout")
    for zone in board.zones:
        if not zone.is_keepout or zone.outline is None:
            continue
        restrictions = zone.keepout or {}
        for obj in board.copper_objects():
            if obj.geometry is None:
                continue
            if not set(zone.layers) & set(obj.layers):
                continue
            kind = {
                "pad": "pads",
                "track": "tracks",
                "via": "vias",
                "zone": "copperpour",
                "copper_graphic": "copperpour",
            }.get(obj.kind, "copperpour")
            if restrictions.get(kind) != "not_allowed":
                continue
            # A shared boundary is not copper entering the prohibited area.
            # Interior intersection remains an error, even for footprint-local zones.
            if zone.outline.relate_pattern(obj.geometry, "T********"):
                builder.add("DRC-KEEPOUT", "error",
                            f"copper {obj.kind} enters keepout {zone.name or zone.id}",
                            [_object_record(obj)], measured=0.0, required=0.0,
                            details={"keepout": zone.id, "kind": kind},
                            id_keys=[obj.id, zone.id])


def _check_disallow(board, resolver, builder):
    disallow = [rule for rule in resolver.rules if str(rule.get("kind")) == "disallow"]
    if not disallow:
        return
    builder.check("disallow")
    for rule in disallow:
        assertion = str(rule.get("assertion", "")).strip().lower()
        through = len(board.copper_layers)
        if assertion == "micro_via":
            items = [
                via for via in board.vias
                if through > 2 and len(via.layers) == 2
                and ("F.Cu" in via.layers or "B.Cu" in via.layers)
            ]
        elif assertion == "blind_via":
            items = [
                via for via in board.vias
                if len(via.layers) < through
                and ("F.Cu" in via.layers or "B.Cu" in via.layers)
                and not (len(via.layers) == 2 and through > 2)
            ]
        elif assertion == "buried_via":
            items = [
                via for via in board.vias
                if len(via.layers) < through
                and "F.Cu" not in via.layers and "B.Cu" not in via.layers
            ]
        elif assertion == "via":
            items = list(board.vias)
        elif assertion == "track":
            items = list(board.tracks)
        elif assertion == "pad":
            items = list(board.pads)
        elif assertion in ("through_hole", "pth"):
            items = [pad for pad in board.pads if pad.plated]
        elif assertion in ("npth", "np_thru_hole"):
            items = [pad for pad in board.pads if pad.pad_type == "np_thru_hole"]
        elif assertion:
            builder.unsupported_add(f"manufacturer disallow {assertion!r} is not evaluated")
            continue
        else:
            builder.unsupported_add("manufacturer disallow rule has no item type")
            continue
        name = str(rule.get("name", "disallow"))
        for item in items:
            item_layers = list(getattr(item, "layers", ())) or [getattr(item, "layer", "")]
            item_kind = getattr(item, "kind", None)
            if item_kind is None:
                if isinstance(item, pcb_model.Pad):
                    item_kind = "pad"
                elif isinstance(item, pcb_model.Via):
                    item_kind = "via"
                else:
                    item_kind = "track"
            layer = item_layers[0] if item_layers else None
            if not resolver.applies(rule, layer, _context(item, resolver, layer)):
                continue
            builder.add(
                "DRC-DISALLOW", "error",
                f"manufacturer rule {name} disallows this {item_kind}",
                [{"id": item.id, "kind": item_kind, "net": item.net,
                  "layers": item_layers}],
                measured=1, required=0,
                details={"rule": name, "assertion": assertion},
            )


def _check_silk(board, resolver, builder):
    if not board.silk:
        return
    builder.check("silk")
    pads = [pad for pad in board.pads if pad.geometry is not None]
    openings = [pad.geometry.buffer(_mask_margin(board, pad)) for pad in pads]
    tree = STRtree(openings) if pads else None
    for item in board.silk:
        context = {"A.Type": "Graphic", "A.Layer": item.layer, "A.Pad_Type": ""}
        if item.kind == "line":
            width = resolver.minimum("line_width", layer=item.layer, context=context)
            if width is not None and item.width > 0 and item.width < width.value - TOL:
                builder.add("DRC-SILK-WIDTH", "error",
                            f"silkscreen line width {item.width:.3f} mm is below {width.value:.3f} mm",
                            [{"id": item.id, "kind": "silk", "layer": item.layer, "reference": item.part}],
                            measured=item.width, required=width.value, constraint=width,
                            geometry_status=item.status)
        elif item.kind == "text":
            height = resolver.minimum("text_height", layer=item.layer, context=context)
            if height is not None and item.size < height.value - TOL:
                builder.add("DRC-SILK-TEXT", "error",
                            f"silkscreen text height {item.size:.3f} mm is below {height.value:.3f} mm",
                            [{"id": item.id, "kind": "silk", "layer": item.layer, "reference": item.part}],
                            measured=item.size, required=height.value, constraint=height,
                            geometry_status=item.status, id_keys=[item.id, "height"])
            thickness = resolver.minimum("text_thickness", layer=item.layer, context=context)
            if thickness is not None and item.thickness < thickness.value - TOL:
                builder.add("DRC-SILK-TEXT", "error",
                            f"silkscreen text stroke {item.thickness:.3f} mm is below {thickness.value:.3f} mm",
                            [{"id": item.id, "kind": "silk", "layer": item.layer, "reference": item.part}],
                            measured=item.thickness, required=thickness.value, constraint=thickness,
                            geometry_status=item.status, id_keys=[item.id, "thickness"])
        if item.geometry is None or tree is None:
            continue
        clearance = resolver.minimum("silk_clearance", layer=item.layer,
                                     context={"A.Type": "Graphic", "B.Type": "Pad", "A.Layer": item.layer})
        if clearance is None:
            continue
        for index in tree.query(item.geometry.buffer(clearance.value), predicate="intersects"):
            pad = pads[int(index)]
            distance = item.geometry.distance(openings[int(index)])
            if distance < clearance.value - TOL:
                builder.add("DRC-SILK-PAD", "warning",
                            f"silkscreen to pad opening {distance:.3f} mm is below {clearance.value:.3f} mm",
                            [{"id": item.id, "kind": "silk", "layer": item.layer, "reference": item.part},
                             {"id": pad.id, "kind": "pad", "reference": pad.part, "pad": pad.number}],
                            measured=distance, required=clearance.value, constraint=clearance,
                            geometry_status="bounded" if item.status != "exact" else "exact")
                break


def _mask_margin(board, pad) -> float:
    if pad.mask_margin is not None:
        return float(pad.mask_margin)
    value = board.rules.get("pad_to_mask_clearance", 0.0)
    return float(value) if isinstance(value, (int, float)) else 0.0


def _mask_sides(pad):
    # Legacy authoring records did not carry mask layers. Infer outer pad
    # apertures only for those records, not for native/explicitly masked pads.
    if pad.mask_layers is not None:
        return {layer.replace(".Mask", ".Cu") for layer in pad.mask_layers}
    return set(pad.layers) & {"F.Cu", "B.Cu"}


def _check_mask(board, resolver, builder):
    bridge = resolver.minimum("mask_bridge")
    to_copper = resolver.minimum("mask_to_copper")
    if bridge is None and to_copper is None:
        return
    builder.check("mask")
    pads = [pad for pad in board.pads if pad.geometry is not None and pad.pad_type != "np_thru_hole"
            and _mask_sides(pad)]
    openings = {pad.id: pad.geometry.buffer(_mask_margin(board, pad)) for pad in pads}
    pads = [pad for pad in pads if not openings[pad.id].is_empty]
    if bridge is not None and len(pads) > 1:
        tree = STRtree([openings[pad.id] for pad in pads])
        for index, pad in enumerate(pads):
            for other_index in tree.query(openings[pad.id].buffer(bridge.value), predicate="intersects"):
                other_index = int(other_index)
                if other_index <= index:
                    continue
                other = pads[other_index]
                if not (_mask_sides(pad) & _mask_sides(other)):
                    continue
                if pad.net is not None and pad.net == other.net:
                    continue
                if (pad.part == other.part
                        and board.rules.get("allow_soldermask_bridges_in_footprints")):
                    continue
                distance = openings[pad.id].distance(openings[other.id])
                if distance < bridge.value - TOL:
                    builder.add("DRC-MASK-WEB", "error",
                                f"solder mask web {distance:.3f} mm is below {bridge.value:.3f} mm",
                                [{"id": pad.id, "kind": "pad", "reference": pad.part, "pad": pad.number},
                                 {"id": other.id, "kind": "pad", "reference": other.part, "pad": other.number}],
                                measured=distance, required=bridge.value, constraint=bridge)
    if to_copper is not None:
        copper = board.copper_objects()
        tree = STRtree([item.geometry for item in copper]) if copper else None
        if tree is None:
            return
        for pad in pads:
            opening = openings[pad.id]
            sides = _mask_sides(pad)
            for index in tree.query(opening.buffer(to_copper.value), predicate="intersects"):
                item = copper[int(index)]
                if item.id == pad.id or item.net == pad.net:
                    continue
                if sides and not (set(item.layers) & sides):
                    continue
                distance = opening.distance(item.geometry)
                if distance < to_copper.value - TOL:
                    builder.add("DRC-MASK-COPPER", "error",
                                f"solder mask opening to copper {distance:.3f} mm is below {to_copper.value:.3f} mm",
                                [{"id": pad.id, "kind": "pad", "reference": pad.part, "pad": pad.number},
                                 {"id": item.id, "kind": item.kind, "net": item.net}],
                                measured=distance, required=to_copper.value, constraint=to_copper)
                    break


def _check_zones(board, builder):
    builder.check("zones")
    for zone in board.zones:
        if zone.is_keepout:
            continue
        if not zone.fills:
            builder.unsupported_add(f"zone {zone.name or zone.id} has no stored fill; refill before verification")


def _required_coverage(board, resolver, builder):
    """Refuse to call a class of check clean when no constraint exists for it."""
    requirements = []
    if board.tracks:
        requirements.append(("track_width", "track width"))
    if board.vias:
        requirements.extend([
            ("via_diameter", "via diameter"),
            ("via_drill", "via drill"),
            ("via_ring", "via annular ring"),
        ])
    plated = any(pad.plated and pad.drill_mm > 0 for pad in board.pads)
    npth = any(pad.pad_type == "np_thru_hole" and pad.drill_mm > 0 for pad in board.pads)
    plated_slots = any(pad.plated and pad.drill_mm > 0 and _is_slot(pad) for pad in board.pads)
    npth_slots = any(pad.pad_type == "np_thru_hole" and pad.drill_mm > 0 and _is_slot(pad)
                     for pad in board.pads)
    if plated:
        requirements.extend([("pth_drill", "plated hole size"), ("pth_ring", "plated annular ring")])
    if npth:
        requirements.append(("npth_drill", "non-plated hole size"))
    if plated_slots:
        requirements.append(("slot", "plated slot width"))
    if npth_slots:
        requirements.append(("npth_slot", "non-plated slot width"))
    if board.holes:
        requirements.extend([("hole_to_hole", "hole-to-hole spacing"), ("hole_clearance", "hole clearance")])
    if board.outline is not None and board.copper_objects():
        requirements.append(("edge_clearance", "copper-to-edge clearance"))
    if len({item.net for item in board.copper_objects() if item.net}) > 1:
        requirements.append(("clearance", "copper clearance"))
    for kind, label in requirements:
        if not resolver.has_kind(kind):
            builder.unsupported_add(f"no {label} constraint is available")


def check(input_path, *, board_path=None, manufacturer_name=None, profile_id=None,
          stackup_id=None, dataset_path=None, overrides=None,
          refill_zones=False, require_current_zones=False) -> dict:
    board_file, project_path = _resolve(input_path, board_path)
    board = pcb_model.load(board_file)
    catalog, profile, stackup, selection = _manufacturer(
        Path(input_path), project_path, manufacturer_name, profile_id, stackup_id, dataset_path,
        project_context=board.project_context,
    )
    resolver = constraints.ConstraintResolver(
        project_path or input_path, catalog=catalog, profile=profile, stackup=stackup,
        overrides=overrides or {}, board_rules=board.rules, project_context=board.project_context, board=board,
        board_path=board_file if board_path is not None else None,
    )
    fill_report = None
    if refill_zones:
        fill_report = zone_fill.fill(board, resolver)
        zone_fill.compare(board, fill_report)
        zone_fill.apply(board, fill_report)
        freshness = {
            "status": "generated",
            "fingerprint": fill_report.fingerprint,
            "evidence": None,
        }
    else:
        freshness = fill_io.freshness(board, resolver, board_file)
    connectivity = pcb_connectivity.analyze(board)
    compatibility = manufacturer.board_compatibility(
        profile, stackup, board, resolver.board_rules
    ) if profile is not None else None
    builder = _Builder()
    builder.unsupported.update(board.unsupported)
    builder.unsupported.update(connectivity.unsupported)
    builder.unsupported.update(resolver.unsupported)
    builder.unsupported.update(resolver.warnings)
    constraints_freshness = None
    if board.constraints_fingerprint:
        from . import constraint_bundle
        expected = constraint_bundle.fingerprint(board, resolver)
        constraints_freshness = {
            "status": (
                "fresh" if expected == board.constraints_fingerprint else "stale"
            ),
            "recorded": board.constraints_fingerprint,
            "expected": expected,
        }
        if constraints_freshness["status"] == "stale":
            builder.unsupported_add(
                "authoring constraints fingerprint is stale for the current "
                "project or manufacturer configuration"
            )
    if compatibility is not None:
        builder.unsupported.update(compatibility["errors"])
        builder.not_run.update(compatibility["unknown"])
    active_zones = [zone for zone in board.zones if not zone.is_keepout]
    if active_zones and freshness["status"] not in ("fresh", "generated"):
        if require_current_zones:
            builder.unsupported_add(
                f"zone fill freshness is {freshness['status']}; refill or provide matching evidence"
            )
        else:
            builder.not_run.add(f"zone fill freshness: {freshness['status']}")
    if fill_report is not None:
        builder.unsupported.update(fill_report.unsupported)
        for finding in fill_report.findings:
            builder.add(
                "DRC-ZONE-FILL", finding.severity, finding.message,
                [{"id": finding.pad or finding.zone, "kind": "zone",
                  "zone": finding.zone, "layer": finding.layer, "pad": finding.pad}],
                id_keys=[finding.rule, finding.zone, finding.layer, finding.pad, finding.message],
                details={"zone_rule": finding.rule},
            )
    _check_outline(board, builder)
    _check_connectivity(connectivity, builder)
    _check_tracks(board, resolver, builder)
    _check_vias(board, resolver, builder)
    _check_holes(board, resolver, builder)
    _check_clearance(board, resolver, builder)
    _check_edges(board, resolver, builder)
    _check_keepouts(board, builder)
    _check_disallow(board, resolver, builder)
    _check_silk(board, resolver, builder)
    _check_mask(board, resolver, builder)
    _check_zones(board, builder)
    _required_coverage(board, resolver, builder)
    # Rules that are present in a selected profile but not evaluated must not
    # be silently treated as clean coverage.
    unsupported_kinds = {
        "assertion": "custom rule assertion",
    }
    for rule in resolver.rules:
        if str(rule.get("kind")) in unsupported_kinds:
            builder.unsupported_add(f"{unsupported_kinds[str(rule.get('kind'))]} rules are not evaluated")
    # Conditions are parsed lazily during checks; capture unsupported ones
    # discovered after the initial resolver snapshot.
    builder.unsupported.update(resolver.unsupported)
    suppressed = []
    for finding in builder.findings:
        key = SEVERITY_KEY.get(str(finding.get("rule")))
        constraint = finding.get("constraint") or {}
        provenance = constraint.get("provenance", []) if isinstance(constraint, dict) else []
        fabrication = any(
            item.get("origin") == "manufacturer"
            or "manufacturer profile" in str(item.get("source", ""))
            or str(item.get("source", "")).endswith(".kicad_dru")
            for item in provenance
        )
        if fabrication:
            finding["category"] = "fabrication"
            project_severity = resolver.severity(key, finding["severity"]) if key else "error"
            finding["project_severity"] = project_severity
            if project_severity == "ignore":
                finding["suppressed_by_project_severity"] = True
        elif finding["rule"] in ("DRC-SHORT", "DRC-OPEN"):
            finding["category"] = "connectivity"
        elif finding["rule"] == "DRC-ZONE-FILL":
            finding["category"] = "zone_fill"
        else:
            finding["category"] = "electrical"
            if key:
                project_severity = resolver.severity(key, finding["severity"])
                if project_severity == "ignore":
                    finding["severity"] = "ignore"
                    suppressed.append(finding)
                    continue
                finding["severity"] = project_severity
    findings = sorted(
        (item for item in builder.findings if item["severity"] != "ignore"),
        key=lambda item: (item["rule"], item["id"]),
    )
    errors = sum(1 for item in findings if item["severity"] == "error")
    warnings = sum(1 for item in findings if item["severity"] == "warning")
    summary = {
        "pads": len(board.pads),
        "tracks": len(board.tracks),
        "vias": len(board.vias),
        "holes": len(board.holes),
        "copper_objects": len(board.copper_objects()),
        "physical_components": len(connectivity.components),
        "logical_nets": len(connectivity.nets),
        "open_nets": sum(1 for net in connectivity.nets.values() if net.missing),
        "shorts": len(connectivity.shorts),
        "findings": len(findings),
        "errors": errors,
        "warnings": warnings,
        "suppressed": len(suppressed),
        "near_misses": len(builder.near_misses),
        "unsupported": len(builder.unsupported),
    }
    status = "incomplete" if builder.unsupported else ("violations" if findings else "clean")
    return {
        "schema": SCHEMA,
        "status": status,
        "source": str(board_file),
        "project": str(project_path) if project_path is not None else None,
        "manufacturer": catalog.get("manufacturer") if catalog else None,
        "profile": profile.get("id") if profile else None,
        "stackup": stackup.get("id") if stackup else None,
        "dataset_version": profile.get("dataset_version") if profile else None,
        "constraints": resolver.describe(),
        "summary": summary,
        "findings": findings,
        "near_misses": builder.near_misses,
        "suppressed": suppressed,
        "connectivity": {
            "summary": connectivity.to_dict()["summary"],
            "nets": connectivity.to_dict()["nets"],
            "shorts": connectivity.shorts,
            "opens": connectivity.opens,
        },
        "coverage": {
            "evaluated": sorted(builder.checked),
            "not_run": sorted(builder.not_run),
            "unsupported": sorted(builder.unsupported),
        },
        "zone_fill": fill_report.to_dict() if fill_report is not None else None,
        "zone_freshness": freshness,
        "constraints_freshness": constraints_freshness,
        "manufacturer_compatibility": compatibility,
        "policy": "Standalone physical connectivity, copper, hole, edge and keepout checks. Unsupported rules are incomplete, not clean.",
    }


def exit_code(report, strict=False) -> int:
    if strict and report.get("status") == "incomplete":
        return 3
    if report.get("findings"):
        return 1
    return 0


def report_text(report) -> str:
    summary = report.get("summary", {})
    lines = [
        f"DRC {report.get('status')} ({report.get('profile') or 'project rules'}): "
        f"{summary.get('pads', 0)} pads, {summary.get('tracks', 0)} tracks, "
        f"{summary.get('vias', 0)} vias, {summary.get('open_nets', 0)} open nets, "
        f"{summary.get('shorts', 0)} shorts, {summary.get('findings', 0)} findings"
    ]
    lines.extend(
        f"{finding['severity']} {finding['rule']} {finding['id']}: {finding['message']}"
        for finding in report.get("findings", [])
    )
    for item in report.get("coverage", {}).get("unsupported", []):
        lines.append(f"unsupported: {item}")
    lines.append(report.get("policy", ""))
    return "\n".join(line for line in lines if line)
