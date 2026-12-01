"""Region selection, text zoom and coarse layout maps."""

from __future__ import annotations

import math

from .geom import Box, Poly, Seg
from .scene import Item, Scene

_PRIORITY = {
    "edge": 9,
    "pad": 8,
    "via": 7,
    "track": 6,
    "silk": 5,
    "courtyard": 4,
    "text": 3,
    "symbol": 2,
    "footprint": 2,
    "wire": 2,
    "graphic": 1,
    "label": 3,
    "pin": 1,
}

_CHARS = {
    "edge": "E",
    "pad": "#",
    "via": "o",
    "track": "=",
    "silk": "+",
    "courtyard": ".",
    "text": "t",
    "symbol": "S",
    "footprint": "S",
    "wire": "-",
    "graphic": ":",
    "label": "L",
    "pin": ".",
}

_MAP_KINDS = {"edge", "pad", "via", "track", "silk", "text", "wire", "graphic", "label", "pin", "junction", "no_connect"}


def resolve_item(scene: Scene, spec: str, doc: str | None = None) -> Item:
    items = [item for item in scene.items if not doc or item.doc == doc]
    needle = spec.strip()
    if not needle:
        raise LookupError("empty item reference")
    if "." in needle:
        ref, pin = needle.rsplit(".", 1)
        matches = [item for item in items if (item.ref or "").lower() == ref.lower() and (item.pin or "") == pin]
        if not matches:
            matches = [
                item
                for item in items
                if (item.ref or "").lower() == ref.lower()
                and ((item.meta.get("field") or "") == pin or (item.text or "") == pin)
            ]
    else:
        matches = [item for item in items if (item.ref or "").lower() == needle.lower()]
        if not matches:
            matches = [item for item in items if item.uid.lower().startswith(needle.lower())]
        structural = [item for item in matches if item.kind in ("footprint", "symbol")]
        if structural:
            matches = structural
    if not matches:
        raise LookupError(f"no item matches {spec!r}")
    priority = {"pad": 0, "footprint": 1, "pin": 2, "symbol": 3, "text": 4, "field": 4}
    matches.sort(key=lambda item: (priority.get(item.kind, 9), item.uid))
    return matches[0]


def resolve_center(scene: Scene, near: str) -> tuple[float, float]:
    if "," in near:
        x, y = near.split(",", 1)
        return (float(x), float(y))
    needle = near.lower()
    best = None
    for item in scene.items:
        if item.ref and item.ref.lower() == needle:
            return item.box.center
        if item.uid.lower().startswith(needle):
            best = best or item
    if best is None:
        for item in scene.items:
            if item.text and item.text.lower() == needle:
                return item.box.center
    if best is None:
        raise SystemExit(f"no item matches {near!r}")
    return best.box.center


def area_around(center: tuple[float, float], radius: float) -> Box:
    return Box(center[0] - radius, center[1] - radius, center[0] + radius, center[1] + radius)


def parse_area(text: str | None, doc) -> Box | None:
    if text:
        values = [float(value) for value in text.split(",")]
        if len(values) == 4:
            return Box(values[0], values[1], values[0] + values[2], values[1] + values[3])
    return None


def zoom(scene: Scene, area: Box, doc_name: str | None = None, limit: int = 400) -> str:
    lines = [f"# window {_fmt(area.x0)},{_fmt(area.y0)} .. {_fmt(area.x1)},{_fmt(area.y1)}"]
    for doc in scene.docs:
        if doc_name and doc.name != doc_name:
            continue
        items = [item for item in doc.items if item.box.intersects(area) and not item.hidden and item.kind != "graphic" and not (item.text == "" and not item.prims)]
        if not items:
            continue
        items.sort(key=lambda item: (0 if item.kind in ("symbol", "footprint") else 1, round(item.box.y0, 1), round(item.box.x0, 1), item.kind))
        lines.append(f"## {doc.name} ({doc.kind}) {len(items)} items")
        for item in items[:limit]:
            lines.append(_describe(item, area))
        if len(items) > limit:
            lines.append(f"... {len(items) - limit} more")
    return "\n".join(lines)


def _describe(item: Item, area: Box) -> str:
    label = item.label()
    box = item.box
    relative = f"{box.x0 - area.x0:+.2f},{box.y0 - area.y0:+.2f} {box.width:.2f}x{box.height:.2f}"
    bits = [f"{item.kind:<10}", label]
    if item.text and item.kind not in ("text", "label", "hierarchical_label", "global_label", "sheetpin", "pin_name", "pin_number", "field"):
        bits.append(repr(item.text))
    if item.pin:
        bits.append(f"pin={item.pin}")
    if item.net:
        bits.append(f"net={item.net}")
    if item.layer:
        bits.append(item.layer)
    bits.append(f"@ {box.x0:.2f},{box.y0:.2f} {box.width:.2f}x{box.height:.2f}")
    if item.hidden:
        bits.append("hidden")
    return "  ".join(bits)


def ascii_map(scene: Scene, doc_name: str, area: Box | None = None, width: int = 96) -> str:
    doc = scene.doc(doc_name) if doc_name else scene.docs[0]
    if doc is None:
        raise SystemExit(f"no document named {doc_name}")
    if area is None:
        if doc.kind == "board" and doc.meta.get("outline"):
            area = Box(*doc.meta["outline"])
        elif doc.paper[0] > 0:
            area = Box(0, 0, doc.paper[0], doc.paper[1])
        else:
            area = doc.bbox()
    if area.width <= 0 or area.height <= 0:
        return "empty document"
    cell = area.width / max(10, width)
    height = max(6, min(60, int(area.height / cell / 2)))
    cell_y = area.height / height
    grid = [[" " for _ in range(width)] for _ in range(height)]
    priorities = [[-1 for _ in range(width)] for _ in range(height)]

    def put(x: int, y: int, char: str, priority: int) -> None:
        if 0 <= x < width and 0 <= y < height and priority >= priorities[y][x]:
            priorities[y][x] = priority
            grid[y][x] = char

    def line(points, char: str, priority: int) -> None:
        for first, second in zip(points, points[1:]):
            x0 = (first[0] - area.x0) / cell
            y0 = (first[1] - area.y0) / cell_y
            x1 = (second[0] - area.x0) / cell
            y1 = (second[1] - area.y0) / cell_y
            steps = int(max(abs(x1 - x0), abs(y1 - y0))) + 1
            for step in range(steps + 1):
                t = step / steps if steps else 0
                put(int(x0 + (x1 - x0) * t), int(y0 + (y1 - y0) * t), char, priority)

    def fill(box: Box, char: str, priority: int) -> None:
        x0 = max(0, int((box.x0 - area.x0) / cell))
        x1 = min(width - 1, int((box.x1 - area.x0) / cell))
        y0 = max(0, int((box.y0 - area.y0) / cell_y))
        y1 = min(height - 1, int((box.y1 - area.y0) / cell_y))
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                put(x, y, char, priority)

    for item in doc.items:
        if item.kind not in _MAP_KINDS or item.hidden:
            continue
        if item.kind == "text" and not (item.layer.startswith("F.Silk") or item.layer.startswith("B.Silk")):
            continue
        priority = _PRIORITY.get(item.kind, 0)
        char = _CHARS.get(item.kind, "*")
        if item.kind in ("edge", "silk", "courtyard", "graphic", "wire", "track"):
            for prim in item.prims:
                if isinstance(prim, Seg):
                    line([prim.a, prim.b], char, priority)
                elif isinstance(prim, Poly):
                    points = list(prim.points)
                    if prim.closed and points:
                        points.append(points[0])
                    line(points, char, priority)
            continue
        if item.kind in ("text", "label", "pin", "junction", "no_connect"):
            put(int((item.box.center[0] - area.x0) / cell), int((item.box.center[1] - area.y0) / cell_y), char, priority)
            continue
        fill(item.box, char, priority)

    header = f"# {doc.name}  {area.width:.1f} x {area.height:.1f} mm  cell {cell:.2f} x {cell_y:.2f} mm"
    legend = "# pad  = track  + silk  t text  S part  - wire  E edge  . courtyard"
    return "\n".join([header, legend, *("".join(row).rstrip() for row in grid)])


def _fmt(value: float) -> str:
    return f"{value:.2f}".rstrip("0").rstrip(".")
