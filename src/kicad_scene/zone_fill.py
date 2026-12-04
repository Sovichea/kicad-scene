"""Deterministic rigid-PCB zone filling for stored outlines.

The filler clips each zone to the board, subtracts foreign copper, holes,
keepouts and edge clearance, connects same-net copper solidly, and removes
islands that do not reach the zone net. Thermal spokes and zone priority are
explicit limitations; stored fills remain the default DRC input.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.ops import unary_union

from . import constraints, pcb_model

SCHEMA = "kicad-scene-zone-fill/1"
ALGORITHM = "solid-clearance/1"
TOL = 1e-6
GUARD = 1e-3


@dataclass(slots=True)
class FillReport:
    fills: dict[str, dict[str, object]] = field(default_factory=dict)
    unsupported: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    comparisons: list[dict] = field(default_factory=list)

    @property
    def status(self) -> str:
        return "incomplete" if self.unsupported else "complete"

    def to_dict(self) -> dict:
        polygons = sum(len(_polygons(geometry)) for layers in self.fills.values()
                       for geometry in layers.values())
        return {
            "schema": SCHEMA,
            "algorithm": ALGORITHM,
            "status": self.status,
            "thermal": "solid",
            "generated_polygons": polygons,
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


def _same_net_copper(board, zone, layer):
    return [
        item.geometry for item in board.copper_objects()
        if item.kind != "zone" and layer in item.layers and item.net == zone.net
    ]


def _zone_obstacles(board, zone, layer, resolver, unsupported):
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
        if item.kind == "pad" and zone.connect_clearance > 0:
            clearance = max(clearance, zone.connect_clearance)
        obstacles.append(item.geometry.buffer(clearance + GUARD))
    for hole in board.holes:
        owner = pad_by_id.get(hole.id) or via_by_id.get(hole.id)
        owner_net = getattr(owner, "net", None)
        if owner is not None and owner_net == zone.net and hole.plated:
            continue
        obstacles.append(hole.geometry.buffer(_hole_clearance(resolver, zone, owner_net, unsupported) + GUARD))
    for keepout in board.zones:
        if not keepout.is_keepout or keepout.outline is None:
            continue
        if layer not in keepout.layers:
            continue
        if (keepout.keepout or {}).get("copperpour") != "not_allowed":
            continue
        obstacles.append(keepout.outline)
    for other in board.zones:
        if other is zone or other.is_keepout or other.outline is None or layer not in other.layers:
            continue
        if other.net == zone.net:
            continue
        if zone.outline is not None and zone.outline.intersects(other.outline):
            unsupported.append(
                f"zones {zone.name or zone.id} and {other.name or other.id} overlap on {layer}; "
                "the fill is conservative"
            )
            obstacles.append(other.outline.buffer(
                _clearance(resolver, zone, other.net, layer, unsupported, "zone") + GUARD
            ))
    return obstacles


def fill(board: pcb_model.Board, resolver: constraints.ConstraintResolver, *,
         remove_islands: bool = True) -> FillReport:
    report = FillReport()
    report.notes.append("same-net copper is connected solidly; thermal spokes are not generated")
    if any(zone.min_thickness > 0 for zone in board.zones if not zone.is_keepout):
        report.notes.append("zone minimum thickness is not applied")
    for zone in board.zones:
        if zone.is_keepout:
            continue
        if zone.outline is None:
            report.unsupported.append(f"zone {zone.name or zone.id} has no valid outline")
            continue
        if zone.connect_pads.lower().startswith("no"):
            report.unsupported.append(
                f"zone {zone.name or zone.id} uses connect_pads {zone.connect_pads!r}; "
                "only connected fills are supported"
            )
            continue
        layers = zone.layers or board.copper_layers
        for layer in layers:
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
            obstacles = _union(_zone_obstacles(board, zone, layer, resolver, report.unsupported))
            filled = region.difference(obstacles) if obstacles is not None else region
            if remove_islands:
                same_net = _union(_same_net_copper(board, zone, layer))
                if same_net is not None:
                    islands = [part for part in _polygons(filled)
                               if part.buffer(TOL).intersects(same_net)]
                    filled = _union(islands)
            report.fills.setdefault(zone.id, {})[layer] = filled
    return report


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
