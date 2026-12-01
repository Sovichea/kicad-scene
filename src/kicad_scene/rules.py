"""Geometry lint rules for schematics, boards and part libraries."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from .geom import Box, Poly, Seg, dist_box_seg, dist_point_poly, dist_point_seg, dist_poly_poly, dist_seg_seg, point_in_poly, segs_intersect
from .scene import Finding, Item, Scene

TEXT_KINDS = (
    "text",
    "field",
    "label",
    "global_label",
    "hierarchical_label",
    "sheetpin",
    "sheetfield",
    "pin_name",
    "pin_number",
)


@dataclass
class Options:
    clearance: float = 0.2
    copper_edge: float = 0.5
    hole_clearance: float = 0.25
    hole_to_hole: float = 0.25
    min_drill: float = 0.3
    min_silk_text: float = 0.8
    min_silk_thickness: float = 0.08
    courtyard_margin: float = 0.0
    text_margin: float = 0.0
    ignore: set[str] = field(default_factory=set)
    ignore_uids: set[str] = field(default_factory=set)
    max_findings: int = 5000


class Grid:
    def __init__(self, items: list[Item], cell: float = 4.0):
        self.cell = cell
        self.bins: dict[tuple[int, int], list[Item]] = defaultdict(list)
        self.items = items
        for item in items:
            for key in self._keys(item.box, 0.0):
                self.bins[key].append(item)

    def _keys(self, box: Box, margin: float):
        x0 = math.floor((box.x0 - margin) / self.cell)
        x1 = math.floor((box.x1 + margin) / self.cell)
        y0 = math.floor((box.y0 - margin) / self.cell)
        y1 = math.floor((box.y1 + margin) / self.cell)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                yield (x, y)

    def query(self, box: Box, margin: float = 0.0) -> list[Item]:
        seen = set()
        out = []
        for key in self._keys(box, margin):
            for item in self.bins.get(key, ()):
                if item.uid in seen:
                    continue
                seen.add(item.uid)
                out.append(item)
        return out


def lint(scene: Scene, options: Options | None = None) -> Scene:
    options = options or Options()
    scene.findings = []
    for doc in scene.docs:
        if doc.kind == "sheet":
            _lint_schematic(scene, doc, options)
        elif doc.kind == "board":
            _lint_board(scene, doc, options)
    scene.findings = _filter(scene.findings, options)
    return scene


def _filter(findings: list[Finding], options: Options) -> list[Finding]:
    out = []
    seen = set()
    for finding in findings:
        if finding.rule in options.ignore:
            continue
        if any(uid in options.ignore_uids for uid in finding.uids):
            continue
        key = (finding.rule, tuple(sorted(finding.uids)))
        if key in seen:
            continue
        seen.add(key)
        out.append(finding)
        if len(out) >= options.max_findings:
            break
    return out


def _add(scene: Scene, rule: str, severity: str, doc: str, message: str, items: list[Item], measured: dict | None = None, hint: str = "", box: Box | None = None) -> None:
    if not items:
        return
    if box is None:
        box = items[0].box
        for item in items[1:]:
            box = box.union(item.box)
    scene.add_finding(
        Finding(
            rule=rule,
            severity=severity,
            doc=doc,
            message=message,
            uids=[item.uid for item in items],
            box=box,
            measured=measured or {},
            hint=hint,
        )
    )


def _texts(doc) -> list[Item]:
    return [item for item in doc.items if item.kind in TEXT_KINDS and not item.hidden and item.text]


def _segments(item: Item) -> list[Seg]:
    return [prim for prim in item.prims if isinstance(prim, Seg)]


def _polys(item: Item) -> list[Poly]:
    return [prim for prim in item.prims if isinstance(prim, Poly)]


def _all_segments(item: Item) -> list[Seg]:
    out: list[Seg] = []
    for prim in item.prims:
        if isinstance(prim, Seg):
            out.append(prim)
        elif isinstance(prim, Poly):
            out.extend(prim.segments())
    return out


# ------------------------------------------------------------------ schematic


def _lint_schematic(scene: Scene, doc, options: Options) -> None:
    items = [item for item in doc.items if item.kind not in ("symbol", "footprint")]
    texts = _texts(doc)
    grid = Grid(items)

    # text against text
    text_grid = Grid(texts)
    for text in texts:
        for other in text_grid.query(text.box, options.text_margin):
            if other.uid <= text.uid:
                continue
            if (
                text.meta.get("pin")
                and other.meta.get("pin")
                and text.parent == other.parent
                and text.meta.get("pin") == other.meta.get("pin")
            ):
                continue
            dx, dy, area = text.box.overlap(other.box)
            if dx > 0.03 and dy > 0.03 and area > 0.04:
                _add(
                    scene,
                    "SCH-TEXT-TEXT",
                    "error" if area > 0.4 else "warn",
                    doc.name,
                    f"text boxes overlap by {dx:.2f} x {dy:.2f} mm",
                    [text, other],
                    {"dx": round(dx, 3), "dy": round(dy, 3), "area": round(area, 3)},
                    "move one field or shorten the text",
                )

    # text against wires, graphics and pins
    wire_segments = [seg for item in doc.items if item.kind in ("wire", "bus") for seg in _segments(item)]
    wire_grid = Grid([item for item in doc.items if item.kind in ("wire", "bus")])
    graphic_items = [item for item in doc.items if item.kind == "graphic"]
    graphic_grid = Grid(graphic_items)
    pin_grid = Grid([item for item in doc.items if item.kind == "pin" and not item.hidden])
    sheet_grid = Grid([item for item in doc.items if item.kind == "sheet"])

    for text in texts:
        if text.kind in ("pin_name", "pin_number"):
            continue
        if text.kind == "sheetpin":
            continue
        for wire in wire_grid.query(text.box.expand(0.05), 0.05):
            inner = text.box.expand(-0.02)
            if inner.width <= 0 or inner.height <= 0:
                continue
            distance = min(dist_box_seg(inner, seg) for seg in _segments(wire))
            if distance <= 0.001:
                _add(
                    scene,
                    "SCH-TEXT-WIRE",
                    "error",
                    doc.name,
                    "text covers a wire",
                    [text, wire],
                    {"distance": 0.0},
                    "move the text clear of the wire",
                )
                break
        for graphic in graphic_grid.query(text.box, 0.02):
            if text.parent and graphic.parent == text.parent:
                continue
            inner = text.box.expand(-0.02)
            if inner.width <= 0 or inner.height <= 0:
                continue
            for segment in _all_segments(graphic):
                if dist_box_seg(inner, segment) <= 0.001:
                    _add(
                        scene,
                        "SCH-TEXT-GRAPHIC",
                        "warn",
                        doc.name,
                        "text crosses a graphic line or block border",
                        [text, graphic],
                        {"distance": 0.0},
                        "move the text inside the block or away from the outline",
                    )
                    break
        for pin in pin_grid.query(text.box, 0.02):
            if text.parent and pin.parent == text.parent:
                continue
            for segment in _segments(pin):
                if dist_box_seg(text.box, segment) <= 0.001:
                    _add(scene, "SCH-TEXT-PIN", "warn", doc.name, "text covers a pin line", [text, pin], {"distance": 0.0}, "move the field clear of the pin")
                    break
        for sheet in sheet_grid.query(text.box, 0.02):
            if text.parent == sheet.uid:
                continue
            for segment in _all_segments(sheet):
                if dist_box_seg(text.box, segment) <= 0.001:
                    _add(scene, "SCH-TEXT-SHEET", "warn", doc.name, "text crosses a hierarchical sheet border", [text, sheet], {"distance": 0.0}, "move the note away from the sheet edge")
                    break

    # symbol against symbol
    symbols = [item for item in doc.items if item.kind == "symbol" and not (item.ref or "").startswith("#")]
    symbol_grid = Grid(symbols)
    for symbol in symbols:
        for other in symbol_grid.query(symbol.box, 0.0):
            if other.uid <= symbol.uid:
                continue
            dx, dy, area = symbol.box.overlap(other.box)
            if dx > 0.2 and dy > 0.2 and area > 0.5:
                _add(
                    scene,
                    "SCH-SYMBOL-SYMBOL",
                    "warn",
                    doc.name,
                    "symbol bodies overlap",
                    [symbol, other],
                    {"dx": round(dx, 3), "dy": round(dy, 3), "area": round(area, 3)},
                    "separate the symbols",
                )

    _wire_rules(scene, doc, options)
    _text_outside(scene, doc, options)


def _wire_rules(scene: Scene, doc, options: Options) -> None:
    wires = [item for item in doc.items if item.kind in ("wire", "bus")]
    if not wires:
        return
    segments = [(item, seg) for item in wires for seg in _segments(item)]
    junction_points = []
    for item in doc.items:
        if item.kind == "junction":
            at = item.meta.get("at", [0, 0])
            junction_points.append((at[0], at[1]))
        elif item.kind in ("wire", "bus"):
            for point in item.meta.get("points", []):
                junction_points.append((point[0], point[1]))
        elif item.kind in ("label", "global_label", "hierarchical_label", "sheetpin", "no_connect"):
            at = item.meta.get("anchor") or item.meta.get("at")
            if at:
                junction_points.append((at[0], at[1]))

    def near_junction(point):
        return any(abs(point[0] - x) < 0.01 and abs(point[1] - y) < 0.01 for x, y in junction_points)

    for index, (item, seg) in enumerate(segments):
        for other_item, other in segments[index + 1 :]:
            if item is other_item:
                continue
            if item.doc != other_item.doc:
                continue
            if seg.length < 0.01 or other.length < 0.01:
                continue
            if _collinear_overlap(seg, other) > 0.02:
                _add(scene, "SCH-WIRE-OVERLAP", "error", doc.name, "wire segments overlap collinearly", [item, other_item], {"overlap": round(_collinear_overlap(seg, other), 3)}, "remove the duplicate segment")
                continue
            intersection = _seg_intersection(seg, other)
            if intersection is None:
                continue
            interior_first = dist_point_seg(intersection, seg) < 0.001 and not _is_endpoint(intersection, seg)
            interior_second = dist_point_seg(intersection, other) < 0.001 and not _is_endpoint(intersection, other)
            if interior_first and interior_second and not near_junction(intersection):
                _add(scene, "SCH-WIRE-CROSS", "warn", doc.name, "wires cross without a junction", [item, other_item], {"at": [round(intersection[0], 3), round(intersection[1], 3)]}, "add a junction if the crossing is intentional")
            elif (interior_first or interior_second) and not near_junction(intersection):
                _add(scene, "SCH-WIRE-T", "warn", doc.name, "wire branch joins without a junction", [item, other_item], {"at": [round(intersection[0], 3), round(intersection[1], 3)]}, "add a junction at the branch")

    # dangling endpoints
    points = []
    for item, seg in segments:
        points.append((item.doc, seg, seg.a, "start"))
        points.append((item.doc, seg, seg.b, "end"))
    for doc_name, seg, point, end in points:
        if _point_connected(point, seg, doc_name, segments, junction_points):
            continue
        _add(
            scene,
            "SCH-WIRE-DANGLING",
            "warn",
            doc.name,
            f"wire {end} is not connected",
            [],
            {"at": [round(point[0], 3), round(point[1], 3)]},
            "extend the wire or add a no-connect",
            box=Box.around(point[0], point[1], 0.4),
        )


def _point_connected(point, own_seg, doc_name, segments, junctions) -> bool:
    if any(abs(point[0] - x) < 0.005 and abs(point[1] - y) < 0.005 for x, y in junctions):
        return True
    for item, seg in segments:
        if item.doc != doc_name:
            continue
        if seg is own_seg:
            continue
        if dist_point_seg(point, seg) < 0.005:
            return True
    return False


def _seg_intersection(first: Seg, second: Seg):
    x1, y1 = first.a
    x2, y2 = first.b
    x3, y3 = second.a
    x4, y4 = second.b
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < 1e-9:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom
    u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / denom
    if -1e-9 <= t <= 1 + 1e-9 and -1e-9 <= u <= 1 + 1e-9:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None


def _is_endpoint(point, seg: Seg) -> bool:
    return math.dist(point, seg.a) < 1e-6 or math.dist(point, seg.b) < 1e-6


def _collinear_overlap(first: Seg, second: Seg) -> float:
    d1 = first.direction()
    d2 = second.direction()
    if abs(d1[0] * d2[1] - d1[1] * d2[0]) > 1e-6:
        return 0.0
    ax, ay = first.a
    dx, dy = d1
    projections = []
    for point in (second.a, second.b):
        projections.append((point[0] - ax) * dx + (point[1] - ay) * dy)
    start = max(0.0, min(projections))
    end = min(first.length, max(projections))
    if end <= start:
        return 0.0
    # reject parallel but offset segments
    px, py = second.a
    offset = abs((px - ax) * dy - (py - ay) * dx)
    if offset > 0.02:
        return 0.0
    return end - start


def _text_outside(scene: Scene, doc, options: Options) -> None:
    if doc.paper[0] <= 0 or doc.paper[1] <= 0:
        return
    paper = Box(0, 0, doc.paper[0], doc.paper[1])
    for text in _texts(doc):
        if text.kind in ("sheetfield", "sheetpin"):
            continue
        if not paper.contains(text.box):
            _add(scene, "SCH-TEXT-OUTSIDE", "info", doc.name, "text extends outside the page", [text], hint="move the text inside the page frame")


# ------------------------------------------------------------------------ board

_COPPER = ("F.Cu", "B.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "F.Cu", "B.Cu")
_SILK_LAYERS = ("F.SilkS", "B.SilkS", "F.Silkscreen", "B.Silkscreen")


def _pad_sides(pad: Item) -> set[str]:
    layers = pad.layer.split(",")
    sides = set()
    if any(layer in ("F.Cu", "*.Cu") or layer.startswith("F.") and layer.endswith(".Cu") for layer in layers):
        sides.add("F")
    if any(layer in ("B.Cu", "*.Cu") or layer.startswith("B.") and layer.endswith(".Cu") for layer in layers):
        sides.add("B")
    if "*.Cu" in layers:
        return {"F", "B"}
    return sides


def _text_side(item: Item) -> str:
    return "F" if item.layer.startswith("F.") else "B" if item.layer.startswith("B.") else ""


def _same_side_pad(item: Item, pad: Item) -> bool:
    side = _text_side(item)
    return side in _pad_sides(pad)


def _lint_board(scene: Scene, doc, options: Options) -> None:
    items = doc.items
    pads = [item for item in items if item.kind == "pad"]
    silk = [item for item in items if item.kind == "silk"]
    courtyard = [item for item in items if item.kind == "courtyard"]
    texts = [item for item in items if item.kind == "text" and not item.hidden and item.layer in _SILK_LAYERS and item.text]
    tracks = [item for item in items if item.kind == "track"]
    vias = [item for item in items if item.kind == "via"]
    edges = [item for item in items if item.kind == "edge"]
    footprints = [item for item in items if item.kind == "footprint"]

    pad_grid = Grid(pads)
    silk_grid = Grid(silk)
    text_grid = Grid(texts)
    courtyard_grid = Grid(courtyard)
    track_grid = Grid(tracks)
    via_grid = Grid(vias)

    # silk text
    for text in texts:
        for other in text_grid.query(text.box, 0.05):
            if other.uid <= text.uid or other.layer != text.layer:
                continue
            dx, dy, area = text.box.overlap(other.box)
            if dx > 0.03 and dy > 0.03 and area > 0.04:
                _add(scene, "PCB-TEXT-TEXT", "error" if area > 0.3 else "warn", doc.name, "silkscreen text overlaps", [text, other], {"dx": round(dx, 3), "dy": round(dy, 3), "area": round(area, 3)}, "move or hide one of the labels")
        for pad in pad_grid.query(text.box, 0.05):
            if not _same_side_pad(text, pad):
                continue
            distance = _distance_box_item(text.box, pad)
            if distance <= 0.0:
                _add(scene, "PCB-TEXT-PAD", "warn", doc.name, "silkscreen text covers a pad", [text, pad], {"distance": round(distance, 3)}, "move the reference or hide it")
        for line in silk_grid.query(text.box, 0.05):
            if line.uid == text.parent or line.parent == text.parent:
                continue
            if line.layer != text.layer:
                continue
            if _distance_box_item(text.box, line) <= 0.0:
                _add(scene, "PCB-TEXT-SILK", "warn", doc.name, "silkscreen text crosses silkscreen artwork", [text, line], hint="move the text clear of the outline")
        if text.size < options.min_silk_text - 1e-6:
            _add(scene, "PCB-TEXT-SIZE", "info", doc.name, f"reference text is {text.size:.2f} mm high", [text], {"size": round(text.size, 3)}, f"project minimum is {options.min_silk_text:.2f} mm")

    # silk against pads and the edge
    for line in silk:
        for pad in pad_grid.query(line.box, 0.05):
            if _text_side(line) not in _pad_sides(pad):
                continue
            distance = _distance_item_item(line, pad)
            if distance <= 0.0:
                _add(scene, "PCB-SILK-PAD", "warn", doc.name, "silkscreen crosses a pad opening", [line, pad], {"distance": round(distance, 3)}, "trim the silk outline")
        for edge in edges:
            if _distance_item_item(line, edge) <= 0.001:
                _add(scene, "PCB-SILK-EDGE", "warn", doc.name, "silkscreen is clipped by the board edge", [line, edge], hint="clip the silk to the board edge")

    # courtyard
    for item in courtyard:
        for other in courtyard_grid.query(item.box, 0.01):
            if other.uid <= item.uid or other.parent == item.parent or _text_side(other) != _text_side(item):
                continue
            if item.box.overlap(other.box)[2] <= 0.005:
                continue
            distance = _distance_item_item(item, other)
            if distance < 0.005:
                _add(scene, "PCB-COURTYARD-OVERLAP", "warn", doc.name, "courtyards overlap", [item, other], {"distance": round(distance, 3)}, "move one footprint or trim the courtyard")

    # pads
    for pad in pads:
        if pad.meta.get("type") == "np_thru_hole" or not pad.net:
            continue
        sides = _pad_sides(pad)
        for other in pad_grid.query(pad.box, options.clearance):
            if other.uid <= pad.uid:
                continue
            if other.meta.get("type") == "np_thru_hole" or not other.net:
                continue
            if not (sides & _pad_sides(other)):
                continue
            if pad.net == other.net:
                continue
            distance = _distance_item_item(pad, other)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-PAD-PAD", "error", doc.name, f"pad clearance {distance:.2f} mm is below {options.clearance:.2f} mm", [pad, other], {"clearance": round(distance, 3), "required": options.clearance}, "move the pads or reduce their size")

    # drilled holes
    holes = [pad for pad in pads if pad.meta.get("drill", 0) > 0]
    for hole in holes:
        drill = hole.meta["drill"]
        if drill < options.min_drill - 1e-6:
            _add(scene, "PCB-DRILL-RANGE", "error", doc.name, f"drill {drill:.2f} mm is below the {options.min_drill:.2f} mm minimum", [hole], {"drill": round(drill, 3)}, "increase the drill or waive the rule")
    for index, hole in enumerate(holes):
        for other in holes[index + 1 :]:
            center_a = hole.meta.get("center", [0, 0])
            center_b = other.meta.get("center", [0, 0])
            spacing = math.dist(center_a, center_b) - hole.meta["drill"] / 2 - other.meta["drill"] / 2
            if spacing < options.hole_to_hole - 0.001:
                _add(scene, "PCB-HOLE-HOLE", "error", doc.name, f"hole spacing {spacing:.2f} mm is below {options.hole_to_hole:.2f} mm", [hole, other], {"clearance": round(spacing, 3)}, "move the holes apart")
    for hole in holes:
        center = hole.meta.get("center", [0, 0])
        radius = hole.meta["drill"] / 2
        for pad in pad_grid.query(Box.around(center[0], center[1], radius + options.hole_clearance + 1.0)):
            if pad.uid == hole.uid:
                continue
            if pad.meta.get("type") == "np_thru_hole" or not pad.net:
                continue
            if hole.net and pad.net and hole.net == pad.net:
                continue
            polys = _polys(pad)
            if not polys:
                continue
            if any(point_in_poly(center, poly.points) for poly in polys):
                continue
            metal = min(_distance_point_poly(center, poly) for poly in polys)
            gap = metal - radius
            if gap < options.hole_clearance - 0.001:
                _add(scene, "PCB-HOLE-CLEARANCE", "error", doc.name, f"hole to copper {gap:.2f} mm is below {options.hole_clearance:.2f} mm", [hole, pad], {"clearance": round(gap, 3)}, "move the hole or the pad")

    # tracks and vias
    for track in tracks:
        for pad in pad_grid.query(track.box, options.clearance + 0.5):
            if not (set(track.layer.split(",")) & set(pad.layer.split(","))):
                continue
            if track.net and pad.net and track.net == pad.net:
                continue
            distance = _distance_item_item(track, pad)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-TRACK-PAD", "error", doc.name, f"track to pad clearance {distance:.2f} mm", [track, pad], {"clearance": round(distance, 3)}, "reduce the clearance requirement or move the track")
        for other in track_grid.query(track.box, options.clearance):
            if other.uid <= track.uid or other.layer != track.layer:
                continue
            if track.net and other.net and track.net == other.net:
                continue
            distance = _distance_item_item(track, other)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-TRACK-TRACK", "error", doc.name, f"track clearance {distance:.2f} mm", [track, other], {"clearance": round(distance, 3)}, "move one track")
        for via in via_grid.query(track.box, options.clearance):
            if track.net and via.net and track.net == via.net:
                continue
            distance = _distance_item_item(track, via)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-TRACK-VIA", "error", doc.name, f"track to via clearance {distance:.2f} mm", [track, via], {"clearance": round(distance, 3)}, "move the via")

    # copper to board edge
    if edges:
        for item in pads + tracks:
            distance = min(_distance_item_item(item, edge) for edge in edges)
            if distance < options.copper_edge - 0.001:
                _add(scene, "PCB-COPPER-EDGE", "error", doc.name, f"copper is {distance:.2f} mm from the board edge", [item], {"clearance": round(distance, 3), "required": options.copper_edge}, "move the copper inward")

    # footprint outside outline
    for footprint in footprints:
        if edges and _outside_outline(footprint.box, doc):
            _add(scene, "PCB-FOOTPRINT-OUTSIDE", "info", doc.name, "footprint extends past the board outline", [footprint], hint="confirm the overhang is intended")

    # keepouts
    for zone in [item for item in items if item.kind == "keepout"]:
        for item in pads + tracks + vias:
            if zone.layer and item.layer and not (set(zone.layer.split(",")) & set(item.layer.split(","))):
                continue
            if _distance_item_item(zone, item) <= 0.0:
                _add(scene, "PCB-KEEPOUT", "error", doc.name, "copper enters a keepout area", [zone, item], hint="move the copper outside the keepout")

    # duplicate designators
    seen = {}
    for footprint in footprints:
        if not footprint.ref:
            continue
        if footprint.ref in seen:
            _add(scene, "PCB-DUPLICATE-REF", "error", doc.name, f"duplicate reference {footprint.ref}", [seen[footprint.ref], footprint], hint="renumber one footprint")
        else:
            seen[footprint.ref] = footprint


def _distance_point_poly(point: tuple[float, float], poly: Poly) -> float:
    return dist_point_poly(point, poly)


def _distance_box_item(box: Box, item: Item) -> float:
    best = float("inf")
    for prim in item.prims:
        if isinstance(prim, Seg):
            best = min(best, dist_box_seg(box, prim))
        elif isinstance(prim, Poly):
            for segment in prim.segments():
                best = min(best, dist_box_seg(box, segment))
    if best == float("inf"):
        return 0.0 if box.intersects(item.box) else float("inf")
    return best


def _distance_item_item(first: Item, second: Item) -> float:
    if not first.box.intersects(second.box):
        # quick rejection still needs a real distance for clearance reports
        pass
    best = float("inf")
    for a in first.prims:
        for b in second.prims:
            if isinstance(a, Seg) and isinstance(b, Seg):
                best = min(best, dist_seg_seg(a, b))
            elif isinstance(a, Poly) and isinstance(b, Poly):
                best = min(best, dist_poly_poly(a, b))
            elif isinstance(a, Seg) and isinstance(b, Poly):
                best = min(best, min(dist_seg_seg(a, edge) for edge in b.segments()))
            elif isinstance(a, Poly) and isinstance(b, Seg):
                best = min(best, min(dist_seg_seg(edge, b) for edge in a.segments()))
    if best == float("inf"):
        return 0.0 if first.box.intersects(second.box) else float("inf")
    return best


def _distance_to_outline(item: Item, doc) -> float:
    outline = doc.meta.get("outline")
    if not outline:
        return float("inf")
    edge_box = Box(*outline)
    if not item.box.intersects(edge_box):
        return min(abs(item.box.x0 - edge_box.x0), abs(item.box.x1 - edge_box.x1), abs(item.box.y0 - edge_box.y0), abs(item.box.y1 - edge_box.y1))
    return min(abs(item.box.x0 - edge_box.x0), abs(item.box.x1 - edge_box.x1), abs(item.box.y0 - edge_box.y0), abs(item.box.y1 - edge_box.y1))


def _outside_outline(box: Box, doc) -> bool:
    outline = doc.meta.get("outline")
    if not outline:
        return False
    edge = Box(*outline)
    tolerance = 0.05
    return box.x0 < edge.x0 - tolerance or box.y0 < edge.y0 - tolerance or box.x1 > edge.x1 + tolerance or box.y1 > edge.y1 + tolerance
