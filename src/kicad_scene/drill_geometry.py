"""Shared oval drill geometry for native and internal PCB contracts."""
from __future__ import annotations

import math

from shapely.affinity import rotate, translate
from shapely.geometry import LineString, Point


def slot_geometry(at, size_mm, angle_deg):
    """Capsule in board coordinates (positive angle clockwise on screen).

    Both axis dimensions are retained. The manufacturing slot width is
    the smaller dimension, independent of board rotation.
    """
    if len(size_mm) != 2 or any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0 for v in size_mm):
        raise ValueError("invalid slot dimensions")
    if type(angle_deg) not in (int, float) or not math.isfinite(angle_deg):
        raise ValueError("invalid slot angle")
    w, h = size_mm
    r = min(w, h) / 2
    if w == h:
        local = Point(0, 0).buffer(r, quad_segs=48)
    else:
        dx, dy = ((w-h)/2, 0) if w > h else (0, (h-w)/2)
        local = LineString([(-dx, -dy), (dx, dy)]).buffer(r, quad_segs=48)
    return translate(rotate(local, angle_deg, origin=(0, 0)), *at)


def internal_drill(entry):
    """Return physical drill, minimum width and original axis dimensions."""
    slot = entry.get("drill_slot")
    width = entry.get("drill_mm", 0)
    at = entry["at"]
    if slot is None:
        return (Point(*at).buffer(width/2, quad_segs=48) if width else None,
                width, (width, width))
    if not isinstance(slot, dict) or set(slot) != {"size_mm", "angle_deg"}:
        raise ValueError("invalid drill_slot")
    size = slot["size_mm"]
    geometry = slot_geometry(at, size, slot["angle_deg"])
    if abs(width-min(size)) > 1e-6:
        raise ValueError("drill_mm must equal the minimum slot dimension")
    return geometry, width, tuple(size)
