"""KiCad stroke-font text layout.

The metrics in ``data/font_metrics.json`` were measured from KiCad's own font
engine.  Each glyph stores its advance and centreline ink extents at a 1 mm
text size, relative to the pen position and baseline.  A rendered box is the
union of the glyph boxes expanded by half the stroke width.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from typing import Iterable

from .geom import Box, Point, rotate

SCHEMATIC_THICKNESS = 0.1524
SCHEMATIC_BOLD_THICKNESS = 0.254
ITALIC_SHEAR = 0.125


@dataclass(frozen=True, slots=True)
class TextBox:
    box: Box
    corners: tuple[Point, ...]
    lines: tuple[Box, ...] = ()
    width: float = 0.0
    height: float = 0.0
    angle: float = 0.0
    baseline_offset: float = 0.0

    @property
    def center(self) -> Point:
        return self.box.center


@lru_cache(maxsize=1)
def metrics() -> dict:
    resource = resources.files("kicad_scene").joinpath("data/font_metrics.json")
    with resource.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def glyph(char: str, bold: bool = False) -> dict:
    table = metrics()["bold" if bold else "normal"]["glyphs"]
    entry = table.get(char)
    if entry is None:
        entry = table.get(char.upper())
    if entry is None:
        # Unknown glyphs are rare; use a conservative average advance.
        return {"adv": 0.9, "x0": 0.1, "x1": 0.8, "y0": -1.0, "y1": 0.0}
    return entry


def text_advance(text: str, size: float, bold: bool = False) -> float:
    return sum(glyph(char, bold)["adv"] for char in text) * size


def _line_box(
    line: str,
    pen_x: float,
    baseline_y: float,
    size: float,
    thickness: float,
    italic: bool,
    bold: bool = False,
) -> Box:
    half = thickness / 2
    boxes: list[Box] = []
    x = pen_x
    for char in line:
        entry = glyph(char, bold)
        advance = entry["adv"] * size
        if "x0" in entry:
            x0 = x + entry["x0"] * size - half
            x1 = x + entry["x1"] * size + half
            y0 = baseline_y + entry["y0"] * size - half
            y1 = baseline_y + entry["y1"] * size + half
            if italic:
                # Lean the glyph to the right: points above the baseline move
                # right, points below move left.
                shift0 = ITALIC_SHEAR * (baseline_y - y0)
                shift1 = ITALIC_SHEAR * (baseline_y - y1)
                corners = (
                    (x0 + ITALIC_SHEAR * (baseline_y - y0), y0),
                    (x1 + ITALIC_SHEAR * (baseline_y - y0), y0),
                    (x1 + ITALIC_SHEAR * (baseline_y - y1), y1),
                    (x0 + ITALIC_SHEAR * (baseline_y - y1), y1),
                )
                boxes.append(Box.from_points(corners))
            else:
                boxes.append(Box(x0, y0, x1, y1))
        x += advance
    if not boxes:
        return Box(pen_x, baseline_y, pen_x, baseline_y)
    box = boxes[0]
    for entry in boxes[1:]:
        box = box.union(entry)
    return box


def layout_text(
    text: str,
    anchor: Point,
    size: float,
    angle: float = 0.0,
    horizontal: str = "center",
    vertical: str = "center",
    thickness: float | None = None,
    bold: bool = False,
    italic: bool = False,
    multiline: bool = True,
    shift: tuple[float, float] = (0.0, 0.0),
    justify_adjust: float = 0.0,
) -> TextBox:
    """Lay out a KiCad text item and return its rotated ink box."""
    table = metrics()
    if thickness is None:
        thickness = SCHEMATIC_BOLD_THICKNESS if bold else SCHEMATIC_THICKNESS
    elif bold:
        thickness = max(thickness, size / 5)
    style = table["bold" if bold else "normal"]
    lines = text.split("\n") if multiline else [text]
    if not lines:
        lines = [""]
    pitch = style["line_pitch"] * size
    offsets = style["vjust_baseline"]
    first = offsets.get(vertical, offsets["center"]) * size
    count = len(lines)
    if vertical == "center":
        first -= (count - 1) * pitch / 2
    elif vertical == "bottom":
        first -= (count - 1) * pitch
    line_boxes: list[Box] = []
    local_boxes: list[Box] = []
    widths = [text_advance(line, size, bold) for line in lines]
    total_width = max(widths) if widths else 0.0
    for index, line in enumerate(lines):
        width = widths[index]
        justify_width = max(0.0, width - justify_adjust)
        if horizontal == "left":
            start = 0.0
        elif horizontal == "right":
            start = -justify_width
        else:
            start = -justify_width / 2
        baseline_y = first + index * pitch
        local = _line_box(line, start, baseline_y, size, thickness, italic, bold)
        local_boxes.append(local)
        line_boxes.append(local)

    local_box = local_boxes[0]
    for entry in local_boxes[1:]:
        local_box = local_box.union(entry)
    shift_x, shift_y = shift
    if angle:
        corners = tuple(
            (
                anchor[0] + rotate((point[0] + shift_x, point[1] + shift_y), angle)[0],
                anchor[1] + rotate((point[0] + shift_x, point[1] + shift_y), angle)[1],
            )
            for point in local_box.corners()
        )
    else:
        corners = tuple((anchor[0] + x + shift_x, anchor[1] + y + shift_y) for x, y in local_box.corners())
    box = Box.from_points(corners)
    return TextBox(
        box=box,
        corners=corners,
        lines=tuple(line_boxes),
        width=total_width,
        height=local_box.height,
        angle=angle,
        baseline_offset=first + shift_y,
    )
