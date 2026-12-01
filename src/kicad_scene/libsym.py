"""Symbol library definitions as scene items."""

from __future__ import annotations

import math
import re
from pathlib import Path

from . import sexpr
from .font import layout_text
from .geom import Box, Poly, Seg, circle_poly
from .pintext import pin_text_layouts
from .scene import Document, Item, Scene
from .sch import _arc_points, _effects, _symbol_shape, _text_item

_UNIT = re.compile(r"_(\d+)_(\d+)$")
_FIELD_ORDER = ("Reference", "Value", "Footprint", "Datasheet", "Description", "MPN", "LCSC")


def load(path) -> Scene:
    path = Path(path)
    scene = Scene(project=path.stem, root=str(path))
    doc = Document(name=path.stem, kind="symbols", path=str(path))
    tree = sexpr.parse_file(path)
    doc.meta["library"] = path.stem
    for node in sexpr.child_all(tree, "symbol"):
        if len(node) < 2 or not isinstance(node[1], str):
            continue
        try:
            doc.items.extend(_symbol(node, path.stem))
        except Exception as error:
            scene.errors.append(f"{node[1]}: {error}")
    scene.docs.append(doc)
    scene.meta["symbols"] = sum(1 for item in doc.items if item.kind == "symbol")
    return scene


def _symbol(node: list, library: str) -> list[Item]:
    name = str(node[1])
    items: list[Item] = []
    names_node = sexpr.child(node, "pin_names")
    numbers_node = sexpr.child(node, "pin_numbers")
    names_offset = float(sexpr.value(names_node, "offset", 0.508)) if names_node is not None else 0.508
    names_hidden = sexpr.flag(names_node, "hide") if names_node is not None else False
    numbers_hidden = sexpr.flag(numbers_node, "hide") if numbers_node is not None else False
    units = set()
    pins: list[list] = []
    graphics: list[tuple[list, bool, float]] = []
    for sub in sexpr.child_all(node, "symbol"):
        if len(sub) < 2:
            continue
        match = _UNIT.search(str(sub[1]))
        if not match:
            continue
        unit, style = int(match.group(1)), int(match.group(2))
        if unit:
            units.add(unit)
        if unit not in (0, 1) or style not in (0, 1):
            continue
        pins.extend(sexpr.child_all(sub, "pin"))
        for shape in ("polyline", "rectangle", "circle", "arc"):
            for shape_node in sexpr.child_all(sub, shape):
                geometry = _symbol_shape(shape_node)
                if geometry is not None:
                    graphics.append(geometry)

    boxes: list[Box] = []
    for points, closed, width in graphics:
        prim = Poly(tuple(points), closed=closed, width=width)
        boxes.append(prim.box)
        items.append(Item(f"{library}:{name}:g{len(items)}", "graphic", library, prim.box, layer="symbol", parent=name, prims=[prim], meta={"shape": "symbol"}))
    pin_boxes: list[Box] = []
    for index, pin in enumerate(pins):
        at = sexpr.floats(pin, "at")
        if len(at) < 2:
            continue
        x, y = at[0], at[1]
        direction = at[2] if len(at) > 2 else 0.0
        length = float(sexpr.value(pin, "length", 0.0))
        p0 = (x, -y)
        p1 = (x + length * math.cos(math.radians(direction)), -(y + length * math.sin(math.radians(direction))))
        prim = Seg(p0, p1, 0.1524)
        pin_boxes.append(prim.box)
        hidden = sexpr.flag(pin, "hide")
        items.append(
            Item(
                f"{library}:{name}:p{index}",
                "pin",
                library,
                prim.box,
                layer="symbol",
                pin=str(sexpr.value(pin, "number", "")),
                parent=name,
                hidden=hidden,
                prims=[prim],
                meta={
                    "endpoint": [p0[0], p0[1]],
                    "body_end": [p1[0], p1[1]],
                    "at": [x, y],
                    "length": length,
                    "name": str(sexpr.value(pin, "name", "")),
                    "type": pin[1] if len(pin) > 1 else "",
                },
            )
        )
        if not hidden:
            for entry in pin_text_layouts(pin, p0, p1, names_offset, names_hidden, numbers_hidden):
                anchor = entry["anchor"]
                items.append(
                    _text_item(
                        library,
                        entry["kind"],
                        f"{library}:{name}:p{index}:{entry['kind']}",
                        entry["text"],
                        (anchor[0], anchor[1], entry["angle"]),
                        entry["effects"],
                        mode="property",
                        parent=name,
                        meta={"pin": entry["pin"], "field": entry["field"]},
                    )
                )

    field_boxes: list[Box] = []
    for prop in sexpr.child_all(node, "property"):
        if len(prop) < 3:
            continue
        field = str(prop[1])
        value = str(prop[2])
        if field.startswith("ki_"):
            continue
        effects = _effects(sexpr.child(prop, "effects"))
        at = sexpr.floats(prop, "at")
        if len(at) < 2:
            continue
        angle = at[2] if len(at) > 2 else 0.0
        hidden = sexpr.flag(prop, "hide") or effects["hidden"]
        item = _text_item(
            library,
            "field",
            f"{library}:{name}:f:{field}",
            value,
            (at[0], -at[1], angle),
            effects,
            hidden=hidden,
            mode="property",
            parent=name,
            meta={"field": field},
        )
        items.append(item)
        if not hidden:
            field_boxes.append(item.box)

    all_boxes = boxes + pin_boxes + field_boxes
    if not all_boxes:
        all_boxes = [Box.around(0, 0, 0.5)]
    body = all_boxes[0]
    for entry in all_boxes[1:]:
        body = body.union(entry)
    items.append(
        Item(
            f"{library}:{name}",
            "symbol",
            library,
            body,
            layer="symbol",
            ref=_field_value(node, "Reference"),
            meta={
                "symbol": name,
                "value": _field_value(node, "Value"),
                "footprint": _field_value(node, "Footprint"),
                "datasheet": _field_value(node, "Datasheet"),
                "units": sorted(units) or [1],
                "pin_count": len(pins),
                "pin_names_hidden": names_hidden,
                "pin_numbers_hidden": numbers_hidden,
            },
        )
    )
    return items


def _field_value(node: list, name: str) -> str:
    for prop in sexpr.child_all(node, "property"):
        if len(prop) >= 3 and prop[1] == name:
            return str(prop[2])
    return ""


def add_preview(item: Item) -> str:
    """Small text sketch of a symbol for the review report."""
    if item.kind != "symbol":
        return ""
    parts = [f"symbol {item.meta.get('symbol', '')}", f"pins {item.meta.get('pin_count', 0)}", f"units {item.meta.get('units')}"]
    return "  ".join(parts)
