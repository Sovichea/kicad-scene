"""Deterministic spatial queries over a scene: nearest, distance and space."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from . import rules, select
from .geom import Box, Poly, Seg, closest_points_seg_seg, dist_seg_seg
from .scene import Item, Scene


@dataclass(frozen=True, slots=True)
class Neighbor:
    item: Item
    distance: float


@dataclass(frozen=True, slots=True)
class Candidate:
    x: float
    y: float
    width: float
    height: float
    clearance: float
    obstacles: tuple[tuple[Item, float], ...]


def _parent_chain(scene: Scene, item: Item):
    """Yield the item's ancestors, stopping on a missing or cyclic parent."""
    seen: set[str] = set()
    parent = item.parent
    while parent and parent not in seen:
        yield parent
        seen.add(parent)
        node = scene.item(parent)
        parent = node.parent if node is not None else None


def _related(scene: Scene, first: Item, second: Item, *, descendants: bool = True) -> bool:
    """True for the same object, and optionally for ancestor/descendant pairs.

    Identity deliberately comes from the scene graph, never from bounding-box
    containment: unrelated objects can overlap or sit inside a footprint box.
    Siblings are not related.
    """
    if first.uid == second.uid:
        return True
    if not descendants:
        return False
    return first.uid in _parent_chain(scene, second) or second.uid in _parent_chain(scene, first)


def _layer_match(item: Item, layers: set[str]) -> bool:
    if not layers:
        return True
    item_layers = {part.strip() for part in (item.layer or "").split(",") if part.strip()}
    if "*" in item_layers or "*.Cu" in item_layers:
        return True
    return bool(item_layers & layers)


def _filtered(scene: Scene, layers, kinds, nets, doc) -> list[Item]:
    layers = {layer for layer in layers if layer}
    kinds = {kind for kind in kinds if kind}
    nets = {net for net in nets if net}
    return [
        item
        for item in scene.items
        if (not doc or item.doc == doc)
        and _layer_match(item, layers)
        and (not kinds or item.kind in kinds)
        and (not nets or item.net in nets)
    ]


def nearest(
    scene: Scene,
    target: Item,
    *,
    limit: int = 5,
    layers: Iterable[str] = (),
    kinds: Iterable[str] = (),
    nets: Iterable[str] = (),
    doc: str | None = None,
    exclude_descendants: bool = True,
) -> list[Neighbor]:
    candidates = _filtered(scene, layers, kinds, nets, doc or target.doc)
    result: list[Neighbor] = []
    for item in candidates:
        if _related(scene, target, item, descendants=exclude_descendants) or item.hidden:
            continue
        distance = rules.distance_item_item(target, item)
        if math.isinf(distance):
            continue
        result.append(Neighbor(item, round(distance, 4)))
    result.sort(key=lambda entry: (entry.distance, entry.item.uid))
    return result[:limit]


def _closest_points(first: Item, second: Item) -> list[list[float]] | None:
    best = (float("inf"), None, None)
    for left in first.prims:
        left_segments = [left] if isinstance(left, Seg) else left.segments()
        for right in second.prims:
            right_segments = [right] if isinstance(right, Seg) else right.segments()
            for a in left_segments:
                for b in right_segments:
                    distance = dist_seg_seg(a, b)
                    if distance < best[0]:
                        point_a, point_b = closest_points_seg_seg(a, b)
                        best = (distance, point_a, point_b)
    if best[1] is None:
        if not first.box.intersects(second.box):
            dx = max(first.box.x0 - second.box.x1, second.box.x0 - first.box.x1, 0.0)
            dy = max(first.box.y0 - second.box.y1, second.box.y0 - first.box.y1, 0.0)
            ax = min(max(second.box.x0, first.box.x0), first.box.x1)
            ay = min(max(second.box.y0, first.box.y0), first.box.y1)
            bx = min(max(first.box.x0, second.box.x0), second.box.x1)
            by = min(max(first.box.y0, second.box.y0), second.box.y1)
            return [[round(ax, 4), round(ay, 4)], [round(bx, 4), round(by, 4)]]
        return None
    return [[round(best[1][0], 4), round(best[1][1], 4)], [round(best[2][0], 4), round(best[2][1], 4)]]


def measure(first: Item, second: Item) -> dict:
    distance = rules.distance_item_item(first, second)
    points = _closest_points(first, second)
    if math.isinf(distance):
        method = "bounding box; no shape geometry"
        approximate = True
    elif first.kind == "pad" and second.kind == "pad":
        method = "pad polygon edge distance"
        approximate = False
    elif {first.kind, second.kind} & {"track", "via", "pad"}:
        method = "shape edge distance with track/via width"
        approximate = False
    elif first.prims and second.prims:
        method = "shape edge distance"
        approximate = False
    else:
        method = "bounding box (shape unavailable)"
        approximate = True
    return {
        "from": first.label(),
        "to": second.label(),
        "distance": None if math.isinf(distance) else round(distance, 4),
        "unit": "mm",
        "method": method,
        "approximate": approximate,
        "closest_points": points,
        "from_uid": first.uid,
        "to_uid": second.uid,
    }


def _candidate_item(doc, x: float, y: float, width: float, height: float, layer: str, kind: str) -> Item:
    points = (
        (x - width / 2, y - height / 2),
        (x + width / 2, y - height / 2),
        (x + width / 2, y + height / 2),
        (x - width / 2, y + height / 2),
    )
    poly = Poly(points, closed=True)
    return Item("candidate", kind, doc.name, poly.box, layer=layer, prims=[poly], meta={"size": [width, height]})


def _exclusion_set(scene: Scene, uids: Iterable[str]) -> set[str]:
    """Exclude the named objects and everything below them in the scene graph."""
    excluded = set(uids)
    changed = True
    while changed:
        changed = False
        for item in scene.items:
            if item.parent in excluded and item.uid not in excluded:
                excluded.add(item.uid)
                changed = True
    return excluded


def _obstacles(doc, layer: str, exclude_uids: Iterable[str] = ()) -> list[Item]:
    silk = layer.startswith("F.Silk") or layer.startswith("B.Silk")
    if silk:
        kinds = {"text", "silk", "pad", "edge", "keepout"}
    else:
        kinds = {"pad", "track", "via", "courtyard", "edge", "keepout"}
    excluded = set(exclude_uids)
    out = []
    for item in doc.items:
        if item.kind not in kinds or item.hidden or item.uid in excluded:
            continue
        if item.kind in ("silk", "text") and item.layer != layer:
            continue
        if item.kind == "pad" and silk and layer.startswith("B.") and "B.Cu" not in item.layer:
            continue
        if item.kind == "pad" and silk and layer.startswith("F.") and "F.Cu" not in item.layer:
            continue
        out.append(item)
    return out


def space(
    scene: Scene,
    target: Item,
    *,
    radius: float = 10.0,
    width: float = 3.0,
    height: float = 2.0,
    layer: str = "F.SilkS",
    limit: int = 5,
    step: float = 0.5,
    clearance: float = 0.2,
    edge_clearance: float = 0.2,
    exclude_uids: Iterable[str] = (),
) -> tuple[list[Candidate], int]:
    if width <= 0 or height <= 0 or radius <= 0:
        return [], 0
    doc = scene.doc(target.doc)
    if doc is None or not doc.meta.get("outline"):
        return [], 0
    cx, cy = target.box.center
    area = Box(cx - radius, cy - radius, cx + radius, cy + radius)
    if doc.meta.get("outline"):
        area = Box(
            max(area.x0, doc.meta["outline"][0]),
            max(area.y0, doc.meta["outline"][1]),
            min(area.x1, doc.meta["outline"][2]),
            min(area.y1, doc.meta["outline"][3]),
        )
    step = max(0.1, step)
    if (area.width / step) > 160:
        step = area.width / 160
    if (area.height / step) > 160:
        step = max(step, area.height / 160)
    xs = []
    x = area.x0 + step / 2
    while x <= area.x1 - step / 2 + 1e-9:
        xs.append(round(x, 5))
        x += step
    ys = []
    y = area.y0 + step / 2
    while y <= area.y1 - step / 2 + 1e-9:
        ys.append(round(y, 5))
        y += step

    excluded = _exclusion_set(scene, exclude_uids)
    obstacles = _obstacles(doc, layer, excluded)
    obstacle_grid = rules.Grid(obstacles, cell=2.0)
    candidate_kind = "text" if layer.startswith(("F.Silk", "B.Silk")) else "pad"
    checked = 0
    found: list[Candidate] = []
    for y in ys:
        for x in xs:
            checked += 1
            candidate = _candidate_item(doc, x, y, width, height, layer, candidate_kind)
            if rules.item_outside_outline(candidate, doc):
                continue
            if target.uid not in excluded and rules.distance_item_item(candidate, target) < clearance - 1e-6:
                continue
            near = obstacle_grid.query(candidate.box, max(clearance, edge_clearance) + 0.01)
            invalid = False
            for obstacle in near:
                distance = rules.distance_item_item(candidate, obstacle)
                if math.isinf(distance):
                    continue
                if distance < clearance - 1e-6:
                    invalid = True
                    break
                if obstacle.kind == "edge" and distance < edge_clearance - 1e-6:
                    invalid = True
                    break
            if invalid:
                continue
            nearest_obstacles: list[tuple[Item, float]] = []
            minimum = float("inf")
            for obstacle in obstacle_grid.query(candidate.box, 3.0):
                distance = rules.distance_item_item(candidate, obstacle)
                if math.isinf(distance):
                    continue
                nearest_obstacles.append((obstacle, distance))
                minimum = min(minimum, distance)
            if minimum < clearance - 1e-6:
                continue
            if minimum < edge_clearance - 1e-6 and any(item.kind == "edge" for item, _ in nearest_obstacles):
                continue
            nearest_obstacles.sort(key=lambda entry: (entry[1], entry[0].uid))
            found.append(
                Candidate(
                    x=x,
                    y=y,
                    width=width,
                    height=height,
                    clearance=round(0.0 if math.isinf(minimum) else minimum, 4),
                    obstacles=tuple(nearest_obstacles[:3]),
                )
            )
    found.sort(key=lambda candidate: (round(math.hypot(candidate.x - cx, candidate.y - cy), 3), -candidate.clearance, candidate.y, candidate.x))
    return found[:limit], checked


def nearest_text(target: Item, neighbors: list[Neighbor]) -> str:
    lines = [f"nearest {target.label()}  {len(neighbors)} results"]
    for entry in neighbors:
        lines.append(f"{entry.distance:.3f} mm  {entry.item.kind:<10} {entry.item.label():<24} {entry.item.layer}")
    lines.append("method: shape edge distance")
    return "\n".join(lines)


def distance_text(result: dict) -> str:
    distance = "infinity" if result["distance"] is None else f"{result['distance']:.3f} mm"
    lines = [
        f"distance {result['from']} -> {result['to']}",
        distance,
        f"method: {result['method']}",
    ]
    if result["closest_points"] is None:
        lines.append("closest points: not reported")
    else:
        first, second = result["closest_points"]
        lines.append(f"closest points: ({first[0]:.3f},{first[1]:.3f}) / ({second[0]:.3f},{second[1]:.3f})")
    if result["approximate"]:
        lines.append("approximate: yes")
    return "\n".join(lines)


def space_text(target: Item, candidates: list[Candidate], checked: int, width: float, height: float, layer: str) -> str:
    lines = [f"space near {target.label()}  {width:g}x{height:g} mm  {layer}", f"valid {len(candidates)} of {checked} candidates"]
    for candidate in candidates:
        obstacles = ", ".join(f"{item.label()} {distance:.2f}" for item, distance in candidate.obstacles)
        lines.append(
            f"{candidate.x:.2f},{candidate.y:.2f}  clearance {candidate.clearance:.2f} mm"
            + (f"  near {obstacles}" if obstacles else "")
        )
    if not candidates:
        lines.append("no valid candidates")
    return "\n".join(lines)
