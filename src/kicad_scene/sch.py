"""Schematic hierarchy to scene items.

Symbols are transformed with KiCad's screen-space convention: library
coordinates are y-up, the sheet is y-down, and a placed symbol applies an
rotation followed by the native mirror in screen space.
"""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

from . import pagelayout, sexpr
from .font import SCHEMATIC_BOLD_THICKNESS, SCHEMATIC_THICKNESS, layout_text, metrics
from .geom import Box, Poly, Seg, circle_poly, rotate
from .connectivity import symbol_point
from .scene import Document, Item, Scene

PAPER = {
    "A5": (210.0, 148.0),
    "A4": (297.0, 210.0),
    "A3": (420.0, 297.0),
    "A2": (594.0, 420.0),
    "A1": (841.0, 594.0),
    "A0": (1189.0, 841.0),
    "A": (279.4, 215.9),
    "B": (431.8, 279.4),
    "C": (558.8, 431.8),
    "D": (863.6, 558.8),
    "E": (1117.6, 863.6),
    "USLetter": (279.4, 215.9),
    "USLegal": (355.6, 215.9),
    "USLedger": (431.8, 279.4),
}

_LABEL_OFFSET_RATIO = 0.15
_PIN_UNIT = re.compile(r"_(\d+)_(\d+)$")


def paper_size(node: list) -> tuple[float, float]:
    entry = sexpr.child(node, "paper")
    if not entry or len(entry) < 2:
        return (0.0, 0.0)
    name = entry[1]
    portrait = len(entry) > 2 and entry[2] == "portrait"
    if name == "User":
        width = float(sexpr.value(node, "width", 0.0))
        height = float(sexpr.value(node, "height", 0.0))
        return (width, height)
    width, height = PAPER.get(name, (0.0, 0.0))
    if portrait:
        return (height, width)
    return (width, height)


def _effects(node: list | None) -> dict:
    if node is None:
        return {"size": 1.27, "horizontal": "center", "vertical": "center", "bold": False, "italic": False, "hidden": False}
    font = sexpr.child(node, "font")
    size = 1.27
    bold = False
    italic = False
    if font is not None:
        values = sexpr.floats(font, "size")
        if values:
            size = values[0]
        bold = sexpr.flag(font, "bold")
        italic = sexpr.flag(font, "italic")
    horizontal, vertical = sexpr.justify(node)
    return {
        "size": size,
        "horizontal": horizontal,
        "vertical": vertical,
        "bold": bold,
        "italic": italic,
        "hidden": sexpr.flag(node, "hide"),
    }


def _text_item(
    doc: str,
    kind: str,
    uid: str,
    text: str,
    at: tuple[float, float, float],
    effects: dict,
    layer: str = "schematic",
    hidden: bool = False,
    mode: str = "property",
    axis_offset: float = 0.0,
    parent: str | None = None,
    meta: dict | None = None,
) -> Item:
    x, y, angle = at
    horizontal = effects["horizontal"]
    vertical = effects["vertical"]
    normalized = angle % 360.0
    if normalized == 180.0:
        normalized = 0.0
        if kind not in ("label", "global_label", "hierarchical_label", "sheetpin"):
            horizontal, vertical = _swap_justify(horizontal, vertical)
    thickness = 0.254 if effects["bold"] else 0.1524
    layout = layout_text(
        text,
        (0.0, 0.0),
        effects["size"],
        angle=0.0,
        horizontal=horizontal,
        vertical=vertical,
        thickness=thickness,
        bold=effects["bold"],
        italic=effects["italic"],
    )
    baseline = _baseline_for(mode, effects["size"], thickness, vertical)
    dy = 0.0 if baseline is None else baseline - layout.baseline_offset
    shift_x = axis_offset * (1.0 if horizontal == "left" else -1.0 if horizontal == "right" else 0.0) * effects["size"]
    if normalized:
        corners = tuple(
            (
                x + rotate((px + shift_x, py + dy), normalized)[0],
                y + rotate((px + shift_x, py + dy), normalized)[1],
            )
            for px, py in layout.corners
        )
    else:
        corners = tuple((x + px + shift_x, y + py + dy) for px, py in layout.corners)
    box = Box.from_points(corners)
    return Item(
        uid=uid,
        kind=kind,
        doc=doc,
        layer=layer,
        box=box,
        text=text,
        size=effects["size"],
        angle=normalized,
        parent=parent,
        hidden=hidden or effects["hidden"],
        meta={
            "corners": corners,
            "anchor": [x, y],
            "hjust": horizontal,
            "vjust": vertical,
            "bold": effects["bold"],
            "italic": effects["italic"],
            **(meta or {}),
        },
    )


def _effective_angle(angle: float, symbol_angle: float) -> tuple[float, str | None]:
    """Field angles are stored relative to the symbol; normalise to upright."""
    value = (angle - symbol_angle) % 360.0
    if value == 180.0:
        return 0.0, "flip"
    if value == 270.0:
        return 90.0, "flip"
    return value, None


def _swap_justify(horizontal: str, vertical: str) -> tuple[str, str]:
    horizontal = {"left": "right", "right": "left"}.get(horizontal, horizontal)
    vertical = {"top": "bottom", "bottom": "top"}.get(vertical, vertical)
    return horizontal, vertical


def _label_offset(angle: float, size: float) -> tuple[float, float]:
    up = rotate((0.0, -1.0), angle)
    distance = _LABEL_OFFSET_RATIO * size
    return (up[0] * distance, up[1] * distance)


_FREE_TEXT_GAP = 0.326
_LABEL_BASELINE = 0.351
_HIER_AXIS = 1.15


def _baseline_for(mode: str, size: float, thickness: float, vertical: str) -> float | None:
    if mode == "property" and vertical == "center":
        return 0.5 * size - thickness / 2
    if mode == "free" and vertical == "center":
        return 0.5 * size - _FREE_TEXT_GAP - (thickness - 0.1524) / 2
    if mode == "sheetfield":
        return metrics()["normal"]["vjust_baseline"]["bottom"] * size
    if mode == "label" and vertical == "bottom":
        return -_LABEL_BASELINE * size
    if mode in ("hier", "sheetpin") and vertical == "center":
        return 0.5 * size - thickness / 2
    return None




def _arc_points(start: tuple[float, float], mid: tuple[float, float], end: tuple[float, float], steps: int = 24) -> list[tuple[float, float]]:
    ax, ay = start
    bx, by = mid
    cx, cy = end
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-9:
        return [start, mid, end]
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    radius = math.hypot(ax - ux, ay - uy)
    start_angle = math.atan2(ay - uy, ax - ux)
    mid_angle = math.atan2(by - uy, bx - ux)
    end_angle = math.atan2(cy - uy, cx - ux)
    two_pi = 2 * math.pi
    sweep = (end_angle - start_angle) % two_pi
    mid_sweep = (mid_angle - start_angle) % two_pi
    if mid_sweep > sweep:
        sweep = sweep - two_pi
    return [
        (ux + radius * math.cos(start_angle + sweep * i / steps), uy + radius * math.sin(start_angle + sweep * i / steps))
        for i in range(steps + 1)
    ]


def _bezier_points(points: list[tuple[float, float]], steps: int = 24) -> list[tuple[float, float]]:
    if len(points) == 2:
        return points
    if len(points) == 4:
        out = []
        for i in range(steps + 1):
            t = i / steps
            mt = 1 - t
            x = mt**3 * points[0][0] + 3 * mt**2 * t * points[1][0] + 3 * mt * t**2 * points[2][0] + t**3 * points[3][0]
            y = mt**3 * points[0][1] + 3 * mt**2 * t * points[1][1] + 3 * mt * t**2 * points[2][1] + t**3 * points[3][1]
            out.append((x, y))
        return out
    return points


def _graphic_items(node: list, doc: str, uid: str, parent: str | None = None) -> list[Item]:
    items: list[Item] = []
    stroke = sexpr.child(node, "stroke")
    width = float(sexpr.value(stroke, "width", 0.0)) if stroke else 0.0
    tag = sexpr.tag(node)
    if tag in ("polyline", "polygon"):
        pts = [(float(entry[1]), float(entry[2])) for entry in sexpr.child_all(sexpr.child(node, "pts"), "xy")]
        if pts:
            closed = tag == "polygon" or pts[0] == pts[-1]
            prim = Poly(tuple(pts), closed=closed, width=width)
            items.append(Item(uid, "graphic", doc, prim.box, layer="schematic", parent=parent, prims=[prim], meta={"shape": tag}))
    elif tag == "rectangle":
        start = sexpr.floats(node, "start")
        end = sexpr.floats(node, "end")
        if len(start) >= 2 and len(end) >= 2:
            x0, y0 = start[:2]
            x1, y1 = end[:2]
            pts = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
            prim = Poly(pts, closed=True, width=width)
            items.append(Item(uid, "graphic", doc, prim.box, layer="schematic", parent=parent, prims=[prim], meta={
                "shape": tag,
                "stroke_type": sexpr.value(stroke, "type", "default") if stroke else "default",
                "fill_type": sexpr.value(sexpr.child(node, "fill"), "type", "none") if sexpr.child(node, "fill") else "none",
            }))
    elif tag == "circle":
        center = sexpr.floats(node, "center")
        radius = float(sexpr.value(node, "radius", 0.0))
        if len(center) >= 2 and radius > 0:
            prim = circle_poly(center[0], center[1], radius, 32)
            prim = Poly(prim.points, closed=True, width=width)
            items.append(Item(uid, "graphic", doc, prim.box, layer="schematic", parent=parent, prims=[prim], meta={"shape": tag}))
    elif tag == "arc":
        start = sexpr.floats(node, "start")
        mid = sexpr.floats(node, "mid")
        end = sexpr.floats(node, "end")
        if len(start) >= 2 and len(mid) >= 2 and len(end) >= 2:
            pts = _arc_points(start[:2], mid[:2], end[:2])
            prim = Poly(tuple(pts), closed=False, width=width)
            items.append(Item(uid, "graphic", doc, prim.box, layer="schematic", parent=parent, prims=[prim], meta={"shape": tag}))
    elif tag == "bezier":
        pts = [(float(entry[1]), float(entry[2])) for entry in sexpr.child_all(sexpr.child(node, "pts"), "xy")]
        if pts:
            curve = _bezier_points(pts)
            prim = Poly(tuple(curve), closed=False, width=width)
            items.append(Item(uid, "graphic", doc, prim.box, layer="schematic", parent=parent, prims=[prim], meta={"shape": tag}))
    return items


class SchematicLoader:
    def __init__(self, root: Path, project: Path | None = None, *, read_tree=None):
        self.root = root
        self.read_tree = read_tree or sexpr.parse_file
        self.virtual_source = read_tree is not None
        self.drawing = {
            "default_wire_thickness": 6.0,
            "default_bus_thickness": 12.0,
            "default_junction_size": 40.0,
        }
        # Project drawing settings are in mils; native object overrides in mm.
        # Per-net aggregate class styling is not resolved by this loader yet.
        settings_path = project or root.with_suffix(".kicad_pro")
        if settings_path.is_file():
            try:
                settings = json.loads(settings_path.read_text(encoding="utf-8"))
                drawing = settings.get("schematic", {}).get("drawing", {})
                for key in self.drawing:
                    value = drawing.get(key)
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and value > 0:
                        self.drawing[key] = value
            except (OSError, ValueError, AttributeError):
                pass
        self.scene = Scene(project=root.stem, root=str(root))
        self.loaded: dict[Path, str] = {}
        self.page = 0
        self.geometry_cache: dict[tuple[str, int, int], tuple[list, list]] = {}

    def load(self) -> Scene:
        self._load_sheet(self.root, self.root.stem, None)
        self._self_check()
        return self.scene

    def _load_sheet(self, path: Path, name: str, sheet_node: list | None) -> None:
        resolved = path.resolve()
        if resolved in self.loaded:
            return
        self.loaded[resolved] = name
        self.page += 1
        tree = self.read_tree(path)
        paper = paper_size(tree)
        doc = Document(name=name, kind="sheet", path=str(path), paper=paper, layout=pagelayout.default_for_page(paper))
        doc.meta["title"] = self._title(tree)
        if sheet_node is not None:
            at = sexpr.floats(sheet_node, "at")
            size = sexpr.floats(sheet_node, "size")
            doc.meta["sheet_at"] = list(at[:2])
            doc.meta["sheet_size"] = list(size[:2])
        doc.meta["page"] = self.page
        self.scene.docs.append(doc)

        library = {}
        lib_node = sexpr.child(tree, "lib_symbols")
        if lib_node is not None:
            for symbol in sexpr.child_all(lib_node, "symbol"):
                if len(symbol) > 1 and isinstance(symbol[1], str):
                    library[symbol[1]] = symbol

        for node in tree[1:]:
            if not isinstance(node, list) or not node:
                continue
            tag = node[0]
            uid = self._uuid(node)
            try:
                if tag == "symbol":
                    doc.items.extend(self._symbol(node, doc.name, library))
                elif tag == "wire":
                    doc.items.extend(self._wire(node, doc.name, "wire"))
                elif tag == "bus":
                    doc.items.extend(self._wire(node, doc.name, "bus"))
                elif tag == "junction":
                    doc.items.extend(self._junction(node, doc.name))
                elif tag == "no_connect":
                    doc.items.extend(self._no_connect(node, doc.name))
                elif tag == "label":
                    doc.items.append(self._label(node, doc.name, "label", uid))
                elif tag in ("global_label", "hierarchical_label"):
                    doc.items.append(self._label(node, doc.name, tag, uid))
                elif tag == "directive_label":
                    doc.items.extend(self._directive(node, doc.name, uid))
                elif tag == "text":
                    doc.items.append(self._free_text(node, doc.name, uid))
                elif tag in ("polyline", "rectangle", "circle", "arc", "bezier"):
                    doc.items.extend(_graphic_items(node, doc.name, uid))
                elif tag == "sheet":
                    doc.items.extend(self._sheet(node, doc.name, path, uid))
            except Exception as error:  # keep loading the rest of the sheet
                self.scene.errors.append(f"{doc.name}: {tag} {uid[:8]}: {error}")
        doc.items = [item for item in doc.items if item.kind != "__skip__"]

    def _title(self, tree: list) -> str:
        block = sexpr.child(tree, "title_block")
        if block is None:
            return ""
        return str(sexpr.value(block, "title", ""))

    @staticmethod
    def _uuid(node: list) -> str:
        return str(sexpr.value(node, "uuid", ""))

    def _wire(self, node: list, doc: str, kind: str) -> list[Item]:
        pts_node = sexpr.child(node, "pts")
        points = [(float(x), float(y)) for x, y in (entry[1:] for entry in sexpr.child_all(pts_node, "xy"))]
        if len(points) < 2:
            return []
        stroke = sexpr.child(node, "stroke")
        width = float(sexpr.value(stroke, "width", 0.0)) if stroke else 0.0
        if width == 0:
            width = self.drawing["default_bus_thickness" if kind == "bus" else "default_wire_thickness"] * 0.0254
        prims = [Seg(points[i], points[i + 1], width) for i in range(len(points) - 1)]
        box = prims[0].box
        for prim in prims[1:]:
            box = box.union(prim.box)
        uid = self._uuid(node)
        return [
            Item(
                uid,
                kind,
                doc,
                box,
                layer="schematic",
                prims=prims,
                meta={"points": [list(point) for point in points], "width": width},
            )
        ]

    def _junction(self, node: list, doc: str) -> list[Item]:
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return []
        diameter = float(sexpr.value(node, "diameter", 0.0)) or self.drawing["default_junction_size"] * 0.0254
        radius = diameter / 2
        box = Box.around(at[0], at[1], radius)
        return [Item(self._uuid(node), "junction", doc, box, layer="schematic", meta={"at": [at[0], at[1]], "radius": radius})]

    def _no_connect(self, node: list, doc: str) -> list[Item]:
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return []
        box = Box.around(at[0], at[1], 0.635)
        return [Item(self._uuid(node), "no_connect", doc, box, layer="schematic", meta={"at": [at[0], at[1]]})]

    def _label(self, node: list, doc: str, kind: str, uid: str) -> Item:
        text = str(node[1]) if len(node) > 1 else ""
        at_values = sexpr.floats(node, "at")
        x, y = at_values[:2]
        angle = at_values[2] if len(at_values) > 2 else 0.0
        effects = _effects(sexpr.child(node, "effects"))
        meta = {"anchor": [x, y], "shape": sexpr.value(node, "shape", "")}
        mode = "label" if kind == "label" else "hier"
        axis = 0.0 if kind == "label" else _HIER_AXIS
        return _text_item(doc, kind, uid, text, (x, y, angle), effects, mode=mode, axis_offset=axis, meta=meta)

    def _directive(self, node, doc, uid):
        """Measured class fields plus a schematic preview of the directive stem.

        The native KiCad plot is authoritative for the exact directive glyph.
        """
        at=sexpr.floats(node,"at")
        if len(at)<2:
            raise ValueError("missing directive anchor")
        x,y=at[:2]; angle=at[2] if len(at)>2 else 0
        length=float(sexpr.value(node,"length",1.27))
        dx,dy=rotate((length,0),-angle)
        end=(x+dx,y+dy)
        stem=Seg((x,y),end,.1524)
        items=[Item(uid,"graphic",doc,stem.box,layer="schematic",prims=[stem],
                    meta={"shape":"net_class_directive","anchor":[x,y]})]
        for i,prop in enumerate(sexpr.child_all(node,"property")):
            if len(prop)<3 or prop[1].casefold()!="net class":
                continue
            location=sexpr.floats(prop,"at")
            if len(location)<2:
                raise ValueError("missing class field position")
            items.append(_text_item(doc,"text",f"{uid}:class:{i}",str(prop[2]),
                         (location[0],location[1],location[2] if len(location)>2 else 0),
                         _effects(sexpr.child(prop,"effects")),parent=uid,
                         meta={"field":"Net Class"}))
        return items

    def _free_text(self, node: list, doc: str, uid: str) -> Item:
        text = str(node[1]) if len(node) > 1 else ""
        at_values = sexpr.floats(node, "at")
        x, y = at_values[:2]
        angle = at_values[2] if len(at_values) > 2 else 0.0
        effects = _effects(sexpr.child(node, "effects"))
        return _text_item(doc, "text", uid, text, (x, y, angle), effects, mode="free")

    def _sheet(self, node: list, doc: str, parent: Path, uid: str) -> list[Item]:
        items: list[Item] = []
        at = sexpr.floats(node, "at")
        size = sexpr.floats(node, "size")
        if len(at) >= 2 and len(size) >= 2:
            points = ((at[0], at[1]), (at[0] + size[0], at[1]), (at[0] + size[0], at[1] + size[1]), (at[0], at[1] + size[1]))
            prim = Poly(points, closed=True, width=0.1524)
            items.append(Item(uid, "sheet", doc, prim.box, layer="schematic", prims=[prim], meta={"name": self._sheet_property(node, "Sheetname")}))
        name = self._sheet_property(node, "Sheetname")
        filename = self._sheet_property(node, "Sheetfile")
        for prop in sexpr.child_all(node, "property"):
            if len(prop) < 3:
                continue
            label = prop[1]
            if label not in ("Sheetname", "Sheetfile"):
                continue
            effects = _effects(sexpr.child(prop, "effects"))
            at_values = sexpr.floats(prop, "at")
            if len(at_values) < 2:
                continue
            angle = at_values[2] if len(at_values) > 2 else 0.0
            hidden = sexpr.flag(prop, "hide")
            items.append(
                _text_item(
                    doc,
                    "sheetfield",
                    f"{uid}:{label}",
                    str(prop[2]),
                    (at_values[0], at_values[1], angle),
                    effects,
                    hidden=hidden,
                    mode="sheetfield",
                    parent=uid,
                    meta={"field": label},
                )
            )
        for pin in sexpr.child_all(node, "pin"):
            effects = _effects(sexpr.child(pin, "effects"))
            at_values = sexpr.floats(pin, "at")
            if len(at_values) < 2:
                continue
            angle = at_values[2] if len(at_values) > 2 else 0.0
            offset = _label_offset(angle, effects["size"])
            items.append(
                _text_item(
                    doc,
                    "sheetpin",
                    str(sexpr.value(pin, "uuid", f"{uid}:{pin[1]}")),
                    str(pin[1]),
                    (at_values[0], at_values[1], angle),
                    effects,
                    mode="sheetpin",
                    parent=uid,
                    meta={"anchor": [at_values[0], at_values[1]], "sheet": name},
                )
            )
        if filename:
            child_path = (parent.parent / filename).resolve()
            if self.virtual_source or child_path.exists():
                try:
                    self._load_sheet(child_path, name or child_path.stem, node)
                except Exception as error:
                    self.scene.errors.append(f"{doc}: sheet {filename}: {error}")
            else:
                self.scene.errors.append(f"{doc}: missing sheet file {filename}")
        return items

    @staticmethod
    def _sheet_property(node: list, name: str) -> str:
        for prop in sexpr.child_all(node, "property"):
            if len(prop) >= 3 and prop[1] == name:
                return str(prop[2])
        return ""

    def _symbol(self, node: list, doc: str, library: dict) -> list[Item]:
        lib_id = str(sexpr.value(node, "lib_id", ""))
        at_values = sexpr.floats(node, "at")
        if len(at_values) < 2:
            return []
        origin = (at_values[0], at_values[1])
        angle = at_values[2] if len(at_values) > 2 else 0.0
        mirror = sexpr.value(node, "mirror")
        unit = int(sexpr.value(node, "unit", 1))
        style = int(sexpr.value(node, "body_style", 1))
        uid = self._uuid(node)
        lib_symbol = library.get(lib_id)
        reference = self._property_value(node, "Reference")
        value = self._property_value(node, "Value")
        items: list[Item] = []
        pin_names_node = sexpr.child(lib_symbol, "pin_names") if lib_symbol is not None else None
        pin_numbers_node = sexpr.child(lib_symbol, "pin_numbers") if lib_symbol is not None else None
        names_offset = float(sexpr.value(pin_names_node, "offset", 0.508)) if pin_names_node is not None else 0.508
        names_hidden = sexpr.flag(pin_names_node, "hide") if pin_names_node is not None else False
        numbers_hidden = sexpr.flag(pin_numbers_node, "hide") if pin_numbers_node is not None else False

        body = None
        if lib_symbol is not None:
            cache_key = (lib_id, unit, style)
            geometry = self.geometry_cache.get(cache_key)
            if geometry is None:
                geometry = self._lib_geometry(lib_symbol, unit, style)
                self.geometry_cache[cache_key] = geometry
            pins, graphics = geometry
            for index, pin in enumerate(pins):
                p0, p1 = self._pin_endpoints(pin, origin, angle, mirror)
                width = 0.1524
                prim = Seg(p0, p1, width)
                hidden = sexpr.flag(pin, "hide")
                body = prim.box if body is None else body.union(prim.box)
                items.append(
                    Item(
                        f"{uid}:pin:{index}",
                        "pin",
                        doc,
                        prim.box,
                        layer="schematic",
                        pin=str(sexpr.value(pin, "number", "")),
                        parent=uid,
                        hidden=hidden,
                        prims=[prim],
                        meta={
                            "endpoint": [p0[0], p0[1]],
                            "body_end": [p1[0], p1[1]],
                            "name": str(sexpr.value(pin, "name", "")),
                            "type": pin[1] if len(pin) > 1 else "",
                        },
                    )
                )
                if not hidden:
                    items.extend(
                        self._pin_text(
                            pin,
                            doc,
                            uid,
                            p0,
                            p1,
                            names_offset,
                            names_hidden,
                            numbers_hidden,
                            index,
                        )
                    )
            for points, closed, width in graphics:
                global_points = [symbol_point((point[0], -point[1]), origin, angle, mirror) for point in points]
                prim = Poly(tuple(global_points), closed=closed, width=width)
                body = prim.box if body is None else body.union(prim.box)
                items.append(Item(f"{uid}:g{len(items)}", "graphic", doc, prim.box, layer="schematic", parent=uid, prims=[prim], meta={"shape": "symbol"}))
        if body is not None:
            items.append(
                Item(
                    uid,
                    "symbol",
                    doc,
                    body,
                    layer="schematic",
                    angle=angle,
                    ref=reference,
                    meta={"lib_id": lib_id, "value": value, "unit": unit, "angle": angle, "mirror": mirror, "origin": [origin[0], origin[1]]},
                )
            )
        else:
            items.append(
                Item(
                    uid,
                    "symbol",
                    doc,
                    Box.around(origin[0], origin[1], 0.5),
                    layer="schematic",
                    angle=angle,
                    ref=reference,
                    meta={"lib_id": lib_id, "value": value, "unit": unit, "angle": angle, "mirror": mirror, "origin": [origin[0], origin[1]]},
                )
            )
        # fields are stored at absolute sheet positions; their angle is
        # relative to the symbol orientation
        for prop in sexpr.child_all(node, "property"):
            if len(prop) < 3:
                continue
            field = prop[1]
            text = str(prop[2])
            if field in ("Reference", "Value") and not text:
                continue
            effects = _effects(sexpr.child(prop, "effects"))
            at_values = sexpr.floats(prop, "at")
            if len(at_values) < 2:
                continue
            prop_angle = at_values[2] if len(at_values) > 2 else 0.0
            effective = (prop_angle + angle) % 360.0
            hidden = sexpr.flag(prop, "hide") or effects["hidden"]
            items.append(
                _text_item(
                    doc,
                    "text" if field in ("Reference", "Value") else "field",
                    f"{uid}:{field}",
                    text,
                    (at_values[0], at_values[1], effective),
                    effects,
                    hidden=hidden,
                    mode="property",
                    parent=uid,
                    meta={"field": field, "ref": reference, "symbol_angle": angle},
                )
            )
        return items

    @staticmethod
    def _property_value(node: list, name: str) -> str:
        for prop in sexpr.child_all(node, "property"):
            if len(prop) >= 3 and prop[1] == name:
                return str(prop[2])
        return ""

    @staticmethod
    def _pin_text(
        pin: list,
        doc: str,
        symbol_uid: str,
        p0: tuple[float, float],
        p1: tuple[float, float],
        names_offset: float,
        names_hidden: bool,
        numbers_hidden: bool,
        index: int,
    ) -> list[Item]:
        from .pintext import pin_text_layouts

        items: list[Item] = []
        for entry in pin_text_layouts(pin, p0, p1, names_offset, names_hidden, numbers_hidden):
            effects = entry["effects"]
            anchor = entry["anchor"]
            items.append(
                _text_item(
                    doc,
                    entry["kind"],
                    f"{symbol_uid}:pin:{index}:{entry['kind']}",
                    entry["text"],
                    (anchor[0], anchor[1], entry["angle"]),
                    effects,
                    mode="property",
                    parent=symbol_uid,
                    meta={"pin": entry["pin"], "field": entry["field"]},
                )
            )
        return items

    @staticmethod
    def _lib_geometry(lib_symbol: list, unit: int, style: int) -> tuple[list[list], list[tuple[list, bool, float]]]:
        pins: list[list] = []
        graphics: list[tuple[list, bool, float]] = []
        for sub in sexpr.child_all(lib_symbol, "symbol"):
            if len(sub) < 2:
                continue
            match = _PIN_UNIT.search(str(sub[1]))
            if not match:
                continue
            sub_unit, sub_style = int(match.group(1)), int(match.group(2))
            if sub_unit not in (0, unit) or sub_style not in (0, style):
                continue
            pins.extend(sexpr.child_all(sub, "pin"))
            for shape in ("polyline", "rectangle", "circle", "arc"):
                for node in sexpr.child_all(sub, shape):
                    geometry = _symbol_shape(node)
                    if geometry is not None:
                        graphics.append(geometry)
        return pins, graphics

    @staticmethod
    def _pin_endpoints(pin: list, origin: tuple[float, float], angle: float, mirror: str | None) -> tuple[tuple[float, float], tuple[float, float]]:
        at = sexpr.floats(pin, "at")
        if len(at) < 2:
            return (origin, origin)
        x, y = at[0], at[1]
        direction = at[2] if len(at) > 2 else 0.0
        length = float(sexpr.value(pin, "length", 0.0))
        # Both points are in library y-up coordinates. The shared native
        # transform handles the y flip, rotation and mirror exactly once.
        start = (x, y)
        end = (x + length * math.cos(math.radians(direction)), y + length * math.sin(math.radians(direction)))
        p0 = symbol_point(start, origin, angle, mirror)
        p1 = symbol_point(end, origin, angle, mirror)
        return p0, p1

    def _self_check(self) -> None:
        from .geom import SegmentIndex, dist_point_seg

        exact = {}
        pins = []
        indexes = {}
        for doc in self.scene.docs:
            entries = [(item.uid, prim) for item in doc.items if item.kind in ("wire", "bus") for prim in item.prims if isinstance(prim, Seg)]
            indexes[doc.name] = SegmentIndex(entries)
            for item in doc.items:
                if item.kind in ("wire", "bus"):
                    for point in item.meta.get("points", []):
                        exact[(item.doc, round(point[0] * 100), round(point[1] * 100))] = "wire"
                elif item.kind == "junction":
                    at = item.meta.get("at", [0, 0])
                    exact[(item.doc, round(at[0] * 100), round(at[1] * 100))] = "junction"
                elif item.kind in ("no_connect", "label", "global_label", "hierarchical_label", "sheetpin"):
                    at = item.meta.get("anchor") or item.meta.get("at")
                    if at:
                        exact[(item.doc, round(at[0] * 100), round(at[1] * 100))] = item.kind
        for item in self.scene.by_kind("pin"):
            point = item.meta.get("endpoint", (0, 0))
            pins.append((item, point))
        pin_points = {}
        for item, point in pins:
            key = (item.doc, round(point[0] * 100), round(point[1] * 100))
            pin_points[key] = pin_points.get(key, 0) + 1
        matched = 0
        visible = 0
        for item, point in pins:
            if item.hidden:
                continue
            visible += 1
            key = (item.doc, round(point[0] * 100), round(point[1] * 100))
            if key in exact or pin_points.get(key, 0) > 1:
                matched += 1
                continue
            index = indexes.get(item.doc)
            if index is None:
                continue
            if any(dist_point_seg(point, seg) < 0.005 for _, seg in index.query_point(point, 0.02)):
                matched += 1
        self.scene.meta["pin_endpoints"] = {"visible": visible, "matched": matched}
        self.scene.meta["pin_match_ratio"] = round(matched / visible, 4) if visible else 0.0


def _symbol_shape(node: list) -> tuple[list, bool, float] | None:
    tag = sexpr.tag(node)
    stroke = sexpr.child(node, "stroke")
    width = float(sexpr.value(stroke, "width", 0.0)) if stroke else 0.0
    if tag in ("polyline", "polygon"):
        points = [(float(x), float(y)) for x, y in (entry[1:] for entry in sexpr.child_all(sexpr.child(node, "pts"), "xy"))]
        if points:
            return ([(x, -y) for x, y in points], tag == "polygon" or points[0] == points[-1], width)
    elif tag == "rectangle":
        start = sexpr.floats(node, "start")
        end = sexpr.floats(node, "end")
        if len(start) >= 2 and len(end) >= 2:
            x0, y0 = start[:2]
            x1, y1 = end[:2]
            return ([(x0, -y0), (x1, -y0), (x1, -y1), (x0, -y1)], True, width)
    elif tag == "circle":
        center = sexpr.floats(node, "center")
        radius = float(sexpr.value(node, "radius", 0.0))
        if len(center) >= 2 and radius > 0:
            points = circle_poly(center[0], center[1], radius, 32).points
            return ([(x, -y) for x, y in points], True, width)
    elif tag == "arc":
        start = sexpr.floats(node, "start")
        mid = sexpr.floats(node, "mid")
        end = sexpr.floats(node, "end")
        if len(start) >= 2 and len(mid) >= 2 and len(end) >= 2:
            points = _arc_points(start[:2], mid[:2], end[:2])
            return ([(x, -y) for x, y in points], False, width)
    return None


def load(path) -> Scene:
    path = Path(path)
    project_path = path if path.suffix == ".kicad_pro" else None
    if project_path is not None:
        from .project import resolve

        resolution = resolve(path)
        if resolution.schematic is None:
            raise FileNotFoundError(f"no root schematic beside {path}")
        path = resolution.schematic
    loader = SchematicLoader(path, project_path)
    loader.scene.project = path.stem
    return loader.load()
