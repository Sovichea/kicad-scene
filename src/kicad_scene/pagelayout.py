"""KiCad drawing-sheet layouts and the ``.kicad_wks`` converter.

The default KiCad worksheet uses a 10 mm page margin, a 12 mm inner frame,
and a 110 x 34 mm title block in the bottom-right corner.  The three tested
layouts are stored as plain data so scene JSON can carry the reserved regions
without requiring KiCad at analysis time.
"""

from __future__ import annotations

import copy
from pathlib import Path

from . import sexpr

SCHEMA = "kicad-page-layout/1"
MARGIN = 10.0
INNER_MARGIN = 12.0
TITLE_WIDTH = 110.0
TITLE_HEIGHT = 34.0
TITLE_INSET = 2.0
CORNERS = {"ltcorner", "lbcorner", "rtcorner", "rbcorner"}


def _box(x0: float, y0: float, x1: float, y1: float) -> list[float]:
    return [round(min(x0, x1), 3), round(min(y0, y1), 3), round(max(x0, x1), 3), round(max(y0, y1), 3)]


def _default(name: str, width: float, height: float) -> dict:
    return {
        "schema": SCHEMA,
        "paper": name,
        "page": [width, height],
        "margins": {"left": MARGIN, "right": MARGIN, "top": MARGIN, "bottom": MARGIN},
        "frame": _box(MARGIN, MARGIN, width - MARGIN, height - MARGIN),
        "content": _box(INNER_MARGIN, INNER_MARGIN, width - INNER_MARGIN, height - INNER_MARGIN),
        "title_block": _box(width - MARGIN - TITLE_WIDTH, height - MARGIN - TITLE_HEIGHT, width - MARGIN - TITLE_INSET, height - MARGIN - TITLE_INSET),
        "source": "default",
        "primitives": [
            {"kind": "rect", "role": "frame", "box": _box(MARGIN, MARGIN, width - MARGIN, height - MARGIN)},
            {"kind": "rect", "role": "frame", "box": _box(INNER_MARGIN, INNER_MARGIN, width - INNER_MARGIN, height - INNER_MARGIN)},
            {"kind": "rect", "role": "title", "box": _box(width - MARGIN - TITLE_WIDTH, height - MARGIN - TITLE_HEIGHT, width - MARGIN - TITLE_INSET, height - MARGIN - TITLE_INSET)},
        ],
    }


DEFAULT_LAYOUTS = {
    "A4": _default("A4", 297.0, 210.0),
    "A3": _default("A3", 420.0, 297.0),
    "A2": _default("A2", 594.0, 420.0),
}


def default_layout(name: str) -> dict:
    key = str(name).upper()
    if key not in DEFAULT_LAYOUTS:
        raise ValueError(f"no stored page layout for {name!r}; expected one of {', '.join(sorted(DEFAULT_LAYOUTS))}")
    return copy.deepcopy(DEFAULT_LAYOUTS[key])


def default_for_page(page: tuple[float, float] | list[float]) -> dict | None:
    if not page or len(page) < 2:
        return None
    try:
        width, height = float(page[0]), float(page[1])
    except (TypeError, ValueError):
        return None
    if width <= 0 or height <= 0:
        return None
    for name, layout in DEFAULT_LAYOUTS.items():
        if abs(layout["page"][0] - width) < 0.5 and abs(layout["page"][1] - height) < 0.5:
            return copy.deepcopy(layout)
    return None


def _margins(tree: list) -> dict:
    setup = sexpr.child(tree, "setup")
    values = {"left": MARGIN, "right": MARGIN, "top": MARGIN, "bottom": MARGIN}
    if setup:
        for key, name in (("left", "left_margin"), ("right", "right_margin"), ("top", "top_margin"), ("bottom", "bottom_margin")):
            try:
                values[key] = float(sexpr.value(setup, name, values[key]))
            except (TypeError, ValueError):
                pass
    return values


def _corner(node: list, index: int = 3) -> str:
    return node[index] if len(node) > index and node[index] in CORNERS else "rbcorner"


def _point(local_x: float, local_y: float, corner: str, page: tuple[float, float], margins: dict) -> tuple[float, float]:
    width, height = page
    if corner == "ltcorner":
        return margins["left"] + local_x, margins["top"] + local_y
    if corner == "lbcorner":
        return margins["left"] + local_x, height - margins["bottom"] - local_y
    if corner == "rtcorner":
        return width - margins["right"] - local_x, margins["top"] + local_y
    return width - margins["right"] - local_x, height - margins["bottom"] - local_y


def _repeat(node: list) -> tuple[int, float, float]:
    try:
        count = max(1, int(sexpr.value(node, "repeat", 1)))
    except (TypeError, ValueError):
        count = 1
    try:
        incrx = float(sexpr.value(node, "incrx", 0.0))
    except (TypeError, ValueError):
        incrx = 0.0
    try:
        incry = float(sexpr.value(node, "incry", 0.0))
    except (TypeError, ValueError):
        incry = 0.0
    return count, incrx, incry


def _rect_boxes(node: list, page: tuple[float, float], margins: dict) -> list[list[float]]:
    start = sexpr.child(node, "start")
    end = sexpr.child(node, "end")
    if not start or not end:
        return []
    start_xy = sexpr.floats(node, "start")[:2]
    end_xy = sexpr.floats(node, "end")[:2]
    if len(start_xy) < 2 or len(end_xy) < 2:
        return []
    start_corner, end_corner = _corner(start), _corner(end)
    count, incrx, incry = _repeat(node)
    boxes = []
    for index in range(count):
        ax, ay = start_xy[0] + index * incrx, start_xy[1] + index * incry
        bx, by = end_xy[0] + index * incrx, end_xy[1] + index * incry
        x0, y0 = _point(ax, ay, start_corner, page, margins)
        x1, y1 = _point(bx, by, end_corner, page, margins)
        boxes.append(_box(x0, y0, x1, y1))
    return boxes


def _line_segments(node: list, page: tuple[float, float], margins: dict) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    start = sexpr.child(node, "start")
    end = sexpr.child(node, "end")
    if not start or not end:
        return []
    start_xy = sexpr.floats(node, "start")[:2]
    end_xy = sexpr.floats(node, "end")[:2]
    if len(start_xy) < 2 or len(end_xy) < 2:
        return []
    start_corner, end_corner = _corner(start), _corner(end)
    count, incrx, incry = _repeat(node)
    segments = []
    for index in range(count):
        ax, ay = start_xy[0] + index * incrx, start_xy[1] + index * incry
        bx, by = end_xy[0] + index * incrx, end_xy[1] + index * incry
        segments.append((_point(ax, ay, start_corner, page, margins), _point(bx, by, end_corner, page, margins)))
    return segments


def _comment(node: list) -> str:
    return str(sexpr.value(node, "comment", "") or "")


def _contains_box(outer: list[float], inner: list[float]) -> bool:
    return outer[0] <= inner[0] and outer[1] <= inner[1] and outer[2] >= inner[2] and outer[3] >= inner[3]


def parse_wks(path, page: tuple[float, float] | list[float], paper: str = "custom") -> dict:
    tree = sexpr.parse_file(path)
    if sexpr.tag(tree) != "page_layout":
        raise ValueError(f"{path}: expected a page_layout drawing sheet")
    width, height = float(page[0]), float(page[1])
    margins = _margins(tree)
    primitives = []
    rects = []
    for node in tree[1:]:
        tag = sexpr.tag(node)
        if tag == "rect":
            for box in _rect_boxes(node, (width, height), margins):
                comment = _comment(node)
                role = "title" if "title" in comment.lower() else ""
                primitives.append({"kind": "rect", "role": role, "box": box, "comment": comment})
                rects.append((box, role, comment))
        elif tag == "line":
            for a, b in _line_segments(node, (width, height), margins):
                primitives.append({"kind": "line", "role": "", "a": [round(a[0], 3), round(a[1], 3)], "b": [round(b[0], 3), round(b[1], 3)]})
        elif tag == "tbtext":
            text = str(node[1]) if len(node) > 1 else ""
            pos = sexpr.child(node, "pos")
            if pos:
                xy = sexpr.floats(node, "pos")[:2]
                if len(xy) == 2:
                    x, y = _point(xy[0], xy[1], _corner(pos), (width, height), margins)
                    primitives.append({"kind": "text", "role": "", "at": [round(x, 3), round(y, 3)], "text": text})
    frame = _box(margins["left"], margins["top"], width - margins["right"], height - margins["bottom"])
    frames = [box for box, role, _ in rects if not role and _contains_box(frame, box) and abs(box[0] - margins["left"]) < 0.01 and abs(box[1] - margins["top"]) < 0.01]
    if frames:
        frames.sort(key=lambda box: (box[2] - box[0]) * (box[3] - box[1]), reverse=True)
        content = frames[1] if len(frames) > 1 else _box(margins["left"] + 2, margins["top"] + 2, width - margins["right"] - 2, height - margins["bottom"] - 2)
    else:
        content = _box(margins["left"] + 2, margins["top"] + 2, width - margins["right"] - 2, height - margins["bottom"] - 2)
    title = next((box for box, role, _ in rects if role == "title"), None)
    if title is None:
        candidates = [box for box, role, _ in rects if not role and box[0] > width / 2 and box[1] > height / 2 and box[2] - box[0] >= 30 and box[3] - box[1] >= 10]
        if candidates:
            candidates.sort(key=lambda box: (box[2] - box[0]) * (box[3] - box[1]), reverse=True)
            title = candidates[0]
    if title is None:
        title = _box(width - margins["right"] - TITLE_WIDTH, height - margins["bottom"] - TITLE_HEIGHT, width - margins["right"] - TITLE_INSET, height - margins["bottom"] - TITLE_INSET)
    return {
        "schema": SCHEMA,
        "paper": paper,
        "page": [width, height],
        "margins": margins,
        "frame": frame,
        "content": content,
        "title_block": title,
        "source": str(Path(path)),
        "primitives": primitives,
    }


def apply_to_scene(scene, path) -> None:
    """Replace every document layout with a converted custom worksheet."""
    for doc in scene.docs:
        if doc.paper and doc.paper[0] > 0 and doc.paper[1] > 0:
            doc.layout = parse_wks(path, doc.paper)
    scene.meta["page_layout"] = str(Path(path))


def layout_for_doc(doc) -> dict | None:
    return doc.layout or default_for_page(doc.paper)
