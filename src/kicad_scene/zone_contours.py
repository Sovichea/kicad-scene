"""KiCad filled-polygon contours with zero-width, doubled bridge edges.

A hole is encoded by walking from an existing contour to its boundary,
walking the hole in the opposite winding, and returning along the same
edge. The bridge is topology only, never a copper clearance or a slit.
"""
from __future__ import annotations

from collections import Counter, defaultdict

import numpy as np
from shapely import make_valid
from shapely.geometry import Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union


def ring_points(ring):
    """Open ring at the native one-nanometre coordinate resolution."""
    result = []
    for x, y in ring.coords:
        p = (round(x, 6), round(y, 6))
        if not result or p != result[-1]:
            result.append(p)
    if len(result) > 1 and result[0] == result[-1]:
        result.pop()
    return result


def encode(polygon: Polygon):
    """One native weakly-simple contour per connected copper polygon.

    Process holes in leftmost-first order. A horizontal ray to the left
    meets the already connected contour before crossing any unprocessed
    hole. The closest hit can be on the exterior, an earlier hole or a
    doubled seam. Each seam is traversed in both directions.
    """
    polygon = orient(polygon, sign=1.0)
    contour = np.array(ring_points(polygon.exterior), dtype=float)
    holes = []
    for ring in polygon.interiors:
        points = ring_points(ring)
        if len(points) < 3:
            raise ValueError("zone hole collapses at native coordinate precision")
        index = min(range(len(points)), key=points.__getitem__)
        holes.append(points[index:] + points[:index])
    holes.sort(key=lambda points: points[0])
    for hole in holes:
        x, y = hole[0]
        following = np.roll(contour, -1, axis=0)
        # Half-open crossing test avoids counting a vertex twice. Horizontal
        # edges do not cross the ray; zero-length bridges need no new edge.
        eligible = np.flatnonzero((contour[:, 1] > y) != (following[:, 1] > y))
        a, b = contour[eligible], following[eligible]
        hits = a[:, 0] + (y - a[:, 1]) * (b[:, 0] - a[:, 0]) / (b[:, 1] - a[:, 1])
        left = np.flatnonzero(hits <= x + 1e-9)
        if not len(left):
            raise ValueError("could not bridge zone hole to connected contour")
        best = left[np.argmax(hits[left])]
        index = eligible[best]
        hit = (round(float(hits[best]), 6), y)
        # Inserting a point on a segment changes its geometry by at most
        # native coordinate rounding; both copies of the bridge are identical.
        insert = [hit, *hole, hole[0], hit]
        contour = np.concatenate((contour[:index + 1], np.array(insert), contour[index + 1:]))
    result = []
    for p in map(tuple, contour.tolist()):
        if not result or p != result[-1]:
            result.append(p)
    if result[0] == result[-1]:
        result.pop()
    # Verify the native round-trip, including island/hole count. At a 1 nm
    # grid, the swept boundary error is bounded by the perimeter times the
    # grid size. Anything larger is a serialization defect, not a fill.
    decoded = decode(result)
    if (decoded is None or decoded.geom_type != "Polygon"
            or len(decoded.interiors) != len(polygon.interiors)
            or polygon.symmetric_difference(decoded).area > max(1e-12, polygon.length * 1e-6)):
        raise ValueError("zone contour failed lossless serialization at native precision")
    return result


def _polygonal(geometry):
    if geometry.geom_type == "Polygon":
        return [geometry]
    if hasattr(geometry, "geoms"):
        return [p for part in geometry.geoms for p in _polygonal(part)]
    return []


def decode(points):
    """Recover actual copper, excluding the topological bridge edges.

    Cancel exact opposite edges and recover the original rings in linear
    time. For native contours with touching rings or more complex topology,
    use GEOS make_valid and retain only area, not its linework artifacts.
    """
    if len(points) < 3:
        return None
    polygon = Polygon(points)
    if polygon.is_valid:
        return polygon if not polygon.is_empty else None
    edges = Counter()
    for a, b in zip(points, [*points[1:], points[0]]):
        if a == b:
            continue
        if edges[b, a]:
            edges[b, a] -= 1
            if not edges[b, a]:
                del edges[b, a]
        else:
            edges[a, b] += 1
    outgoing = defaultdict(list)
    for (a, b), count in edges.items():
        outgoing[a].extend([b] * count)
    if outgoing and all(len(v) == 1 for v in outgoing.values()):
        rings = []
        while outgoing:
            start = next(iter(outgoing))
            ring = [start]
            current = start
            while current in outgoing:
                current = outgoing.pop(current)[0]
                if current == start:
                    break
                ring.append(current)
            if current != start or len(ring) < 3:
                break
            rings.append(ring)
        else:
            # One exterior with any number of holes. The largest ring
            # bounds the others for a single native filled_polygon.
            if rings:
                outer = max(range(len(rings)), key=lambda i: Polygon(rings[i]).area)
                result = Polygon(rings[outer], [r for i, r in enumerate(rings) if i != outer])
                if result.is_valid:
                    return result
    parts = _polygonal(make_valid(polygon))
    return unary_union(parts) if parts else None
