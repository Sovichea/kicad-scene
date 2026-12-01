"""Planar geometry primitives used by every front end.

All coordinates are millimetres in KiCad screen space: x grows right, y grows
down.  Shapes are deliberately simple so distances stay exact and quick.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable, Sequence

Point = tuple[float, float]

EPS = 1e-9


@dataclass(frozen=True, slots=True)
class Box:
    x0: float
    y0: float
    x1: float
    y1: float

    @classmethod
    def from_points(cls, points: Iterable[Point]) -> "Box":
        xs, ys = zip(*points)
        return cls(min(xs), min(ys), max(xs), max(ys))

    @classmethod
    def around(cls, x: float, y: float, radius: float = 0.0) -> "Box":
        return cls(x - radius, y - radius, x + radius, y + radius)

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    @property
    def center(self) -> Point:
        return ((self.x0 + self.x1) / 2, (self.y0 + self.y1) / 2)

    @property
    def area(self) -> float:
        return max(0.0, self.width) * max(0.0, self.height)

    def expand(self, margin: float) -> "Box":
        return Box(self.x0 - margin, self.y0 - margin, self.x1 + margin, self.y1 + margin)

    def union(self, other: "Box") -> "Box":
        return Box(
            min(self.x0, other.x0),
            min(self.y0, other.y0),
            max(self.x1, other.x1),
            max(self.y1, other.y1),
        )

    def intersects(self, other: "Box", margin: float = 0.0) -> bool:
        return not (
            self.x1 + margin <= other.x0
            or other.x1 + margin <= self.x0
            or self.y1 + margin <= other.y0
            or other.y1 + margin <= self.y0
        )

    def overlap(self, other: "Box") -> tuple[float, float, float]:
        """Return (dx, dy, area) of the intersection."""
        dx = min(self.x1, other.x1) - max(self.x0, other.x0)
        dy = min(self.y1, other.y1) - max(self.y0, other.y0)
        if dx <= 0 or dy <= 0:
            return (0.0, 0.0, 0.0)
        return (dx, dy, dx * dy)

    def contains(self, other: "Box") -> bool:
        return (
            self.x0 <= other.x0 + EPS
            and self.y0 <= other.y0 + EPS
            and self.x1 >= other.x1 - EPS
            and self.y1 >= other.y1 - EPS
        )

    def contains_point(self, point: Point) -> bool:
        return (
            self.x0 - EPS <= point[0] <= self.x1 + EPS
            and self.y0 - EPS <= point[1] <= self.y1 + EPS
        )

    def corners(self) -> tuple[Point, Point, Point, Point]:
        return (
            (self.x0, self.y0),
            (self.x1, self.y0),
            (self.x1, self.y1),
            (self.x0, self.y1),
        )

    def rounded(self, digits: int = 3) -> tuple[float, ...]:
        return tuple(round(v, digits) for v in (self.x0, self.y0, self.x1, self.y1))


@dataclass(frozen=True, slots=True)
class Seg:
    a: Point
    b: Point
    width: float = 0.0

    @property
    def box(self) -> Box:
        return Box.from_points((self.a, self.b)).expand(self.width / 2)

    @property
    def length(self) -> float:
        return math.dist(self.a, self.b)

    def direction(self) -> Point:
        dx = self.b[0] - self.a[0]
        dy = self.b[1] - self.a[1]
        length = math.hypot(dx, dy)
        if length < EPS:
            return (0.0, 0.0)
        return (dx / length, dy / length)


@dataclass(frozen=True, slots=True)
class Poly:
    points: tuple[Point, ...]
    closed: bool = True
    width: float = 0.0
    filled: bool = False

    @property
    def box(self) -> Box:
        return Box.from_points(self.points).expand(self.width / 2)

    def segments(self) -> list[Seg]:
        if len(self.points) < 2:
            return []
        segs = [Seg(self.points[i], self.points[i + 1], self.width) for i in range(len(self.points) - 1)]
        if self.closed:
            segs.append(Seg(self.points[-1], self.points[0], self.width))
        return segs


def rotate(point: Point, angle_deg: float) -> Point:
    """KiCad screen-space rotation (positive angle turns counter-clockwise)."""
    if not angle_deg:
        return point
    rad = math.radians(angle_deg)
    cos, sin = math.cos(rad), math.sin(rad)
    x, y = point
    return (x * cos + y * sin, -x * sin + y * cos)


def transform_point(point: Point, origin: Point, angle_deg: float, mirror: str | None = None) -> Point:
    x, y = point
    if mirror == "x":
        y = -y
    elif mirror == "y":
        x = -x
    x, y = rotate((x, y), angle_deg)
    return (origin[0] + x, origin[1] + y)


def dist_point_seg(point: Point, seg: Seg) -> float:
    px, py = point
    ax, ay = seg.a
    bx, by = seg.b
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq < EPS:
        return math.hypot(px - ax, py - ay)
    t = ((px - ax) * dx + (py - ay) * dy) / length_sq
    t = max(0.0, min(1.0, t))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _orientation(a: Point, b: Point, c: Point) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


def _on_segment(a: Point, b: Point, p: Point) -> bool:
    return (
        min(a[0], b[0]) - EPS <= p[0] <= max(a[0], b[0]) + EPS
        and min(a[1], b[1]) - EPS <= p[1] <= max(a[1], b[1]) + EPS
    )


def segs_intersect(first: Seg, second: Seg) -> bool:
    p1, q1 = first.a, first.b
    p2, q2 = second.a, second.b
    o1 = _orientation(p1, q1, p2)
    o2 = _orientation(p1, q1, q2)
    o3 = _orientation(p2, q2, p1)
    o4 = _orientation(p2, q2, q1)
    if (o1 > EPS) != (o2 > EPS) and (o3 > EPS) != (o4 > EPS) and abs(o1) > EPS and abs(o2) > EPS and abs(o3) > EPS and abs(o4) > EPS:
        return True
    if abs(o1) <= EPS and _on_segment(p1, q1, p2):
        return True
    if abs(o2) <= EPS and _on_segment(p1, q1, q2):
        return True
    if abs(o3) <= EPS and _on_segment(p2, q2, p1):
        return True
    if abs(o4) <= EPS and _on_segment(p2, q2, q1):
        return True
    return False


def dist_seg_seg(first: Seg, second: Seg) -> float:
    if segs_intersect(first, second):
        return 0.0
    return min(
        dist_point_seg(first.a, second),
        dist_point_seg(first.b, second),
        dist_point_seg(second.a, first),
        dist_point_seg(second.b, first),
    )


def _closest_on_seg(point: Point, seg: Seg) -> Point:
    ax, ay = seg.a
    bx, by = seg.b
    dx, dy = bx - ax, by - ay
    length_sq = dx * dx + dy * dy
    if length_sq < EPS:
        return seg.a
    t = ((point[0] - ax) * dx + (point[1] - ay) * dy) / length_sq
    t = max(0.0, min(1.0, t))
    return (ax + t * dx, ay + t * dy)


def closest_points_seg_seg(first: Seg, second: Seg) -> tuple[Point, Point]:
    intersection = seg_intersection_point(first, second)
    if intersection is not None:
        return (intersection, intersection)
    candidates = []
    for point in (first.a, first.b):
        other = _closest_on_seg(point, second)
        candidates.append((math.dist(point, other), point, other))
    for point in (second.a, second.b):
        other = _closest_on_seg(point, first)
        candidates.append((math.dist(point, other), other, point))
    _, left, right = min(candidates, key=lambda entry: entry[0])
    return (left, right)


def seg_intersection_point(first: Seg, second: Seg) -> Point | None:
    """Intersection of two segments, or None when parallel/non-crossing."""
    x1, y1 = first.a
    x2, y2 = first.b
    x3, y3 = second.a
    x4, y4 = second.b
    denom = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(denom) < EPS:
        return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / denom
    u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / denom
    if -EPS <= t <= 1 + EPS and -EPS <= u <= 1 + EPS:
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))
    return None


def dist_point_poly(point: Point, poly: Poly) -> float:
    if poly.filled and point_in_poly(point, poly.points):
        return 0.0
    segs = poly.segments()
    if not segs:
        return float("inf")
    return min(dist_point_seg(point, seg) for seg in segs)


def dist_seg_poly(seg: Seg, poly: Poly) -> float:
    if poly.filled and (point_in_poly(seg.a, poly.points) or point_in_poly(seg.b, poly.points)):
        return 0.0
    segs = poly.segments()
    if not segs:
        return float("inf")
    return min(dist_seg_seg(seg, edge) for edge in segs)


def dist_poly_poly(first: Poly, second: Poly) -> float:
    if first.filled and any(point_in_poly(p, first.points) for p in second.points):
        return 0.0
    if second.filled and any(point_in_poly(p, second.points) for p in first.points):
        return 0.0
    segs_a = first.segments()
    segs_b = second.segments()
    if not segs_a or not segs_b:
        return float("inf")
    return min(dist_seg_seg(a, b) for a in segs_a for b in segs_b)


def dist_box_seg(box: Box, seg: Seg) -> float:
    if box.contains_point(seg.a) or box.contains_point(seg.b):
        return 0.0
    for corner in box.corners():
        if dist_point_seg(corner, seg) < EPS:
            return 0.0
    if segs_intersect(seg, Seg((box.x0, box.y0), (box.x1, box.y0))):
        return 0.0
    if segs_intersect(seg, Seg((box.x1, box.y0), (box.x1, box.y1))):
        return 0.0
    if segs_intersect(seg, Seg((box.x1, box.y1), (box.x0, box.y1))):
        return 0.0
    if segs_intersect(seg, Seg((box.x0, box.y1), (box.x0, box.y0))):
        return 0.0
    return min(dist_point_seg(corner, seg) for corner in box.corners())


def box_gap(first: Box, second: Box) -> float:
    """Euclidean gap between two axis-aligned boxes; zero when they touch."""
    dx = max(0.0, max(first.x0, second.x0) - min(first.x1, second.x1))
    dy = max(0.0, max(first.y0, second.y0) - min(first.y1, second.y1))
    return math.hypot(dx, dy)


def point_in_poly(point: Point, points: Sequence[Point]) -> bool:
    x, y = point
    inside = False
    count = len(points)
    if count < 3:
        return False
    for index in range(count):
        x1, y1 = points[index]
        x2, y2 = points[(index + 1) % count]
        if (y1 > y) != (y2 > y):
            xin = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < xin:
                inside = not inside
    return inside


def poly_area(points: Sequence[Point]) -> float:
    total = 0.0
    for index, (x1, y1) in enumerate(points):
        x2, y2 = points[(index + 1) % len(points)]
        total += x1 * y2 - x2 * y1
    return abs(total) / 2


def rounded_rect(cx: float, cy: float, width: float, height: float, radius: float = 0.0, angle: float = 0.0, segments: int = 8) -> Poly:
    """Rounded rectangle centred at (cx, cy), rotated in screen space."""
    hw, hh = width / 2, height / 2
    radius = max(0.0, min(radius, hw, hh))
    if radius < EPS:
        points = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    else:
        points = []
        corners = [
            (hw - radius, -hh + radius, -90.0),
            (hw - radius, hh - radius, 0.0),
            (-hw + radius, hh - radius, 90.0),
            (-hw + radius, -hh + radius, 180.0),
        ]
        for ccx, ccy, start in corners:
            for step in range(segments + 1):
                a = math.radians(start + 90.0 * step / segments)
                points.append((ccx + radius * math.cos(a), ccy + radius * math.sin(a)))
    rotated = [rotate(point, angle) for point in points]
    return Poly(tuple((cx + x, cy + y) for x, y in rotated), closed=True, filled=True)


def circle_poly(cx: float, cy: float, radius: float, segments: int = 24) -> Poly:
    points = tuple(
        (cx + radius * math.cos(2 * math.pi * i / segments), cy + radius * math.sin(2 * math.pi * i / segments))
        for i in range(segments)
    )
    return Poly(points, closed=True, filled=True)


class SegmentIndex:
    """Spatial bins for segment proximity queries."""

    def __init__(self, entries, cell: float = 2.0):
        self.cell = cell
        self.bins: dict[tuple[int, int], list] = {}
        for tag, seg in entries:
            for key in self._keys(seg.box, 0.0):
                self.bins.setdefault(key, []).append((tag, seg))

    def _keys(self, box: Box, margin: float):
        x0 = math.floor((box.x0 - margin) / self.cell)
        x1 = math.floor((box.x1 + margin) / self.cell)
        y0 = math.floor((box.y0 - margin) / self.cell)
        y1 = math.floor((box.y1 + margin) / self.cell)
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                yield (x, y)

    def query(self, box: Box, margin: float = 0.0) -> list:
        seen = set()
        out = []
        for key in self._keys(box, margin):
            for entry in self.bins.get(key, ()):
                ident = id(entry[1])
                if ident in seen:
                    continue
                seen.add(ident)
                out.append(entry)
        return out

    def query_point(self, point: Point, margin: float = 0.02) -> list:
        return self.query(Box.around(point[0], point[1], margin), margin)
