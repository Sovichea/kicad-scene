"""PCB board and footprint geometry.

Footprint-local points are rotated by the footprint angle with KiCad's
screen-space convention and then translated.  Pad shapes are polygons so
clearance checks can compare real copper.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

from . import pagelayout, sexpr
from .font import layout_text
from .geom import Box, Poly, Seg, circle_poly, dist_point_seg, dist_seg_seg, point_in_poly, rotate, rounded_rect
from .scene import Document, Item, Scene

DEFAULT_THICKNESS = 0.15
_NET_NUMBER = re.compile(r"^-?\d+$")
_MASK_LAYERS = ("F.Mask", "B.Mask")
_SILK_LAYERS = ("F.SilkS", "B.SilkS", "F.Silkscreen", "B.Silkscreen")
_COURTYARD_LAYERS = ("F.CrtYd", "B.CrtYd", "F.Courtyard", "B.Courtyard")


def _layer(node: list, default: str = "") -> str:
    value = sexpr.value(node, "layer", default)
    return str(value)


def _board_shape_kind(layer: str) -> str:
    if layer == "Edge.Cuts":
        return "edge"
    if layer in _SILK_LAYERS:
        return "silk"
    if layer in _COURTYARD_LAYERS:
        return "courtyard"
    if layer.endswith("Fab"):
        return "fab"
    return "drawing"


def _net_name(node: list, nets: dict[str, str]) -> str:
    entry = sexpr.child(node, "net")
    if entry is None or len(entry) < 2:
        return ""
    first = entry[1]
    if isinstance(first, str) and _NET_NUMBER.match(first):
        return nets.get(first, str(entry[2]) if len(entry) > 2 else "")
    return str(first)


def _stroke_width(node: list) -> float:
    stroke = sexpr.child(node, "stroke")
    if stroke is not None:
        return float(sexpr.value(stroke, "width", 0.0))
    return float(sexpr.value(node, "width", 0.0))


def _effects(node: list | None) -> dict:
    if node is None:
        return {
            "size": 1.0,
            "thickness": DEFAULT_THICKNESS,
            "horizontal": "center",
            "vertical": "center",
            "bold": False,
            "italic": False,
            "mirror": False,
            "hidden": False,
        }
    font = sexpr.child(node, "font")
    size = 1.0
    thickness = DEFAULT_THICKNESS
    bold = False
    italic = False
    if font is not None:
        values = sexpr.floats(font, "size")
        if values:
            size = values[0]
        thickness = float(sexpr.value(font, "thickness", 0.0)) or max(DEFAULT_THICKNESS, size / 8)
        bold = sexpr.flag(font, "bold")
        italic = sexpr.flag(font, "italic")
    horizontal, vertical = sexpr.justify(node)
    justify = sexpr.child(node, "justify")
    mirror = bool(justify and "mirror" in justify[1:])
    return {
        "size": size,
        "thickness": thickness,
        "horizontal": horizontal,
        "vertical": vertical,
        "bold": bold,
        "italic": italic,
        "mirror": mirror,
        "hidden": sexpr.flag(node, "hide"),
    }


def _local_point(node: list, name: str) -> tuple[float, float, float]:
    values = sexpr.floats(node, name)
    if len(values) < 2:
        return (0.0, 0.0, 0.0)
    return (values[0], values[1], values[2] if len(values) > 2 else 0.0)


class BoardLoader:
    def __init__(self, path: Path):
        self.path = path
        self.scene = Scene(project=path.stem, root=str(path))
        self.doc = Document(name="board", kind="board", path=str(path))
        self.nets: dict[str, str] = {}
        self.net_names: set[str] = set()
        self.edge_segments: list[Seg] = []
        self.keepouts: list[Item] = []
        self.outline: list[Seg] = []

    def load(self) -> Scene:
        tree = sexpr.parse_file(self.path)
        self.scene.project = self.path.stem
        self.doc.paper = _paper(tree)
        self.doc.layout = pagelayout.default_for_page(self.doc.paper)
        self.doc.meta["thickness"] = float(sexpr.value(sexpr.child(tree, "general") or [], "thickness", 1.6))
        self.doc.meta["title"] = self._title(tree)
        for net in sexpr.child_all(tree, "net"):
            if len(net) >= 3:
                self.nets[str(net[1])] = str(net[2])
                self.net_names.add(str(net[2]))
        for node in tree[1:]:
            if not isinstance(node, list) or not node:
                continue
            tag = node[0]
            uid = str(sexpr.value(node, "uuid", ""))
            try:
                if tag == "footprint":
                    self._footprint(node, uid)
                elif tag == "gr_line":
                    self._board_shape(node, uid, _board_shape_kind(_layer(node)))
                elif tag in ("gr_rect", "gr_circle", "gr_arc", "gr_poly", "gr_curve"):
                    self._board_shape(node, uid, _board_shape_kind(_layer(node)))
                elif tag == "gr_text":
                    self._board_text(node, uid)
                elif tag == "segment":
                    self._track(node, uid)
                elif tag == "arc":
                    self._track_arc(node, uid)
                elif tag == "via":
                    self._via(node, uid)
                elif tag == "zone":
                    self._zone(node, uid)
            except Exception as error:
                self.scene.errors.append(f"board: {tag} {uid[:8]}: {error}")
        self._outline()
        self.scene.docs.append(self.doc)
        self.scene.meta.update(
            {
                "footprints": sum(1 for item in self.doc.items if item.kind == "footprint"),
                "pads": sum(1 for item in self.doc.items if item.kind == "pad"),
                "tracks": sum(1 for item in self.doc.items if item.kind == "track"),
                "vias": sum(1 for item in self.doc.items if item.kind == "via"),
                "edge_items": sum(1 for item in self.doc.items if item.kind == "edge"),
            }
        )
        return self.scene

    @staticmethod
    def _title(tree: list) -> str:
        block = sexpr.child(tree, "title_block")
        return str(sexpr.value(block, "title", "")) if block else ""

    # ---------------------------------------------------------------- board

    def _board_shape(self, node: list, uid: str, kind: str) -> None:
        prims = _shape_prims(node, 0.0, 0.0)
        if not prims:
            return
        box = prims[0].box
        for prim in prims[1:]:
            box = box.union(prim.box)
        layer = _layer(node)
        self.doc.items.append(Item(uid, kind, "board", box, layer=layer, prims=prims, meta={"shape": sexpr.tag(node)}))
        if kind == "edge":
            for prim in prims:
                self.outline.append(prim)
            if sexpr.tag(node) in ("gr_circle", "gr_arc", "gr_curve"):
                approximations = self.doc.meta.setdefault("approximations", [])
                note = "curved board edges are tessellated"
                if note not in approximations:
                    approximations.append(note)

    def _board_text(self, node: list, uid: str) -> None:
        text = str(node[1]) if len(node) > 1 else ""
        values = sexpr.floats(node, "at")
        x, y = values[:2]
        angle = values[2] if len(values) > 2 else 0.0
        effects = _effects(sexpr.child(node, "effects"))
        layer = _layer(node)
        item = _text_item("board", uid, text, (x, y), angle, effects, layer)
        self.doc.items.append(item)

    def _track(self, node: list, uid: str) -> None:
        start = sexpr.floats(node, "start")
        end = sexpr.floats(node, "end")
        if len(start) < 2 or len(end) < 2:
            return
        width = float(sexpr.value(node, "width", 0.0))
        layer = _layer(node)
        seg = Seg((start[0], start[1]), (end[0], end[1]), width)
        self.doc.items.append(
            Item(
                uid,
                "track",
                "board",
                seg.box,
                layer=layer,
                net=_net_name(node, self.nets),
                prims=[seg],
                meta={"width": width},
            )
        )

    def _track_arc(self, node: list, uid: str) -> None:
        start = sexpr.floats(node, "start")
        mid = sexpr.floats(node, "mid")
        end = sexpr.floats(node, "end")
        if len(start) < 2 or len(mid) < 2 or len(end) < 2:
            return
        width = float(sexpr.value(node, "width", 0.0))
        points = _arc_points(start[:2], mid[:2], end[:2])
        prims = [Seg(points[i], points[i + 1], width) for i in range(len(points) - 1)]
        box = prims[0].box
        for prim in prims[1:]:
            box = box.union(prim.box)
        self.doc.items.append(
            Item(uid, "track", "board", box, layer=_layer(node), net=_net_name(node, self.nets), prims=prims, meta={"width": width, "arc": True})
        )

    def _via(self, node: list, uid: str) -> None:
        values = sexpr.floats(node, "at")
        if len(values) < 2:
            return
        size = float(sexpr.value(node, "size", 0.0))
        radius = size / 2
        box = Box.around(values[0], values[1], radius)
        layers = [str(value) for value in sexpr.values(node, "layers")]
        if not layers:
            layers = ["*"]
        self.doc.items.append(
            Item(
                uid,
                "via",
                "board",
                box,
                layer=",".join(layers),
                net=_net_name(node, self.nets),
                prims=[circle_poly(values[0], values[1], radius, 24)],
                meta={"size": size, "drill": float(sexpr.value(node, "drill", 0.0)), "at": [values[0], values[1]], "layers": layers},
            )
        )

    def _zone(self, node: list, uid: str) -> None:
        polygon_node = sexpr.child(node, "polygon")
        points = []
        if polygon_node is not None:
            pts = sexpr.child(polygon_node, "pts")
            points = [(float(entry[1]), float(entry[2])) for entry in sexpr.child_all(pts, "xy")]
        if not points:
            return
        prim = Poly(tuple(points), closed=True, width=0.0, filled=True)
        keepout_node = sexpr.child(node, "keepout")
        keepout = keepout_node is not None
        restrictions = {}
        if keepout_node is not None:
            for entry in keepout_node[1:]:
                if isinstance(entry, list) and len(entry) >= 2:
                    restrictions[str(entry[0])] = str(entry[1])
        layers = [str(value) for value in sexpr.values(node, "layers")]
        single = sexpr.value(node, "layer")
        if single and str(single) not in layers:
            layers.append(str(single))
        self.doc.items.append(
            Item(
                uid,
                "keepout" if keepout else "zone",
                "board",
                prim.box,
                layer=",".join(layers),
                net=_net_name(node, self.nets),
                prims=[prim],
                meta={"name": str(sexpr.value(node, "name", "")), "layers": layers, "keepout": restrictions},
            )
        )

    def _outline(self) -> None:
        if not self.outline:
            return
        segments: list[Seg] = []
        for prim in self.outline:
            if isinstance(prim, Seg):
                segments.append(prim)
            elif isinstance(prim, Poly):
                segments.extend(prim.segments())
        box = self.outline[0].box
        for prim in self.outline[1:]:
            box = box.union(prim.box)
        self.doc.meta["outline"] = list(box.rounded())
        self.doc.meta["size"] = [round(box.width, 3), round(box.height, 3)]
        loops, closed = _outline_loops(segments)
        if loops:
            roles = _outline_roles(loops)
            self.doc.meta["outline_loops"] = [
                {"role": roles[index], "points": [[round(x, 3), round(y, 3)] for x, y in loop]}
                for index, loop in enumerate(loops)
            ]
        self.doc.meta["outline_closed"] = closed
        if not closed:
            self.scene.errors.append("board: outline is not a closed loop; boundary checks are conservative")
            self.doc.meta.setdefault("approximations", []).append("board outline is open; boundary checks fall back to its bounding box")

    # ------------------------------------------------------------ footprint

    def _footprint(self, node: list, uid: str) -> None:
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return
        origin = (at[0], at[1])
        angle = at[2] if len(at) > 2 else 0.0
        library = str(node[1]) if len(node) > 1 else ""
        side = _layer(node, "F.Cu")
        reference = _property(node, "Reference")
        value = _property(node, "Value")
        attrs = []
        for entry in sexpr.child_all(node, "attr"):
            attrs.extend(str(value) for value in entry[1:])
        model = sexpr.child(node, "model")
        children: list[Item] = []
        boxes: list[Box] = []

        for shape in node[1:]:
            if not isinstance(shape, list) or not shape:
                continue
            tag = shape[0]
            if tag in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve"):
                item = self._footprint_shape(shape, uid, origin, angle, side)
                if item is not None:
                    children.append(item)
                    boxes.append(item.box)
            elif tag == "pad":
                item = self._pad(shape, uid, origin, angle, reference, side)
                if item is not None:
                    children.append(item)
                    boxes.append(item.box)
            elif tag == "fp_text":
                item = self._footprint_text(shape, uid, origin, angle, reference)
                if item is not None:
                    children.append(item)
            elif tag == "property":
                item = self._footprint_property(shape, uid, origin, angle, reference)
                if item is not None:
                    children.append(item)
            elif tag == "zone":
                # footprint keepouts are still board geometry
                pass

        if not boxes:
            boxes = [Box.around(origin[0], origin[1], 0.5)]
        box = boxes[0]
        for entry in boxes[1:]:
            box = box.union(entry)
        self.doc.items.append(
            Item(
                uid,
                "footprint",
                "board",
                box,
                layer=side,
                angle=angle,
                ref=reference,
                meta={
                    "library": library,
                    "value": value,
                    "angle": angle,
                    "attr": attrs,
                    "model": str(model[1]) if model is not None and len(model) > 1 else "",
                    "dnp": sexpr.flag(node, "dnp"),
                    "origin": [origin[0], origin[1]],
                },
            )
        )
        self.doc.items.extend(children)

    def _footprint_shape(self, node: list, parent: str, origin, angle: float, side: str) -> Item | None:
        layer = _layer(node)
        prims = _shape_prims(node, origin[0], origin[1], angle)
        if not prims:
            return None
        kind = "courtyard" if layer in _COURTYARD_LAYERS else "silk" if layer in _SILK_LAYERS else "fab" if layer.endswith("Fab") else "drawing"
        box = prims[0].box
        for prim in prims[1:]:
            box = box.union(prim.box)
        uid = str(sexpr.value(node, "uuid", ""))
        return Item(uid, kind, "board", box, layer=layer, parent=parent, prims=prims, meta={"shape": sexpr.tag(node)})

    def _pad(self, node: list, parent: str, origin, angle: float, reference: str, side: str) -> Item | None:
        number = str(node[1]) if len(node) > 1 else ""
        pad_type = str(node[2]) if len(node) > 2 else ""
        shape = str(node[3]) if len(node) > 3 else ""
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return None
        local = (at[0], at[1])
        local_angle = at[2] if len(at) > 2 else 0.0
        size = sexpr.floats(node, "size")
        width = size[0] if len(size) > 0 else 0.0
        height = size[1] if len(size) > 1 else width
        center = _to_global(local, origin, angle)
        pad_angle = local_angle % 360.0
        ratio = float(sexpr.value(node, "roundrect_rratio", 0.0))
        prim = _pad_polygon(shape, center, width, height, pad_angle, ratio, node)
        if prim is None:
            return None
        drill = sexpr.child(node, "drill")
        drill_size = 0.0
        drill_oval = False
        if drill is not None:
            values = [entry for entry in drill[1:] if not isinstance(entry, list)]
            if values and values[0] == "oval":
                drill_oval = True
                values = values[1:]
            if values:
                drill_size = float(values[0])
        if shape == "circle":
            radius = width / 2
        elif shape == "oval":
            radius = min(width, height) / 2
        elif shape == "roundrect":
            radius = min(width, height) * ratio
        else:
            radius = 0.0
        layers = [str(value) for value in sexpr.values(node, "layers")]
        net = _net_name(node, self.nets)
        uid = str(sexpr.value(node, "uuid", ""))
        return Item(
            uid,
            "pad",
            "board",
            prim.box,
            layer=",".join(layers),
            ref=reference,
            pin=number,
            net=net,
            parent=parent,
            prims=[prim],
            meta={
                "type": pad_type,
                "shape": shape,
                "size": [width, height],
                "angle": pad_angle,
                "radius": radius,
                "drill": drill_size,
                "drill_oval": drill_oval,
                "pintype": str(sexpr.value(node, "pintype", "")),
                "pinfunction": str(sexpr.value(node, "pinfunction", "")),
                "center": [center[0], center[1]],
                "side": side,
            },
        )

    def _footprint_text(self, node: list, parent: str, origin, angle: float, reference: str) -> Item | None:
        if len(node) < 3:
            return None
        field = str(node[1])
        text = str(node[2])
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return None
        local = (at[0], at[1])
        local_angle = at[2] if len(at) > 2 else 0.0
        effects = _effects(sexpr.child(node, "effects"))
        hidden = sexpr.flag(node, "hide") or effects["hidden"]
        layer = _layer(node)
        colors = None
        center = _to_global(local, origin, angle)
        return _text_item(
            "board",
            str(sexpr.value(node, "uuid", "")),
            text,
            center,
            local_angle % 360.0,
            effects,
            layer,
            parent=parent,
            hidden=hidden or field in ("value",) and layer.endswith("Fab"),
            ref=reference,
            meta={"field": field},
        )

    def _footprint_property(self, node: list, parent: str, origin, angle: float, reference: str) -> Item | None:
        if len(node) < 3:
            return None
        field = str(node[1])
        text = str(node[2])
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return None
        local = (at[0], at[1])
        local_angle = at[2] if len(at) > 2 else 0.0
        effects = _effects(sexpr.child(node, "effects"))
        hidden = sexpr.flag(node, "hide") or effects["hidden"]
        layer = _layer(node)
        center = _to_global(local, origin, angle)
        return _text_item(
            "board",
            str(sexpr.value(node, "uuid", "")),
            text,
            center,
            local_angle % 360.0,
            effects,
            layer,
            parent=parent,
            hidden=hidden,
            ref=reference,
            meta={"field": field},
        )


def _property(node: list, name: str) -> str:
    for prop in sexpr.child_all(node, "property"):
        if len(prop) >= 3 and prop[1] == name:
            return str(prop[2])
    # KiCad 6/7 stores footprint identity as fp_text; use its native
    # Reference/Value without reserializing or changing the fixture.
    legacy_role = {"Reference": "reference", "Value": "value"}.get(name)
    if legacy_role and sexpr.tag(node) in {"footprint", "module"}:
        fields = [str(t[2]) for t in sexpr.child_all(node, "fp_text")
                  if len(t) >= 3 and t[1] == legacy_role]
        if len(fields) == 1:
            return fields[0]
    return ""


def _to_global(local: tuple[float, float], origin: tuple[float, float], angle: float) -> tuple[float, float]:
    x, y = rotate(local, angle)
    return (origin[0] + x, origin[1] + y)


def _paper(tree: list) -> tuple[float, float]:
    entry = sexpr.child(tree, "paper")
    if not entry or len(entry) < 2:
        return (0.0, 0.0)
    sizes = {"A4": (297.0, 210.0), "A3": (420.0, 297.0), "A2": (594.0, 420.0), "A1": (841.0, 594.0), "A0": (1189.0, 841.0)}
    return sizes.get(str(entry[1]), (0.0, 0.0))


def _shape_prims(node: list, origin_x: float, origin_y: float, angle: float = 0.0) -> list[Seg | Poly]:
    tag = sexpr.tag(node)
    width = _stroke_width(node)
    fill = sexpr.child(node, "fill")
    filled = fill is not None and len(fill) > 1 and fill[1] not in ("no", "none")

    def point(values: tuple[float, ...]) -> tuple[float, float]:
        if origin_x or origin_y or angle:
            return _to_global((values[0], values[1]), (origin_x, origin_y), angle)
        return (values[0], values[1])

    if tag in ("fp_line", "gr_line"):
        start = sexpr.floats(node, "start")
        end = sexpr.floats(node, "end")
        if len(start) < 2 or len(end) < 2:
            return []
        return [Seg(point(start), point(end), width)]
    if tag in ("fp_rect", "gr_rect"):
        start = sexpr.floats(node, "start")
        end = sexpr.floats(node, "end")
        if len(start) < 2 or len(end) < 2:
            return []
        corners = ((start[0], start[1]), (end[0], start[1]), (end[0], end[1]), (start[0], end[1]))
        return [Poly(tuple(point(c) for c in corners), closed=True, width=width, filled=filled)]
    if tag in ("fp_circle", "gr_circle"):
        center = sexpr.floats(node, "center")
        if len(center) < 2:
            return []
        if tag == "gr_circle":
            radius = float(sexpr.value(node, "radius", 0.0))
        else:
            end = sexpr.floats(node, "end")
            radius = math.dist(center[:2], end[:2]) if len(end) >= 2 else 0.0
        if radius <= 0:
            return []
        center_global = point(center)
        polygon = circle_poly(center_global[0], center_global[1], radius, 32)
        return [Poly(polygon.points, closed=True, width=width, filled=filled)]
    if tag in ("fp_arc", "gr_arc"):
        start = sexpr.floats(node, "start")
        mid = sexpr.floats(node, "mid")
        end = sexpr.floats(node, "end")
        if len(start) < 2 or len(mid) < 2 or len(end) < 2:
            return []
        global_start = point(start)
        global_mid = point(mid)
        global_end = point(end)
        points = _arc_points(global_start, global_mid, global_end)
        return [Poly(tuple(points), closed=False, width=width)]
    if tag in ("fp_poly", "gr_poly"):
        pts = sexpr.child(node, "pts")
        points = [(float(entry[1]), float(entry[2])) for entry in sexpr.child_all(pts, "xy")]
        if not points:
            return []
        return [Poly(tuple(point(p) for p in points), closed=True, width=width, filled=filled or True)]
    if tag in ("fp_curve", "gr_curve"):
        pts = sexpr.child(node, "pts")
        points = [(float(entry[1]), float(entry[2])) for entry in sexpr.child_all(pts, "xy")]
        if not points:
            return []
        return [Poly(tuple(point(p) for p in points), closed=False, width=width)]
    return []


def _pad_polygon(shape: str, center: tuple[float, float], width: float, height: float, angle: float, ratio: float, node: list) -> Poly | None:
    if width <= 0 or height <= 0:
        return None
    if shape == "circle":
        return circle_poly(center[0], center[1], width / 2, 24)
    if shape in ("oval", "roundrect"):
        radius = min(width, height) / 2 if shape == "oval" else min(width, height) * ratio
        return rounded_rect(center[0], center[1], width, height, radius, angle)
    if shape == "trapezoid":
        delta = sexpr.floats(node, "rect_delta")
        dx = delta[0] / 2 if len(delta) > 0 else 0.0
        dy = delta[1] / 2 if len(delta) > 1 else 0.0
        points = (
            (-width / 2 - dx, -height / 2 + dy),
            (width / 2 + dx, -height / 2 + dy),
            (width / 2 - dx, height / 2 - dy),
            (-width / 2 + dx, height / 2 - dy),
        )
        rotated = [rotate(point, angle) for point in points]
        return Poly(tuple((center[0] + x, center[1] + y) for x, y in rotated), closed=True, filled=True)
    if shape == "custom":
        primitives = sexpr.child(node, "primitives")
        points: list[tuple[float, float]] = []
        if primitives is not None:
            for entry in primitives[1:]:
                if isinstance(entry, list) and entry and entry[0] in ("gr_poly", "gr_line", "gr_rect", "gr_circle"):
                    prims = _shape_prims(entry, 0.0, 0.0, 0.0)
                    for prim in prims:
                        if isinstance(prim, Poly):
                            points.extend(prim.points)
                        else:
                            points.extend([prim.a, prim.b])
        if points:
            rotated = [rotate(point, angle) for point in points]
            return Poly(tuple((center[0] + x, center[1] + y) for x, y in rotated), closed=True, filled=True)
        return rounded_rect(center[0], center[1], width, height, 0.0, angle)
    return rounded_rect(center[0], center[1], width, height, 0.0, angle)


def _arc_points(start: tuple[float, float], mid: tuple[float, float], end: tuple[float, float],
                steps: int | None = None, max_error: float = 0.001) -> list[tuple[float, float]]:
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
        sweep -= two_pi
    if steps is None:
        if radius <= max_error:
            steps = 8
        else:
            chord_step = 2 * math.acos(max(-1.0, min(1.0, 1 - max_error / radius)))
            steps = max(8, min(4096, int(math.ceil(abs(sweep) / chord_step))))
    return [
        (ux + radius * math.cos(start_angle + sweep * i / steps), uy + radius * math.sin(start_angle + sweep * i / steps))
        for i in range(steps + 1)
    ]


def _text_item(
    doc: str,
    uid: str,
    text: str,
    anchor: tuple[float, float],
    angle: float,
    effects: dict,
    layer: str,
    parent: str | None = None,
    hidden: bool = False,
    ref: str | None = None,
    meta: dict | None = None,
) -> Item:
    normalized = angle % 360.0
    if normalized in (180.0, 270.0):
        normalized -= 180.0
        effects["horizontal"], effects["vertical"] = (
            {"left": "right", "right": "left"}.get(effects["horizontal"], effects["horizontal"]),
            {"top": "bottom", "bottom": "top"}.get(effects["vertical"], effects["vertical"]),
        )
    thickness = max(effects["thickness"], effects["size"] / 5) if effects["bold"] else effects["thickness"]
    layout = layout_text(
        text,
        anchor,
        effects["size"],
        angle=normalized,
        horizontal=effects["horizontal"],
        vertical=effects["vertical"],
        thickness=thickness,
        bold=effects["bold"],
        italic=effects["italic"],
        justify_adjust=-thickness,
    )
    return Item(
        uid,
        "text",
        doc,
        layout.box,
        layer=layer,
        text=text,
        size=effects["size"],
        angle=normalized,
        parent=parent,
        hidden=hidden,
        ref=ref,
        meta={
            "anchor": [anchor[0], anchor[1]],
            "corners": layout.corners,
            "hjust": effects["horizontal"],
            "vjust": effects["vertical"],
            "thickness": thickness,
            "mirror": effects["mirror"],
            **(meta or {}),
        },
    )


def _outline_loops(segments: list[Seg], tolerance: float = 0.01) -> tuple[list[list[tuple[float, float]]], bool]:
    """Order unordered Edge.Cuts segments into closed loops."""
    def near(a, b):
        return math.hypot(a[0] - b[0], a[1] - b[1]) <= tolerance

    used = [False] * len(segments)
    loops: list[list[tuple[float, float]]] = []
    all_closed = True
    for index, segment in enumerate(segments):
        if used[index]:
            continue
        used[index] = True
        points = [segment.a, segment.b]
        current = segment.b
        closed = False
        while True:
            found = None
            for other_index, other in enumerate(segments):
                if used[other_index]:
                    continue
                if near(other.a, current):
                    found = (other_index, other.b)
                    break
                if near(other.b, current):
                    found = (other_index, other.a)
                    break
            if found is None:
                break
            other_index, nxt = found
            used[other_index] = True
            if near(nxt, points[0]):
                closed = True
                break
            points.append(nxt)
            current = nxt
        if closed and len(points) >= 3:
            loops.append(points)
        else:
            all_closed = False
    return loops, all_closed and bool(loops)


def _signed_area(points: list[tuple[float, float]]) -> float:
    area = 0.0
    for index, point in enumerate(points):
        nxt = points[(index + 1) % len(points)]
        area += point[0] * nxt[1] - nxt[0] * point[1]
    return area / 2.0


def _outline_roles(loops: list[list[tuple[float, float]]]) -> dict[int, str]:
    order = sorted(range(len(loops)), key=lambda index: abs(_signed_area(loops[index])), reverse=True)
    roles: dict[int, str] = {}
    outers: list[int] = []
    for index in order:
        if any(point_in_poly(loops[index][0], loops[outer]) for outer in outers):
            roles[index] = "hole"
        else:
            roles[index] = "outer"
            outers.append(index)
    return roles


def load(path) -> Scene:
    path = Path(path)
    if path.suffix == ".kicad_pro":
        from .project import resolve

        resolution = resolve(path)
        if resolution.board is None:
            raise FileNotFoundError(f"no board beside {path}")
        path = resolution.board
    return BoardLoader(path).load()
