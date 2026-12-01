"""Shared pin name and number placement.

KiCad draws the name inside the body and the number above (or beside) the
pin line.  Both use the pin's own font size and follow the pin direction.
"""

from __future__ import annotations

import math

from . import sexpr


def pin_text_layouts(
    pin: list,
    p0: tuple[float, float],
    p1: tuple[float, float],
    names_offset: float,
    names_hidden: bool,
    numbers_hidden: bool,
) -> list[dict]:
    dx = p1[0] - p0[0]
    dy = p1[1] - p0[1]
    length = math.hypot(dx, dy)
    if length < 1e-9:
        return []
    ux, uy = dx / length, dy / length
    out: list[dict] = []
    number = str(sexpr.value(pin, "number", ""))
    name = str(sexpr.value(pin, "name", ""))
    horizontal = abs(ux) >= abs(uy)
    angle = 0.0 if horizontal else 90.0
    if horizontal:
        hjust = "left" if ux >= 0 else "right"
    else:
        hjust = "left" if uy > 0 else "right"
    if name and not names_hidden:
        effects = _effects(sexpr.child(sexpr.child(pin, "name"), "effects"))
        effects["horizontal"] = hjust
        effects["vertical"] = "center"
        anchor = (p1[0] + ux * names_offset, p1[1] + uy * names_offset)
        out.append(
            {
                "kind": "pin_name",
                "text": name,
                "effects": effects,
                "anchor": anchor,
                "angle": angle,
                "pin": number,
                "field": "pin_name",
            }
        )
    if number and not numbers_hidden:
        effects = _effects(sexpr.child(sexpr.child(pin, "number"), "effects"))
        effects["horizontal"] = "center"
        effects["vertical"] = "center"
        size = effects["size"]
        gap = size * 0.95
        if horizontal:
            anchor = ((p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2 - gap)
        else:
            anchor = ((p0[0] + p1[0]) / 2 - gap, (p0[1] + p1[1]) / 2)
        out.append(
            {
                "kind": "pin_number",
                "text": number,
                "effects": effects,
                "anchor": anchor,
                "angle": angle,
                "pin": number,
                "field": "pin_number",
            }
        )
    return out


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
