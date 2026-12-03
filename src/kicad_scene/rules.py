"""Geometry lint rules for schematics, boards and part libraries."""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

from . import pagelayout
from .geom import Box, Poly, Seg, box_gap, dist_box_seg, dist_point_poly, dist_point_seg, dist_poly_poly, dist_seg_seg, point_in_poly, segs_intersect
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
    min_silk_text: float = 0.0
    min_silk_thickness: float = 0.08
    courtyard_margin: float = 0.0
    text_margin: float = 0.0
    ignore: set[str] = field(default_factory=set)
    ignore_uids: set[str] = field(default_factory=set)
    max_findings: int = 5000
    sources: dict[str, str] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    unsupported: list[str] = field(default_factory=list)

    def describe(self) -> dict:
        keys = (
            "clearance",
            "copper_edge",
            "hole_clearance",
            "hole_to_hole",
            "min_drill",
            "min_silk_text",
            "min_silk_thickness",
        )
        return {
            "values": {key: getattr(self, key) for key in keys},
            "sources": {key: self.sources.get(key, "default") for key in keys},
            "warnings": list(self.warnings),
            "unsupported": list(self.unsupported),
        }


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
        key = finding.id
        if key in seen:
            continue
        seen.add(key)
        out.append(finding)
        if len(out) >= options.max_findings:
            break
    return out


def _add(scene: Scene, rule: str, severity: str, doc: str, message: str, items: list[Item], measured: dict | None = None, hint: str = "", box: Box | None = None, variant: str = "") -> None:
    if not items and box is None:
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
            variant=variant,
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

    _page_rules(scene, doc)
    _wire_rules(scene, doc, options)
    _text_outside(scene, doc, options)


def _page_rules(scene: Scene, doc) -> None:
    layout = pagelayout.layout_for_doc(doc)
    if not layout:
        return
    content = Box(*layout["content"])
    title = Box(*layout["title_block"]) if layout.get("title_block") else None
    for item in doc.items:
        if item.hidden or item.kind in ("symbol", "footprint"):
            continue
        box = item.box
        overflow = (
            max(0.0, content.x0 - box.x0),
            max(0.0, content.y0 - box.y0),
            max(0.0, box.x1 - content.x1),
            max(0.0, box.y1 - content.y1),
        )
        if max(overflow) > 0.01:
            _add(
                scene,
                "SCH-PAGE-FRAME",
                "error",
                doc.name,
                "item crosses the drawing frame",
                [item],
                {"overflow": [round(value, 3) for value in overflow]},
                "move the item inside the 12 mm page frame",
            )
        if title is not None:
            dx, dy, area = box.overlap(title)
            if dx > 0.01 and dy > 0.01 and area > 0.01:
                _add(
                    scene,
                    "SCH-PAGE-TITLE",
                    "error",
                    doc.name,
                    "item overlaps the title block",
                    [item],
                    {"dx": round(dx, 3), "dy": round(dy, 3), "area": round(area, 3)},
                    "move the item clear of the title block",
                )


def _wire_rules(scene: Scene, doc, options: Options) -> None:
    from .geom import SegmentIndex

    wires = [item for item in doc.items if item.kind in ("wire", "bus")]
    if not wires:
        return
    entries = [(item, seg) for item in wires for seg in _segments(item)]
    index = SegmentIndex(entries, cell=2.0)
    compared = set()
    for item, seg in entries:
        if seg.length < 0.01:
            continue
        for other_item, other in index.query(seg.box, 0.02):
            if other_item is item or other.length < 0.01:
                continue
            key = (id(seg), id(other)) if id(seg) < id(other) else (id(other), id(seg))
            if key in compared:
                continue
            compared.add(key)
            overlap = _collinear_overlap(seg, other)
            if overlap > 0.02:
                _add(scene, "SCH-WIRE-OVERLAP", "error", doc.name, "wire segments overlap collinearly", [item, other_item], {"overlap": round(overlap, 3)}, "remove the duplicate segment")
                continue
            intersection = _seg_intersection(seg, other)
            if intersection is None:
                continue
            interior_first = not _is_endpoint(intersection, seg)
            interior_second = not _is_endpoint(intersection, other)
            if interior_first and interior_second:
                _add(scene, "SCH-WIRE-CROSS", "warn", doc.name, "wires cross without a junction", [item, other_item], {"at": [round(intersection[0], 3), round(intersection[1], 3)]}, "add a junction if the crossing is intentional")

    anchors = set()
    for item in doc.items:
        if item.kind in ("junction", "no_connect", "label", "global_label", "hierarchical_label", "sheetpin"):
            at = item.meta.get("anchor") or item.meta.get("at")
            if at:
                anchors.add((round(at[0] * 100), round(at[1] * 100)))
        elif item.kind == "pin" and (not item.hidden or str(item.meta.get("type", "")).startswith("power_")):
            at = item.meta.get("endpoint")
            if at:
                anchors.add((round(at[0] * 100), round(at[1] * 100)))
    endpoint_counts = {}
    for item, seg in entries:
        for point in (seg.a, seg.b):
            key = (round(point[0] * 100), round(point[1] * 100))
            endpoint_counts[key] = endpoint_counts.get(key, 0) + 1
    for item, seg in entries:
        for point, end in ((seg.a, "start"), (seg.b, "end")):
            key = (round(point[0] * 100), round(point[1] * 100))
            if key in anchors or endpoint_counts.get(key, 0) > 1:
                continue
            if any(other is not seg and dist_point_seg(point, other) < 0.005 for _, other in index.query_point(point, 0.02)):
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
            if not _convex_overlap(_text_poly(text), _text_poly(other)):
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
            if line.uid == text.parent or (line.parent is not None and line.parent == text.parent):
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
            distance = _distance_item_item(line, pad, 0.0)
            if distance <= 0.0:
                _add(scene, "PCB-SILK-PAD", "warn", doc.name, "silkscreen crosses a pad opening", [line, pad], {"distance": round(distance, 3)}, "trim the silk outline")
        for edge in edges:
            if _distance_item_item(line, edge, 0.001) <= 0.001:
                _add(scene, "PCB-SILK-EDGE", "warn", doc.name, "silkscreen is clipped by the board edge", [line, edge], hint="clip the silk to the board edge")

    # courtyard
    for item in courtyard:
        for other in courtyard_grid.query(item.box, 0.01):
            if other.uid <= item.uid or (other.parent is not None and other.parent == item.parent) or _text_side(other) != _text_side(item):
                continue
            if item.box.overlap(other.box)[2] <= 0.005:
                continue
            distance = _distance_item_item(item, other, 0.005)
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
            distance = _distance_item_item(pad, other, options.clearance)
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
            metal = min(dist_point_poly(center, poly) for poly in polys)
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
            distance = _distance_item_item(track, pad, options.clearance)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-TRACK-PAD", "error", doc.name, f"track to pad clearance {distance:.2f} mm", [track, pad], {"clearance": round(distance, 3)}, "reduce the clearance requirement or move the track")
        for other in track_grid.query(track.box, options.clearance):
            if other.uid <= track.uid or other.layer != track.layer:
                continue
            if track.net and other.net and track.net == other.net:
                continue
            distance = _distance_item_item(track, other, options.clearance)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-TRACK-TRACK", "error", doc.name, f"track clearance {distance:.2f} mm", [track, other], {"clearance": round(distance, 3)}, "move one track")
        for via in via_grid.query(track.box, options.clearance):
            if track.net and via.net and track.net == via.net:
                continue
            if not _via_reaches_layer(via, track.layer):
                continue
            distance = _distance_item_item(track, via, options.clearance)
            if distance < options.clearance - 0.001:
                _add(scene, "PCB-TRACK-VIA", "error", doc.name, f"track to via clearance {distance:.2f} mm", [track, via], {"clearance": round(distance, 3)}, "move the via")

    # copper to board edge
    if edges:
        for item in pads + tracks:
            outside = _item_outside_outline(item, doc)
            if outside:
                distance = 0.0
            else:
                distance = min(_distance_item_item(item, edge, options.copper_edge) for edge in edges)
                if item.kind == "track":
                    distance = max(0.0, distance - item.meta.get("width", 0.0) / 2)
            if outside or distance < options.copper_edge - 0.001:
                _add(scene, "PCB-COPPER-EDGE", "error", doc.name, f"copper is {distance:.2f} mm from the board edge", [item], {"clearance": round(distance, 3), "required": options.copper_edge}, "move the copper inward")

    # footprint outside outline: use physical copper/courtyard, not field text
    for footprint in footprints:
        children = [
            item
            for item in items
            if item.parent == footprint.uid and item.kind in ("pad", "courtyard")
        ]
        if edges and _item_outside_outline(footprint, doc, children):
            _add(scene, "PCB-FOOTPRINT-OUTSIDE", "info", doc.name, "footprint extends past the board outline", [footprint], hint="confirm the overhang is intended")

    # keepouts
    for zone in [item for item in items if item.kind == "keepout"]:
        polys = _polys(zone)
        restrictions = zone.meta.get("keepout", {})
        for item in pads + tracks + vias:
            kind = "pads" if item.kind == "pad" else "tracks" if item.kind == "track" else "vias"
            if restrictions.get(kind) != "not_allowed":
                continue
            if not _layers_overlap(zone.layer, item.layer):
                continue
            if any(_item_intersects_poly(item, poly) for poly in polys):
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


def _effective_pad_size(pad: Item) -> tuple[float, float]:
    width, height = pad.meta.get("size", [0.0, 0.0])
    angle = pad.meta.get("angle", 0.0) % 360.0
    if round(angle / 90.0) % 2 == 1:
        width, height = height, width
    return width, height


def _pad_inner(pad: Item):
    shape = pad.meta.get("shape", "")
    if shape not in ("rect", "roundrect", "oval", "circle"):
        return None
    angle = pad.meta.get("angle", 0.0) % 90.0
    if angle > 1e-6:
        return None
    width, height = _effective_pad_size(pad)
    radius = pad.meta.get("radius", 0.0)
    return (pad.meta["center"][0], pad.meta["center"][1], max(0.0, width / 2 - radius), max(0.0, height / 2 - radius), radius)


def _pad_pad_distance(first: Item, second: Item) -> float | None:
    a = _pad_inner(first)
    b = _pad_inner(second)
    if a is None or b is None:
        return None
    dx = max(0.0, abs(a[0] - b[0]) - a[2] - b[2])
    dy = max(0.0, abs(a[1] - b[1]) - a[3] - b[3])
    if dx == 0.0 and dy == 0.0:
        return 0.0
    return max(0.0, math.hypot(dx, dy) - a[4] - b[4])


def _point_pad_distance(point: tuple[float, float], pad: Item) -> float | None:
    inner = _pad_inner(pad)
    if inner is None:
        return None
    dx = max(0.0, abs(point[0] - inner[0]) - inner[2])
    dy = max(0.0, abs(point[1] - inner[1]) - inner[3])
    return max(0.0, math.hypot(dx, dy) - inner[4])


def _seg_pad_distance(seg: Seg, pad: Item) -> float | None:
    inner = _pad_inner(pad)
    if inner is None:
        return None
    cx, cy, hw, hh, radius = inner
    x0, x1 = cx - hw, cx + hw
    y0, y1 = cy - hh, cy + hh
    if (x0 <= seg.a[0] <= x1 and y0 <= seg.a[1] <= y1) or (x0 <= seg.b[0] <= x1 and y0 <= seg.b[1] <= y1):
        return 0.0
    if hw <= 0 and hh <= 0:
        gap = dist_point_seg((cx, cy), seg)
    elif hw <= 0:
        gap = min(dist_seg_seg(seg, Seg((cx, y0), (cx, y1))), _dist_point_box(seg.a, x0, y0, x1, y1), _dist_point_box(seg.b, x0, y0, x1, y1))
    elif hh <= 0:
        gap = min(dist_seg_seg(seg, Seg((x0, cy), (x1, cy))), _dist_point_box(seg.a, x0, y0, x1, y1), _dist_point_box(seg.b, x0, y0, x1, y1))
    else:
        edges = (
            Seg((x0, y0), (x1, y0)),
            Seg((x1, y0), (x1, y1)),
            Seg((x1, y1), (x0, y1)),
            Seg((x0, y1), (x0, y0)),
        )
        gap = min(dist_seg_seg(seg, edge) for edge in edges)
    return max(0.0, gap - radius)


def _dist_point_box(point: tuple[float, float], x0: float, y0: float, x1: float, y1: float) -> float:
    dx = max(x0 - point[0], 0.0, point[0] - x1)
    dy = max(y0 - point[1], 0.0, point[1] - y1)
    return math.hypot(dx, dy)


def _distance_item_item(first: Item, second: Item, limit: float = math.inf) -> float:
    gap = box_gap(first.box, second.box)
    if gap > limit:
        return gap
    if first.kind == "pad" and second.kind == "pad":
        fast = _pad_pad_distance(first, second)
        if fast is not None:
            return fast
    if first.kind == "pad" and second.kind == "track":
        values = [_seg_pad_distance(seg, first) for seg in _segments(second)]
        if all(value is not None for value in values):
            return max(0.0, min(values) - second.meta.get("width", 0.0) / 2)
    if second.kind == "pad" and first.kind == "track":
        values = [_seg_pad_distance(seg, second) for seg in _segments(first)]
        if all(value is not None for value in values):
            return max(0.0, min(values) - first.meta.get("width", 0.0) / 2)
    if first.kind == "track" and second.kind == "track":
        best = min((dist_seg_seg(a, b) for a in _segments(first) for b in _segments(second)), default=float("inf"))
        if best != float("inf"):
            return max(0.0, best - first.meta.get("width", 0.0) / 2 - second.meta.get("width", 0.0) / 2)
    if second.kind == "pad" and first.kind == "via":
        fast = _point_pad_distance(first.meta.get("at", (0, 0)), second)
        if fast is not None:
            return max(0.0, fast - first.meta.get("size", 0.0) / 2)
    if first.kind == "pad" and second.kind == "via":
        fast = _point_pad_distance(second.meta.get("at", (0, 0)), first)
        if fast is not None:
            return max(0.0, fast - second.meta.get("size", 0.0) / 2)
    if first.kind == "track" and second.kind == "via":
        values = [
            max(0.0, dist_point_seg(second.meta.get("at", (0, 0)), seg) - second.meta.get("size", 0.0) / 2 - first.meta.get("width", 0.0) / 2)
            for seg in _segments(first)
        ]
        return min(values) if values else float("inf")
    if second.kind == "track" and first.kind == "via":
        values = [
            max(0.0, dist_point_seg(first.meta.get("at", (0, 0)), seg) - first.meta.get("size", 0.0) / 2 - second.meta.get("width", 0.0) / 2)
            for seg in _segments(second)
        ]
        return min(values) if values else float("inf")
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
            if best == 0.0:
                return 0.0
    if best == float("inf"):
        return 0.0 if first.box.intersects(second.box) else box_gap(first.box, second.box)
    return best


def _layer_parts(layer: str) -> set[str]:
    return {part.strip() for part in (layer or "").split(",") if part.strip()}


def _layers_overlap(first: str, second: str) -> bool:
    left = _layer_parts(first)
    right = _layer_parts(second)
    if not left or not right:
        return False
    if "*" in left or "*.Cu" in left or "*" in right or "*.Cu" in right:
        return True
    return bool(left & right)


def _via_reaches_layer(via: Item, layer: str) -> bool:
    layers = set(via.meta.get("layers", [])) or _layer_parts(via.layer)
    if "*" in layers or "*.Cu" in layers:
        return True
    if {"F.Cu", "B.Cu"} <= layers:
        return True
    return layer in layers


def _item_shapes(item: Item) -> list[Seg | Poly]:
    if item.prims:
        return list(item.prims)
    corners = item.meta.get("corners")
    if corners and len(corners) >= 3:
        return [Poly(tuple(tuple(point) for point in corners), closed=True)]
    return [Poly(tuple(item.box.corners()), closed=True)]


def _text_poly(item: Item) -> Poly:
    corners = item.meta.get("corners")
    if corners and len(corners) >= 3:
        return Poly(tuple(tuple(point) for point in corners), closed=True)
    return Poly(tuple(item.box.corners()), closed=True)


def _convex_overlap(first: Poly, second: Poly) -> bool:
    """Separating-axis test for the convex text quads."""
    for points in (first.points, second.points):
        for index, point in enumerate(points):
            nxt = points[(index + 1) % len(points)]
            axis = (nxt[1] - point[1], point[0] - nxt[0])
            left = [axis[0] * x + axis[1] * y for x, y in first.points]
            right = [axis[0] * x + axis[1] * y for x, y in second.points]
            if max(left) < min(right) - 1e-6 or max(right) < min(left) - 1e-6:
                return False
    return True


def _seg_crosses_poly(seg: Seg, poly: Poly) -> bool:
    if point_in_poly(seg.a, poly.points) or point_in_poly(seg.b, poly.points):
        return True
    return any(segs_intersect(seg, edge) for edge in poly.segments())


def _item_intersects_poly(item: Item, poly: Poly) -> bool:
    for shape in _item_shapes(item):
        if isinstance(shape, Seg):
            if _seg_crosses_poly(shape, poly):
                return True
        else:
            if any(point_in_poly(point, poly.points) for point in shape.points):
                return True
            if any(segs_intersect(edge, other) for edge in shape.segments() for other in poly.segments()):
                return True
            if any(point_in_poly(point, shape.points) for point in poly.points):
                return True
    return False


def _outline_polys(doc) -> tuple[list[Poly], list[Poly], bool]:
    loops = doc.meta.get("outline_loops")
    if loops:
        outers = [Poly(tuple(tuple(point) for point in entry["points"]), closed=True) for entry in loops if entry.get("role") == "outer"]
        holes = [Poly(tuple(tuple(point) for point in entry["points"]), closed=True) for entry in loops if entry.get("role") == "hole"]
        if outers:
            return outers, holes, bool(doc.meta.get("outline_closed", True))
    outline = doc.meta.get("outline")
    if not outline:
        return [], [], False
    return [Poly(tuple(Box(*outline).corners()), closed=True)], [], False


def _point_on_board(point: tuple[float, float], outers: list[Poly], holes: list[Poly]) -> bool:
    if not any(point_in_poly(point, outer.points) for outer in outers):
        return False
    return not any(point_in_poly(point, hole.points) for hole in holes)


def _item_outside_outline(item: Item, doc, extra: list[Item] | None = None) -> bool:
    outers, holes, exact = _outline_polys(doc)
    if not outers:
        return False
    if not exact:
        outline = doc.meta.get("outline")
        if not outline:
            return False
        edge = Box(*outline)
        tolerance = 0.05
        if item.box.x0 < edge.x0 - tolerance or item.box.y0 < edge.y0 - tolerance:
            return True
        if item.box.x1 > edge.x1 + tolerance or item.box.y1 > edge.y1 + tolerance:
            return True
    shapes: list[Seg | Poly] = []
    for entry in [item, *(extra or [])]:
        shapes.extend(_item_shapes(entry))
    for shape in shapes:
        if isinstance(shape, Seg):
            if not _point_on_board(shape.a, outers, holes) or not _point_on_board(shape.b, outers, holes):
                return True
            midpoint = ((shape.a[0] + shape.b[0]) / 2, (shape.a[1] + shape.b[1]) / 2)
            if not _point_on_board(midpoint, outers, holes):
                return True
            if any(segs_intersect(shape, edge) for boundary in outers + holes for edge in boundary.segments()):
                return True
        else:
            if any(not _point_on_board(point, outers, holes) for point in shape.points):
                return True
            if any(segs_intersect(edge, boundary) for edge in shape.segments() for poly in outers + holes for boundary in poly.segments()):
                return True
            if not _point_on_board(shape.box.center, outers, holes):
                return True
    return False


def _distance_to_outline(item: Item, doc) -> float:
    outline = doc.meta.get("outline")
    if not outline:
        return float("inf")
    edge_box = Box(*outline)
    return min(
        abs(item.box.x0 - edge_box.x0),
        abs(item.box.x1 - edge_box.x1),
        abs(item.box.y0 - edge_box.y0),
        abs(item.box.y1 - edge_box.y1),
    )


def _outside_outline(item: Item, doc) -> bool:
    return _item_outside_outline(item, doc)


def distance_item_item(first: Item, second: Item, limit: float = math.inf) -> float:
    """Public shape-aware edge distance used by spatial queries."""
    return _distance_item_item(first, second, limit)


def outline_polys(doc) -> tuple[list[Poly], list[Poly], bool]:
    return _outline_polys(doc)


def point_on_board(point, outers: list[Poly], holes: list[Poly]) -> bool:
    return _point_on_board(point, outers, holes)


def item_outside_outline(item: Item, doc, extra: list[Item] | None = None) -> bool:
    return _item_outside_outline(item, doc, extra)
