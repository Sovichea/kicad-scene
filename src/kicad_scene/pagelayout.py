"""KiCad drawing-sheet layouts and the ``.kicad_wks`` converter.

The default KiCad worksheet uses a 10 mm page margin, a 12 mm inner frame,
and a 110 x 34 mm title block in the bottom-right corner.  The three tested
layouts are stored in ``data/page_layouts.json`` so scene JSON can carry the
reserved regions without requiring KiCad at analysis time.

The custom converter handles setup margins, rectangle, line, tbtext position,
repeat, incrx and incry. It records unknown tags in ``unsupported``. Bitmap,
polygon, image, full text styling and full worksheet rendering are not
implemented.
"""

from __future__ import annotations

import copy
import json
import math
from importlib import resources
from pathlib import Path

from . import sexpr

CONTRACT_SCHEMA = "kicad-page-layout-set/1"
SCHEMA = "kicad-page-layout/1"
MARGIN = 10.0
INNER_MARGIN = 12.0
TITLE_WIDTH = 110.0
TITLE_HEIGHT = 34.0
TITLE_INSET = 2.0
MAX_REPEAT = 1000
MAX_PAGE_MM = 10000.0
CORNERS = {"ltcorner", "lbcorner", "rtcorner", "rbcorner"}
UNSUPPORTED_WKS = ("bitmap", "polygon", "image")


def _box(x0: float, y0: float, x1: float, y1: float) -> list[float]:
    return [round(min(x0, x1), 3), round(min(y0, y1), 3), round(max(x0, x1), 3), round(max(y0, y1), 3)]


def _load_defaults() -> dict:
    resource = resources.files("kicad_scene").joinpath("data/page_layouts.json")
    with resource.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)
    if payload.get("schema") != CONTRACT_SCHEMA:
        raise ValueError(f"unsupported page-layout contract {payload.get('schema')!r}")
    layouts = payload.get("layouts")
    if not isinstance(layouts, dict) or not layouts:
        raise ValueError("page-layout contract has no layouts")
    for name, layout in layouts.items():
        if layout.get("schema") != SCHEMA or layout.get("paper") != name:
            raise ValueError(f"invalid page-layout entry {name!r}")
        if not all(key in layout for key in ("page", "frame", "content", "title_block")):
            raise ValueError(f"incomplete page-layout entry {name!r}")
    return layouts


DEFAULT_LAYOUTS = _load_defaults()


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


def _number(value, label: str) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{label} must be finite")
    return number


def _margins(tree: list) -> dict:
    setup = sexpr.child(tree, "setup")
    values = {"left": MARGIN, "right": MARGIN, "top": MARGIN, "bottom": MARGIN}
    if setup:
        for key, name in (("left", "left_margin"), ("right", "right_margin"), ("top", "top_margin"), ("bottom", "bottom_margin")):
            values[key] = _number(sexpr.value(setup, name, values[key]), name)
            if values[key] < 0:
                raise ValueError(f"{name} must not be negative")
    return values


def _corner(node: list, index: int = 3) -> str:
    return node[index] if len(node) > index and node[index] in CORNERS else "rbcorner"


def _point(local_x: float, local_y: float, corner: str, page: tuple[float, float], margins: dict) -> tuple[float, float]:
    width, height = page
    if not math.isfinite(local_x) or not math.isfinite(local_y):
        raise ValueError("worksheet coordinates must be finite")
    if corner == "ltcorner":
        return margins["left"] + local_x, margins["top"] + local_y
    if corner == "lbcorner":
        return margins["left"] + local_x, height - margins["bottom"] - local_y
    if corner == "rtcorner":
        return width - margins["right"] - local_x, margins["top"] + local_y
    return width - margins["right"] - local_x, height - margins["bottom"] - local_y


def _repeat(node: list) -> tuple[int, float, float]:
    raw = sexpr.value(node, "repeat", 1)
    try:
        count = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("repeat must be an integer") from exc
    if count < 1 or count > MAX_REPEAT:
        raise ValueError(f"repeat must be between 1 and {MAX_REPEAT}")
    incrx = _number(sexpr.value(node, "incrx", 0.0), "incrx")
    incry = _number(sexpr.value(node, "incry", 0.0), "incry")
    return count, incrx, incry


def _rect_boxes(node: list, page: tuple[float, float], margins: dict) -> list[list[float]]:
    start = sexpr.child(node, "start")
    end = sexpr.child(node, "end")
    if not start or not end:
        raise ValueError("rect requires start and end")
    start_xy = sexpr.floats(node, "start")[:2]
    end_xy = sexpr.floats(node, "end")[:2]
    if len(start_xy) < 2 or len(end_xy) < 2:
        raise ValueError("rect start and end require x and y")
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
        raise ValueError("line requires start and end")
    start_xy = sexpr.floats(node, "start")[:2]
    end_xy = sexpr.floats(node, "end")[:2]
    if len(start_xy) < 2 or len(end_xy) < 2:
        raise ValueError("line start and end require x and y")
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
    if not page or len(page) < 2:
        raise ValueError("worksheet page size is required")
    width = _number(page[0], "page width")
    height = _number(page[1], "page height")
    if width <= 0 or height <= 0 or width > MAX_PAGE_MM or height > MAX_PAGE_MM:
        raise ValueError(f"page size must be between 0 and {MAX_PAGE_MM:g} mm")
    margins = _margins(tree)
    if margins["left"] + margins["right"] >= width:
        raise ValueError("horizontal margins leave no drawing area")
    if margins["top"] + margins["bottom"] >= height:
        raise ValueError("vertical margins leave no drawing area")
    primitives = []
    rects = []
    unsupported = []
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
        elif tag not in ("setup",):
            unsupported.append(str(tag))
    frame = _box(margins["left"], margins["top"], width - margins["right"], height - margins["bottom"])
    title = next((box for box, role, _ in rects if role == "title"), None)
    if title is None:
        candidates = [
            box
            for box, role, _ in rects
            if not role
            and box != frame
            and box[0] > width / 2
            and box[1] > height / 2
            and box[2] - box[0] >= 30
            and box[3] - box[1] >= 10
        ]
        if candidates:
            candidates.sort(key=lambda box: (box[2] - box[0]) * (box[3] - box[1]), reverse=True)
            title = candidates[0]
    if title is None:
        title = _box(width - margins["right"] - TITLE_WIDTH, height - margins["bottom"] - TITLE_HEIGHT, width - margins["right"] - TITLE_INSET, height - margins["bottom"] - TITLE_INSET)
    inner = [box for box, role, _ in rects if not role and box != frame and box != title and _contains_box(frame, box)]
    if inner:
        inner.sort(key=lambda box: (box[2] - box[0]) * (box[3] - box[1]), reverse=True)
        content = inner[0]
    else:
        content = _box(margins["left"] + 2, margins["top"] + 2, width - margins["right"] - 2, height - margins["bottom"] - 2)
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
        "unsupported": sorted(set(unsupported)),
    }


def apply_to_scene(scene, path) -> None:
    """Replace every document layout with a converted custom worksheet."""
    for doc in scene.docs:
        if doc.paper and doc.paper[0] > 0 and doc.paper[1] > 0:
            doc.layout = parse_wks(path, doc.paper)
    scene.meta["page_layout"] = str(Path(path))


def layout_for_doc(doc) -> dict | None:
    return doc.layout or default_for_page(doc.paper)
