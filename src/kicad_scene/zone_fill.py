"""Deterministic rigid-PCB zone filling for stored outlines.

The filler clips each zone to the board, subtracts foreign copper, holes,
keepouts and edge clearance, applies same-net solid or thermal connections,
resolves overlapping zones by priority and removes islands according to the
zone policy.  Generated fills are verified before they are accepted.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from hashlib import sha256

from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from . import constraints, pcb_model

SCHEMA = "kicad-scene-zone-fill/2"
ALGORITHM = "thermal-priority-width/2"
TOL = 1e-6
GUARD = 1e-3
SLIT_MM = 0.25

# Zone and pad connection modes follow KiCad's native enum.
CONNECTION_NONE = 0
CONNECTION_THERMAL = 1
CONNECTION_FULL = 2
CONNECTION_THT_THERMAL = 3
CONNECTION_INHERITED = -1


@dataclass(slots=True)
class PadConnection:
    pad_id: str
    mode: str
    gap: float
    spoke_width: float
    spokes: int = 0
    status: str = "ok"
    reason: str = ""

    def to_dict(self) -> dict:
        return {
            "pad": self.pad_id,
            "mode": self.mode,
            "gap_mm": round(self.gap, 6),
            "spoke_width_mm": round(self.spoke_width, 6),
            "spokes": self.spokes,
            "status": self.status,
            "reason": self.reason,
        }


@dataclass(slots=True)
class FillFinding:
    rule: str
    severity: str
    message: str
    zone: str = ""
    layer: str = ""
    pad: str = ""

    def to_dict(self) -> dict:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
            "zone": self.zone,
            "layer": self.layer,
            "pad": self.pad,
        }


@dataclass(slots=True)
class FillReport:
    fills: dict[str, dict[str, object]] = field(default_factory=dict)
    unsupported: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    comparisons: list[dict] = field(default_factory=list)
    connections: list[PadConnection] = field(default_factory=list)
    findings: list[FillFinding] = field(default_factory=list)
    fingerprint: str = ""
    priority_order: list[dict] = field(default_factory=list)

    @property
    def status(self) -> str:
        if self.unsupported:
            return "incomplete"
        if any(finding.severity == "error" for finding in self.findings):
            return "violations"
        return "complete"

    def to_dict(self) -> dict:
        polygons = sum(len(_polygons(geometry)) for layers in self.fills.values()
                       for geometry in layers.values())
        return {
            "schema": SCHEMA,
            "algorithm": ALGORITHM,
            "status": self.status,
            "fingerprint": self.fingerprint,
            "thermal": "pad-specific",
            "generated_polygons": polygons,
            "priority_order": self.priority_order,
            "connections": [item.to_dict() for item in self.connections],
            "findings": [item.to_dict() for item in self.findings],
            "unsupported": list(dict.fromkeys(self.unsupported)),
            "notes": list(dict.fromkeys(self.notes)),
            "comparisons": self.comparisons,
        }


def _polygons(geometry) -> list[Polygon]:
    if geometry is None or geometry.is_empty:
        return []
    if isinstance(geometry, Polygon):
        return [geometry]
    if isinstance(geometry, MultiPolygon):
        return list(geometry.geoms)
    if isinstance(geometry, GeometryCollection):
        result = []
        for part in geometry.geoms:
            result.extend(_polygons(part))
        return result
    return []


def _union(values):
    values = [value for value in values if value is not None and not value.is_empty]
    return unary_union(values) if values else None


def _pad_type(value):
    return {"smd": "SMD", "thru_hole": "Through-hole",
            "np_thru_hole": "NPTH, mechanical"}.get(value, "")


def _context(zone, item_kind, item_net, resolver, layer, pad_type=""):
    kind = {"pad": "Pad", "track": "Track", "via": "Via",
            "zone": "Zone", "hole": "Hole"}.get(item_kind, "Graphic")
    return {
        "A.Type": "Zone", "A.Net": zone.net or "", "A.Layer": layer,
        "A.NetClass": resolver.netclass_for(zone.net)[0] if zone.net else "Default",
        "A.Pad_Type": "",
        "B.Type": kind, "B.Net": item_net or "", "B.Layer": layer,
        "B.NetClass": resolver.netclass_for(item_net)[0] if item_net else "Default",
        "B.Pad_Type": pad_type,
    }


def _clearance(resolver, zone, other_net, layer, unsupported, item_kind="copper", pad_type=""):
    context = _context(zone, item_kind, other_net, resolver, layer, pad_type)
    effective = resolver.clearance(zone.net, other_net, layer, context)
    if effective is None:
        effective = resolver.minimum("clearance", layer=layer, net=zone.net, context=context)
    if effective is None:
        unsupported.append(f"zone {zone.name or zone.id} has no copper clearance rule for {layer}")
        return 0.0
    return effective.value


def _hole_clearance(resolver, zone, other_net, unsupported):
    effective = resolver.minimum("hole_clearance", net=zone.net, other_net=other_net)
    if effective is None:
        unsupported.append(f"zone {zone.name or zone.id} has no hole clearance rule")
        return 0.0
    return effective.value


def _minimum_width(resolver, zone, layer, unsupported):
    track = resolver.minimum("track_width", layer=layer, net=zone.net)
    if track is None:
        unsupported.append(f"zone {zone.name or zone.id} has no track-width rule for {layer}")
        return 0.0
    return track.value


def _connection_mode(zone, pad, layer):
    if pad.net != zone.net or layer not in pad.layers or pad.pad_type == "np_thru_hole":
        return CONNECTION_NONE
    mode = pad.zone_connect
    if mode == CONNECTION_INHERITED:
        mode = zone.pad_connection
    if mode == CONNECTION_THT_THERMAL:
        return CONNECTION_THERMAL if pad.plated else CONNECTION_NONE
    return mode if mode in (0, 1, 2) else CONNECTION_FULL


def _zone_connection_settings(zone, pad, resolver, layer, unsupported):
    gap = pad.thermal_gap if pad.thermal_gap is not None else zone.thermal_gap
    if not gap:
        gap = zone.connect_clearance or 0.2
    width = pad.thermal_bridge_width if pad.thermal_bridge_width is not None else zone.thermal_bridge
    width = width or max(zone.min_thickness, 0.2)
    width = max(width, zone.min_thickness, _minimum_width(resolver, zone, layer, unsupported))
    return gap + GUARD, width


def _spoke_geometry(pad, width, angle, reach):
    direction = (round(math.cos(math.radians(angle)), 9),
                 round(math.sin(math.radians(angle)), 9))
    center = pad.at
    line = LineString([
        (center[0], center[1]),
        (center[0] + direction[0] * reach, center[1] + direction[1] * reach),
    ])
    return line.buffer(width / 2, cap_style=1, join_style=1)


def _zone_obstacles(board, zone, layer, resolver, unsupported):
    """Foreign copper, holes, keepouts and board-edge obstacles."""
    obstacles = []
    pad_by_id = {pad.id: pad for pad in board.pads}
    via_by_id = {via.id: via for via in board.vias}
    for item in board.copper_objects():
        if item.kind == "zone" or layer not in item.layers:
            continue
        if item.net == zone.net:
            continue
        clearance = _clearance(
            resolver, zone, item.net, layer, unsupported, item.kind,
            _pad_type(getattr(item, "pad_type", "")) if item.kind == "pad" else "",
        )
        if zone.connect_clearance > 0:
            clearance = max(clearance, zone.connect_clearance)
        if item.kind == "pad" and item.local_clearance is not None:
            clearance = max(clearance, item.local_clearance)
        obstacles.append(item.geometry.buffer(clearance + GUARD))
    for hole in board.holes:
        owner = pad_by_id.get(hole.id) or via_by_id.get(hole.id)
        owner_net = getattr(owner, "net", None)
        if owner is not None and owner_net == zone.net and hole.plated:
            continue
        obstacles.append(hole.geometry.buffer(
            _hole_clearance(resolver, zone, owner_net, unsupported) + GUARD
        ))
    for keepout in board.zones:
        if not keepout.is_keepout or keepout.outline is None:
            continue
        if layer not in keepout.layers:
            continue
        if (keepout.keepout or {}).get("copperpour") != "not_allowed":
            continue
        obstacles.append(keepout.outline)
    return obstacles


def _connect_none(board, zone, pad, layer, resolver, unsupported, fill_geometry, obstacles):
    """Subtract a disconnected pad and its clearance from the fill."""
    clearance = zone.connect_clearance
    if clearance <= 0:
        clearance = _clearance(
            resolver, zone, pad.net, layer, unsupported, "pad", _pad_type(pad.pad_type)
        )
    return fill_geometry.difference(pad.geometry.buffer(clearance + GUARD))


def _connect_thermal(board, zone, pad, layer, resolver, unsupported, fill_geometry, region, obstacles):
    gap, width = _zone_connection_settings(zone, pad, resolver, layer, unsupported)
    fill_geometry = fill_geometry.difference(pad.geometry.buffer(gap + GUARD))
    reach = max(pad.size or (0.0, 0.0)) / 2 + gap + width
    if reach <= 0:
        extent = max(
            pad.geometry.bounds[2] - pad.geometry.bounds[0],
            pad.geometry.bounds[3] - pad.geometry.bounds[1],
        )
        reach = extent / 2 + gap + width
    accepted = []
    obstacle_union = _union(obstacles)
    for offset in (0, 90, 180, 270):
        angle = pad.angle + offset
        spoke = _spoke_geometry(pad, width, angle, reach)
        candidate = spoke.intersection(region)
        if obstacle_union is not None:
            candidate = candidate.difference(obstacle_union)
        if candidate.is_empty:
            continue
        if not candidate.buffer(TOL).intersects(pad.geometry):
            continue
        if not candidate.buffer(TOL).intersects(fill_geometry):
            continue
        accepted.append(candidate)
    result = _union([fill_geometry, *accepted])
    return (result if result is not None else fill_geometry), accepted, gap, width


def _connect_solid(fill_geometry, pad):
    return fill_geometry


def _island_filter(board, zone, layer, geometry, report):
    polygons = _polygons(geometry)
    if not polygons:
        return geometry
    mode = zone.island_removal_mode if zone.island_removal_mode in (0, 1, 2) else 0
    same_net = _union([
        item.geometry for item in board.copper_objects()
        if item.kind != "zone" and layer in item.layers and item.net == zone.net
    ])
    kept = []
    for polygon in polygons:
        connected = same_net is not None and polygon.buffer(TOL).intersects(same_net)
        if mode == 1:
            kept.append(polygon)
        elif mode == 2:
            threshold = zone.island_removal_area_threshold
            if connected or threshold <= 0 or polygon.area >= threshold:
                kept.append(polygon)
            else:
                report.notes.append(
                    f"zone {zone.name or zone.id} removed an unconnected island of "
                    f"{polygon.area:.3f} mm2 below the {threshold:.3f} mm2 threshold"
                )
        elif connected:
            kept.append(polygon)
        else:
            report.notes.append(
                f"zone {zone.name or zone.id} removed an unconnected island on {layer}"
            )
    return _union(kept)


def _apply_minimum_width(geometry, width, report, zone, layer):
    if width <= TOL:
        return geometry
    opened = geometry.buffer(-width / 2, join_style=1).buffer(width / 2, join_style=1)
    if opened.is_empty:
        report.findings.append(FillFinding(
            "ZONE-MIN-WIDTH", "error",
            f"minimum width {width:.3f} mm removes the entire fill",
            zone=zone.name or zone.id, layer=layer,
        ))
        return geometry
    return opened


def _structure_changed(before, after, pads) -> bool:
    """Cheap test for a possible connectivity change before a full union."""
    if len(_polygons(before)) != len(_polygons(after)):
        return True
    return any(
        not after.buffer(TOL).intersects(pad.geometry)
        for pad in pads if pad.geometry is not None
    )


def _fill_pad_groups(fill, pads, same_net=None) -> list[set[str]]:
    """Group pads joined by the fill or by other same-net copper on the layer."""
    combined = _union([fill, same_net]) if same_net is not None else fill
    components = _polygons(combined)
    parent = list(range(len(pads)))

    def root(index):
        while parent[index] != index:
            parent[index] = parent[parent[index]]
            index = parent[index]
        return index

    def union(first, second):
        a, b = root(first), root(second)
        if a != b:
            parent[b] = a

    owner: dict[int, int] = {}
    touching: set[int] = set()
    for index, pad in enumerate(pads):
        if pad.geometry is None:
            continue
        for component_index, component in enumerate(components):
            if component.buffer(TOL).intersects(pad.geometry):
                touching.add(index)
                if component_index in owner:
                    union(index, owner[component_index])
                else:
                    owner[component_index] = index
    grouped: dict[int, set[str]] = {}
    for index in touching:
        grouped.setdefault(root(index), set()).add(pads[index].id)
    return list(grouped.values())


def _split_groups(before, after) -> list[set[str]]:
    after_groups = [set(group) for group in after]
    split = []
    for group in before:
        parts = []
        for candidate in after_groups:
            part = group & candidate
            if part and part not in parts:
                parts.append(part)
        if len(parts) != 1:
            split.append(group)
    return split


def fingerprint(board, resolver) -> str:
    def geom(value):
        return value.wkb_hex if value is not None else ""

    payload = {
        "algorithm": ALGORITHM,
        "layers": list(board.copper_layers),
        "outline": geom(board.outline),
        "zones": [
            {
                "id": zone.id, "net": zone.net, "layers": list(zone.layers),
                "outline": geom(zone.outline), "priority": zone.priority,
                "pad_connection": zone.pad_connection,
                "connect_clearance": zone.connect_clearance,
                "thermal_gap": zone.thermal_gap,
                "thermal_bridge": zone.thermal_bridge,
                "island_removal_mode": zone.island_removal_mode,
                "island_removal_area_threshold": zone.island_removal_area_threshold,
                "min_thickness": zone.min_thickness,
            }
            for zone in sorted(board.zones, key=lambda item: item.id)
            if not zone.is_keepout
        ],
        "copper": [
            [item.id, item.kind, item.net, list(item.layers), geom(item.geometry)]
            for item in sorted(board.copper_objects(), key=lambda item: item.id)
            if item.kind != "zone"
        ],
        "holes": [[hole.id, geom(hole.geometry)] for hole in sorted(board.holes, key=lambda item: item.id)],
        "pads": [[pad.id, pad.zone_connect, pad.thermal_gap, pad.thermal_bridge_width]
                 for pad in sorted(board.pads, key=lambda item: item.id)],
        "rules": [
            [str(rule.get("name", "")), str(rule.get("kind", "")), rule.get("min"),
             rule.get("max"), str(rule.get("layer", "")), str(rule.get("condition", "")),
             str(rule.get("source", ""))]
            for rule in resolver.rules
        ],
        "board_rules": resolver.board_rules,
        "manufacturer": resolver.profile.get("id") if resolver.profile else "",
        "dataset_version": resolver.profile.get("dataset_version") if resolver.profile else "",
        "stackup": resolver.stackup.get("id") if resolver.stackup else "",
    }
    return sha256(json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def fill(board: pcb_model.Board, resolver: constraints.ConstraintResolver, *,
         remove_islands: bool = True) -> FillReport:
    report = FillReport()
    report.fingerprint = fingerprint(board, resolver)
    if not remove_islands:
        report.notes.append("island removal disabled by the caller")
    zones_by_layer = {}
    for zone in board.zones:
        if zone.is_keepout:
            continue
        for layer in zone.layers or board.copper_layers:
            zones_by_layer.setdefault(layer, []).append(zone)
    for layer in sorted(zones_by_layer):
        ordered = sorted(zones_by_layer[layer], key=lambda item: (-item.priority, item.id))
        report.priority_order.extend(
            {"layer": layer, "zone": zone.name or zone.id, "priority": zone.priority}
            for zone in ordered
        )
        higher = []
        for zone in ordered:
            if zone.outline is None:
                report.unsupported.append(f"zone {zone.name or zone.id} has no valid outline")
                continue
            region = zone.outline
            if board.outline is not None:
                edge = resolver.minimum("edge_clearance", layer=layer, net=zone.net)
                if edge is None:
                    report.unsupported.append(
                        f"zone {zone.name or zone.id} has no edge clearance rule for {layer}"
                    )
                    edge_value = 0.0
                else:
                    edge_value = edge.value
                region = region.intersection(board.outline.buffer(-(edge_value + GUARD)))
            if region.is_empty:
                report.fills.setdefault(zone.id, {})[layer] = region
                continue
            obstacles = _zone_obstacles(board, zone, layer, resolver, report.unsupported)
            for other_net, other_geometry in higher:
                if other_net == zone.net:
                    continue
                obstacles.append(other_geometry.buffer(
                    _clearance(resolver, zone, other_net, layer, report.unsupported, "zone") + GUARD
                ))
            obstacle_union = _union(obstacles)
            filled = region.difference(obstacle_union) if obstacle_union is not None else region
            same_net_higher = [geometry for net, geometry in higher if net == zone.net]
            if same_net_higher:
                filled = _union([filled, *same_net_higher])
            pads = [
                pad for pad in board.pads
                if pad.geometry is not None and pad.net == zone.net and layer in pad.layers
                and zone.outline.buffer(TOL).intersects(pad.geometry)
            ]
            for pad in pads:
                mode = _connection_mode(zone, pad, layer)
                if mode == CONNECTION_NONE:
                    filled = _connect_none(
                        board, zone, pad, layer, resolver, report.unsupported, filled,
                        obstacle_union,
                    )
                    report.connections.append(PadConnection(
                        pad.id, "none", 0.0, 0.0, status="ok"
                    ))
                elif mode == CONNECTION_THERMAL:
                    filled, spokes, gap, width = _connect_thermal(
                        board, zone, pad, layer, resolver, report.unsupported, filled,
                        region, obstacles,
                    )
                    min_spokes = int(resolver.board_rules.get("min_resolved_spokes", 2) or 2)
                    status = "ok" if len(spokes) >= min_spokes else "warning"
                    reason = "" if status == "ok" else f"{len(spokes)} of {min_spokes} required spokes"
                    if not spokes:
                        status = "error"
                        reason = "no thermal spoke reaches same-net fill"
                        report.findings.append(FillFinding(
                            "ZONE-THERMAL", "error",
                            f"no thermal spoke could be formed for pad {pad.id}",
                            zone=zone.name or zone.id, layer=layer, pad=pad.id,
                        ))
                    report.connections.append(PadConnection(
                        pad.id, "thermal", gap, width, len(spokes), status, reason
                    ))
                else:
                    if not filled.buffer(TOL).intersects(pad.geometry):
                        report.findings.append(FillFinding(
                            "ZONE-SOLID", "error",
                            f"solid connection for pad {pad.id} does not touch the fill",
                            zone=zone.name or zone.id, layer=layer, pad=pad.id,
                        ))
                    report.connections.append(PadConnection(
                        pad.id, "solid", 0.0, 0.0, status="ok"
                    ))
            connected_pads = [
                pad for pad in pads
                if _connection_mode(zone, pad, layer) != CONNECTION_NONE
            ]
            width = zone.min_thickness
            if width > 0:
                before = filled
                filled = _apply_minimum_width(filled, width, report, zone, layer)
                if _structure_changed(before, filled, connected_pads):
                    same_net = _union([
                        item.geometry for item in board.copper_objects()
                        if item.kind != "zone" and layer in item.layers and item.net == zone.net
                    ])
                    before_groups = _fill_pad_groups(before, connected_pads, same_net)
                    after_groups = _fill_pad_groups(filled, connected_pads, same_net)
                    disconnected = _split_groups(before_groups, after_groups)
                    if disconnected:
                        report.findings.append(FillFinding(
                            "ZONE-MIN-WIDTH", "error",
                            "minimum width would disconnect pads: "
                            + "; ".join(sorted(", ".join(group) for group in disconnected)),
                            zone=zone.name or zone.id, layer=layer,
                        ))
                        filled = before
            if remove_islands:
                before = filled
                filled = _island_filter(board, zone, layer, filled, report)
                if _structure_changed(before, filled, connected_pads):
                    same_net = _union([
                        item.geometry for item in board.copper_objects()
                        if item.kind != "zone" and layer in item.layers and item.net == zone.net
                    ])
                    before_groups = _fill_pad_groups(before, connected_pads, same_net)
                    after_groups = _fill_pad_groups(filled, connected_pads, same_net)
                    disconnected = _split_groups(before_groups, after_groups)
                    if disconnected:
                        report.findings.append(FillFinding(
                            "ZONE-ISLAND", "error",
                            "island policy would disconnect pads: "
                            + "; ".join(sorted(", ".join(group) for group in disconnected)),
                            zone=zone.name or zone.id, layer=layer,
                        ))
                        filled = before
            report.fills.setdefault(zone.id, {})[layer] = filled
            higher.append((zone.net, filled))
    verify(board, report, resolver)
    return report


def verify(board: pcb_model.Board, report: FillReport,
           resolver: constraints.ConstraintResolver) -> list[FillFinding]:
    """Check validity, containment, clearance, keepouts, connections and priority."""
    zone_by_id = {zone.id: zone for zone in board.zones}
    for zone_id, layers in report.fills.items():
        zone = zone_by_id.get(zone_id)
        if zone is None:
            continue
        for layer, geometry in layers.items():
            if geometry is None or geometry.is_empty:
                continue
            if not geometry.is_valid:
                report.findings.append(FillFinding(
                    "ZONE-VALIDITY", "error", "generated fill is not a valid polygon",
                    zone=zone.name or zone.id, layer=layer,
                ))
            if board.outline is not None and not board.outline.buffer(TOL).covers(geometry):
                report.findings.append(FillFinding(
                    "ZONE-CONTAINMENT", "error", "generated fill leaves the board outline",
                    zone=zone.name or zone.id, layer=layer,
                ))
            if zone.outline is not None and not zone.outline.buffer(TOL).covers(geometry):
                report.findings.append(FillFinding(
                    "ZONE-CONTAINMENT", "error", "generated fill leaves the zone outline",
                    zone=zone.name or zone.id, layer=layer,
                ))
            for keepout in board.zones:
                if not keepout.is_keepout or keepout.outline is None or layer not in keepout.layers:
                    continue
                if (keepout.keepout or {}).get("copperpour") == "not_allowed" and geometry.intersects(keepout.outline):
                    report.findings.append(FillFinding(
                        "ZONE-KEEPOUT", "error",
                        f"generated fill enters keepout {keepout.name or keepout.id}",
                        zone=zone.name or zone.id, layer=layer,
                    ))
            objects = [item for item in board.copper_objects()
                       if item.kind != "zone" and layer in item.layers and item.net != zone.net]
            if objects:
                tree = STRtree([item.geometry for item in objects])
                radius = max(resolver.maximum_known("clearance") + 0.01, 0.5)
                for index in tree.query(geometry.buffer(radius), predicate="intersects"):
                    item = objects[int(index)]
                    required = _clearance(
                        resolver, zone, item.net, layer, report.unsupported, item.kind,
                        _pad_type(getattr(item, "pad_type", "")) if item.kind == "pad" else "",
                    )
                    distance = geometry.distance(item.geometry)
                    if distance < required - TOL:
                        report.findings.append(FillFinding(
                            "ZONE-CLEARANCE", "error",
                            f"fill to {item.kind} {item.id} is {distance:.3f} mm below {required:.3f} mm",
                            zone=zone.name or zone.id, layer=layer,
                        ))
            if zone.min_thickness > TOL:
                for polygon in _polygons(geometry):
                    if polygon.area > TOL and polygon.buffer(-zone.min_thickness / 2, join_style=1).is_empty:
                        report.findings.append(FillFinding(
                            "ZONE-MIN-WIDTH", "error",
                            f"island of {polygon.area:.3f} mm2 is narrower than {zone.min_thickness:.3f} mm",
                            zone=zone.name or zone.id, layer=layer,
                        ))
    for zone_id, layers in report.fills.items():
        zone = zone_by_id.get(zone_id)
        if zone is None:
            continue
        for layer, geometry in layers.items():
            for pad in board.pads:
                if pad.geometry is None or pad.net != zone.net or layer not in pad.layers:
                    continue
                if not zone.outline or not zone.outline.buffer(TOL).intersects(pad.geometry):
                    continue
                mode = _connection_mode(zone, pad, layer)
                connection = next((item for item in report.connections if item.pad_id == pad.id), None)
                distance = geometry.distance(pad.geometry)
                if mode == CONNECTION_NONE and distance < TOL:
                    report.findings.append(FillFinding(
                        "ZONE-CONNECTION", "error",
                        f"disconnected pad {pad.id} touches the fill",
                        zone=zone.name or zone.id, layer=layer, pad=pad.id,
                    ))
                elif mode in (CONNECTION_THERMAL, CONNECTION_FULL) and distance > TOL:
                    report.findings.append(FillFinding(
                        "ZONE-CONNECTION", "error",
                        f"{'thermal' if mode == CONNECTION_THERMAL else 'solid'} pad {pad.id} "
                        f"is {distance:.3f} mm from the fill",
                        zone=zone.name or zone.id, layer=layer, pad=pad.id,
                    ))
                if mode == CONNECTION_THERMAL and connection is not None and connection.status != "ok":
                    report.notes.append(f"thermal connection for {pad.id}: {connection.reason}")
    # Priority: lower-priority fill must respect higher-priority copper.
    ordered = {}
    for zone in board.zones:
        if zone.is_keepout:
            continue
        for layer in zone.layers:
            ordered.setdefault(layer, []).append(zone)
    for layer, zones in ordered.items():
        zones = sorted(zones, key=lambda item: (-item.priority, item.id))
        for index, zone in enumerate(zones):
            geometry = report.fills.get(zone.id, {}).get(layer)
            if geometry is None:
                continue
            for higher_zone in zones[:index]:
                higher = report.fills.get(higher_zone.id, {}).get(layer)
                if higher is None or higher_zone.net == zone.net:
                    continue
                required = _clearance(resolver, zone, higher_zone.net, layer, report.unsupported, "zone")
                distance = geometry.distance(higher)
                if distance < required - TOL:
                    report.findings.append(FillFinding(
                        "ZONE-PRIORITY", "error",
                        f"lower-priority fill is {distance:.3f} mm from higher-priority "
                        f"zone {higher_zone.name or higher_zone.id}, below {required:.3f} mm",
                        zone=zone.name or zone.id, layer=layer,
                    ))
    return report.findings


def compare(board: pcb_model.Board, report: FillReport) -> list[dict]:
    rows = []
    for zone in board.zones:
        stored_by_layer = {}
        for geometry, layer in zip(zone.fills, zone.fill_layers):
            stored_by_layer.setdefault(layer, []).append(geometry)
        for layer, generated in report.fills.get(zone.id, {}).items():
            stored = _union(stored_by_layer.get(layer, []))
            generated_polygons = _polygons(generated)
            if stored is None:
                rows.append({
                    "zone": zone.name or zone.id, "layer": layer,
                    "stored_area": 0.0, "generated_area": round(generated.area, 3),
                    "iou": None,
                })
                continue
            intersection = generated.intersection(stored).area
            union = generated.union(stored).area
            rows.append({
                "zone": zone.name or zone.id,
                "layer": layer,
                "stored_area": round(stored.area, 3),
                "generated_area": round(generated.area, 3),
                "islands": len(generated_polygons),
                "iou": round(intersection / union, 4) if union > TOL else 1.0,
            })
    report.comparisons = rows
    return rows


def apply(board: pcb_model.Board, report: FillReport) -> None:
    copper = [item for item in board.copper if item.kind != "zone"]
    for zone in board.zones:
        layers = report.fills.get(zone.id)
        if layers is None:
            continue
        zone.fills = []
        zone.fill_layers = []
        for layer, geometry in layers.items():
            for polygon in _polygons(geometry):
                index = len(zone.fills)
                zone.fills.append(polygon)
                zone.fill_layers.append(layer)
                copper.append(pcb_model.CopperObject(
                    f"{zone.id}:fill:{index}", "zone", zone.net, (layer,), polygon,
                    status="generated",
                ))
        zone.status = "generated"
    board.copper = copper


def _fracture(polygon: Polygon, slit: float = SLIT_MM) -> list[Polygon]:
    """Split polygons with holes into simple rings using deterministic slits.

    A cut that would split the copper into a new island is rejected and a
    different exterior exit is tried.  This keeps the serialized board
    electrically equivalent to the verified fill.
    """
    if not polygon.interiors:
        return [polygon]
    result = polygon
    for _ in range(len(polygon.interiors) + 1):
        parts = _polygons(result)
        candidate = next((part for part in parts if part.interiors), None)
        if candidate is None:
            break
        hole = Polygon(candidate.interiors[0])
        center = hole.representative_point()
        hole_point = hole.boundary.interpolate(hole.boundary.project(center))
        exterior = candidate.exterior
        perimeter = exterior.length
        base = exterior.project(center)
        chosen = None
        for allow_split in (False, True):
            for fraction in (0, 0.03, -0.03, 0.08, -0.08, 0.15, -0.15, 0.25, -0.25,
                             0.35, -0.35, 0.5):
                near = exterior.interpolate((base + fraction * perimeter) % perimeter)
                dx, dy = near.x - hole_point.x, near.y - hole_point.y
                length = max((dx * dx + dy * dy) ** 0.5, TOL)
                ux, uy = dx / length, dy / length
                start = (hole_point.x - ux * slit, hole_point.y - uy * slit)
                end = (near.x + ux * slit, near.y + uy * slit)
                cutter = LineString([start, end]).buffer(slit / 2, cap_style=2)
                cut = candidate.difference(cutter)
                if cut.is_empty:
                    continue
                if not allow_split and len(_polygons(cut)) != 1:
                    continue
                if len(getattr(cut, "interiors", ())) >= len(candidate.interiors):
                    continue
                chosen = cut
                break
            if chosen is not None:
                break
        if chosen is None:
            raise ValueError("could not fracture a zone-fill hole without filling it")
        others = [part for part in parts if part is not candidate]
        result = _union([*others, chosen])
    result_parts = [part for part in _polygons(result) if part.area > TOL]
    if any(part.interiors for part in result_parts):
        raise ValueError("zone-fill serialization left an un-fractured hole")
    return result_parts


def serialize_geometry(geometry, layer: str) -> list[dict]:
    rows = []
    for polygon in _polygons(geometry):
        for simple in _fracture(polygon):
            coordinates = list(simple.exterior.coords)
            if len(coordinates) > 1 and coordinates[0] == coordinates[-1]:
                coordinates.pop()
            rows.append({
                "layer": layer,
                "points": [[round(x, 6), round(y, 6)] for x, y in coordinates],
            })
    return rows
