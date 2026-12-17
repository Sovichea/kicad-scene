"""Canonical PCB geometry for standalone verification.

The model is independent of the scene renderer.  It supports native
``.kicad_pcb`` files and the internal ``pcb-geometry/1`` authoring contract.
Coordinates are millimetres rounded to 1 nm.  Polygon and distance operations
use Shapely; curved primitives are bounded polygon approximations and every
object carries an explicit geometry status.
"""
from __future__ import annotations

from .track_geometry import track_copper

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from shapely import make_valid
from shapely.geometry import (
    LineString,
    MultiPolygon,
    Point,
    Polygon,
)
from shapely.geometry import (
    box as shapely_box,
)
from shapely.geometry.base import BaseGeometry
from shapely.ops import unary_union

from . import pcb, project, sexpr, zone_contours
from .geom import rotate
from .drill_geometry import internal_drill, slot_geometry

SCHEMA = "kicad-scene-pcb/1"
COPPER_SUFFIX = ".Cu"
TOL = 1e-6
# Documented bound for tessellated arcs and rounded-pad approximations.
# KiCad's own default maximum geometric error is 0.005 mm.
GEOMETRY_ERROR = 0.005


def _mm(value) -> float:
    return round(float(value), 6)


def _int(value, default: int = -1) -> int:
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return default


def _node_int(node, name: str, default: int = -1) -> int:
    values = sexpr.floats(node, name)
    return _int(values[0], default) if values else default


def _node_optional_mm(node, name: str, default: float | None = None) -> float | None:
    values = sexpr.floats(node, name)
    return _mm(values[0]) if values else default


def _point(values, index=0) -> tuple[float, float] | None:
    if len(values) < index + 2:
        return None
    return (_mm(values[index]), _mm(values[index + 1]))


def _xy(node, name: str) -> tuple[float, float] | None:
    return _point(sexpr.floats(node, name))


def _points(node) -> list[tuple[float, float]]:
    pts = sexpr.child(node, "pts")
    return [( _mm(entry[1]), _mm(entry[2]) ) for entry in sexpr.child_all(pts, "xy")]


# KiCad moved embedded zone points from the board frame to the footprint
# library frame in board format 20260616 (FIRST_FP_AFFINE_TRANSFORM).
def _embedded_keepout_contour(node):
    polygons = sexpr.child_all(node, "polygon")
    if len(polygons) != 1:
        return None
    points = sexpr.child(polygons[0], "pts")
    if not points or len(points) < 2:
        return None
    if all(isinstance(p, list) and len(p) == 3 and p[0] == "xy" for p in points[1:]):
        return Polygon(_points(polygons[0])) if len(points) >= 4 else None
    if len(points) != 2 or not isinstance(points[1], list) or points[1][0:1] != ["arc"]:
        return None
    start, mid, end = (_xy(points[1], name) for name in ("start", "mid", "end"))
    if start is None or mid is None or start != end or start == mid:
        return None
    center = tuple((a+b)/2 for a,b in zip(start,mid))
    radius = math.dist(start, mid)/2
    # Circumscribed 256-gon: an inscribed circle buffer would omit thin
    # crescents of the native keepout. Do not simplify as copper.
    return Point(center).buffer(radius / math.cos(math.pi/256) + 0.000002, quad_segs=64)


def _safe(geometry: BaseGeometry | None) -> BaseGeometry | None:
    if geometry is None or geometry.is_empty:
        return None
    if not geometry.is_valid:
        try:
            geometry = make_valid(geometry)
        except Exception:
            return geometry
    if geometry.is_empty:
        return None
    return geometry


def _union(parts: Iterable[BaseGeometry | None]) -> BaseGeometry | None:
    values = [part for part in parts if part is not None and not part.is_empty]
    if not values:
        return None
    try:
        return _safe(unary_union(values))
    except Exception:
        return None


def _polygon(points, holes=()) -> Polygon | None:
    if len(points) < 3:
        return None
    try:
        return _safe(Polygon(points, holes))
    except Exception:
        return None


def _rect(bounds) -> Polygon:
    return shapely_box(*[_mm(value) for value in bounds])


def _shape_geometry(shape: dict, *, status: str = "exact") -> tuple[BaseGeometry | None, str]:
    kind = shape.get("kind")
    if kind == "rect":
        return _rect(shape["bounds"]), status
    if kind == "circle":
        at = shape["at"]
        return Point(_mm(at[0]), _mm(at[1])).buffer(_mm(shape["diameter"]) / 2, quad_segs=64), "bounded"
    if kind == "polygon":
        outer = [(_mm(p[0]), _mm(p[1])) for p in shape["outer"]]
        holes = [[(_mm(p[0]), _mm(p[1])) for p in ring] for ring in shape.get("holes", [])]
        return _polygon(outer, holes), status
    return None, "unsupported"


def _shape_size(shape: dict) -> tuple[float, float]:
    kind = shape.get("kind")
    if kind == "rect":
        bounds = shape.get("bounds", (0, 0, 0, 0))
        return (max(0.0, _mm(bounds[2]) - _mm(bounds[0])), max(0.0, _mm(bounds[3]) - _mm(bounds[1])))
    if kind == "circle":
        diameter = _mm(shape.get("diameter", 0.0))
        return (diameter, diameter)
    if kind == "polygon":
        outer = shape.get("outer", [])
        if len(outer) < 3:
            return (0.0, 0.0)
        xs = [_mm(point[0]) for point in outer]
        ys = [_mm(point[1]) for point in outer]
        return (max(xs) - min(xs), max(ys) - min(ys))
    return (0.0, 0.0)


def _copper_layers(values: Iterable[str], layers: tuple[str, ...]) -> tuple[str, ...]:
    wanted = set(values)
    result = []
    all_copper = "*" in wanted or "*.Cu" in wanted
    outer_pair = "F&B.Cu" in wanted
    for layer in layers:
        if all_copper or layer in wanted or (outer_pair and layer in ("F.Cu", "B.Cu")):
            result.append(layer)
    return tuple(dict.fromkeys(result))


def _layer_range(values: Iterable[str], layers: tuple[str, ...]) -> tuple[str, ...]:
    values = list(values)
    if not values:
        return layers
    if "*" in values or "*.Cu" in values:
        return layers
    present = [layer for layer in layers if layer in values]
    if len(present) >= 2:
        start = layers.index(present[0])
        end = layers.index(present[-1])
        if start > end:
            start, end = end, start
        return layers[start:end + 1]
    return tuple(present)


@dataclass(slots=True)
class Pad:
    id: str
    part: str
    number: str
    net: str | None
    at: tuple[float, float]
    layers: tuple[str, ...]
    geometry: BaseGeometry | None
    drill_mm: float
    drill_geometry: BaseGeometry | None
    plated: bool
    pad_type: str
    shape: str
    angle: float
    size: tuple[float, float] = (0.0, 0.0)
    status: str = "exact"
    pinfunction: str = ""
    pintype: str = ""
    drill_offset: tuple[float, float] = (0.0, 0.0)
    drill_size_mm: tuple[float, float] = (0.0, 0.0)
    mask_margin: float | None = None
    mask_layers: tuple[str, ...] | None = None
    zone_connect: int = -1
    thermal_gap: float | None = None
    thermal_bridge_width: float | None = None
    local_clearance: float | None = None

    @property
    def terminal(self) -> bool:
        # "connect" pads are solder-jumper or net-tie features. KiCad does not
        # treat them as ordinary terminals for unconnected-item checks.
        return (
            self.net is not None
            and self.geometry is not None
            and self.pad_type not in {"np_thru_hole", "connect"}
        )


@dataclass(slots=True)
class Track:
    id: str
    net: str | None
    layer: str
    width: float
    geometry: BaseGeometry | None
    status: str = "exact"
    arc: bool = False


@dataclass(slots=True)
class Via:
    id: str
    net: str | None
    at: tuple[float, float]
    diameter: float
    drill: float
    layers: tuple[str, ...]
    geometry: BaseGeometry | None
    drill_geometry: BaseGeometry | None
    status: str = "exact"


@dataclass(slots=True)
class Zone:
    id: str
    net: str | None
    layers: tuple[str, ...]
    outline: BaseGeometry | None
    fills: list[BaseGeometry] = field(default_factory=list)
    fill_layers: list[str] = field(default_factory=list)
    keepout: dict[str, str] = field(default_factory=dict)
    priority: int = 0
    connect_pads: str = ""
    pad_connection: int = 2
    connect_clearance: float = 0.0
    thermal_gap: float = 0.0
    thermal_bridge: float = 0.0
    island_removal_mode: int = 0
    island_removal_area_threshold: float = 0.0
    min_thickness: float = 0.0
    status: str = "exact"
    name: str = ""
    owner_footprint: str | None = None

    @property
    def is_keepout(self) -> bool:
        return bool(self.keepout)


@dataclass(slots=True)
class CopperObject:
    id: str
    kind: str
    net: str | None
    layers: tuple[str, ...]
    geometry: BaseGeometry | None
    part: str | None = None
    pad: str | None = None
    status: str = "exact"
    pad_type: str = ""
    size: tuple[float, float] = (0.0, 0.0)
    local_clearance: float | None = None


@dataclass(slots=True)
class Hole:
    id: str
    geometry: BaseGeometry | None
    plated: bool
    at: tuple[float, float]
    diameter: float
    slot: bool
    status: str = "exact"
    size_mm: tuple[float, float] | None = None


@dataclass(slots=True)
class SilkItem:
    id: str
    layer: str
    kind: str
    geometry: BaseGeometry | None
    width: float = 0.0
    text: str = ""
    size: float = 0.0
    thickness: float = 0.0
    part: str | None = None
    status: str = "exact"


@dataclass(slots=True)
class NetTie:
    part: str
    groups: tuple[tuple[str, ...], ...]


@dataclass(slots=True)
class Board:
    path: Path
    schema: str
    layers: tuple[str, ...]
    copper_layers: tuple[str, ...]
    nets: tuple[str, ...]
    parts: list[dict]
    pads: list[Pad]
    tracks: list[Track]
    vias: list[Via]
    zones: list[Zone]
    copper: list[CopperObject]
    silk: list[SilkItem]
    outline: BaseGeometry | None
    outline_closed: bool
    holes: list[Hole]
    net_ties: list[NetTie]
    unsupported: list[str] = field(default_factory=list)
    approximations: list[str] = field(default_factory=list)
    rules: dict = field(default_factory=dict)
    stackup: list[dict] = field(default_factory=list)
    thickness_mm: float = 0.0
    material: str = ""
    constraints_fingerprint: str | None = None
    project_context: dict | None = None

    def copper_objects(self) -> list[CopperObject]:
        return [item for item in self.copper if item.geometry is not None]

    def holes_at(self, point: tuple[float, float], tolerance: float = 1e-5) -> list[Hole]:
        return [hole for hole in self.holes if math.dist(hole.at, point) <= tolerance]


def _pad_shape(node, center, angle, pad_type, shape, size, statuses) -> BaseGeometry | None:
    width, height = (_mm(size[0]) if len(size) else 0.0, _mm(size[1]) if len(size) > 1 else _mm(size[0]) if len(size) else 0.0)
    if shape == "circle":
        if width != height:
            statuses.append("noncircular circle pad")
        return Point(center).buffer(width / 2, quad_segs=64)
    if shape == "oval":
        return _oval(center, width, height, angle, statuses)
    if shape == "roundrect":
        radius = min(width, height) * float(sexpr.value(node, "roundrect_rratio", 0.0))
        if radius >= min(width, height) / 2 - TOL:
            return _oval(center, width, height, angle, statuses)
        return _rounded(center, width, height, radius, angle, statuses)
    if shape == "rect":
        return _rect_from_size(center, width, height, angle)
    if shape == "trapezoid":
        delta = sexpr.floats(node, "rect_delta")
        dx = delta[0] / 2 if delta else 0.0
        dy = delta[1] / 2 if len(delta) > 1 else 0.0
        points = [
            (-width / 2 - dx, -height / 2 + dy),
            (width / 2 + dx, -height / 2 + dy),
            (width / 2 - dx, height / 2 - dy),
            (-width / 2 + dx, height / 2 - dy),
        ]
        rotated = [rotate(point, angle) for point in points]
        return _polygon([(center[0] + x, center[1] + y) for x, y in rotated])
    if shape == "custom":
        parts: list[BaseGeometry] = []
        options = sexpr.child(node, "options")
        anchor = str(sexpr.value(options, "anchor", "rect")) if options is not None else "rect"
        if anchor == "circle":
            parts.append(Point(0, 0).buffer(width / 2, quad_segs=48))
        elif anchor in {"oval", "roundrect"}:
            sub_status: list[str] = []
            geometry = _pad_shape(node, (0, 0), 0.0, pad_type, anchor, size, sub_status)
            if geometry is not None:
                parts.append(geometry)
        else:
            parts.append(_rect_from_size((0, 0), width, height, 0.0))
        primitives = sexpr.child(node, "primitives")
        if primitives is not None:
            for entry in primitives[1:]:
                if not isinstance(entry, list):
                    continue
                sub_status: list[str] = []
                geometry = _graphic_geometry(entry, (0, 0), 0.0, sub_status)
                if geometry is not None:
                    parts.append(geometry)
        if not parts:
            return _rect_from_size(center, width, height, angle)
        local = unary_union(parts)
        from shapely.affinity import rotate as affinity_rotate
        from shapely.affinity import translate as affinity_translate
        result = affinity_translate(affinity_rotate(local, -angle, origin=(0, 0)), center[0], center[1])
        statuses.append("custom pad primitives are bounded approximations")
        return _safe(result)
    statuses.append(f"unsupported pad shape {shape}")
    return _rect_from_size(center, width, height, angle)


def _rect_from_size(center, width, height, angle) -> BaseGeometry | None:
    corners = [(-width / 2, -height / 2), (width / 2, -height / 2), (width / 2, height / 2), (-width / 2, height / 2)]
    rotated = [rotate(point, angle) for point in corners]
    return _polygon([(center[0] + x, center[1] + y) for x, y in rotated])


def _oval(center, width, height, angle, statuses) -> BaseGeometry | None:
    radius = min(width, height) / 2
    if radius <= TOL:
        return _rect_from_size(center, width, height, angle)
    from shapely.affinity import rotate as affinity_rotate
    from shapely.affinity import translate as affinity_translate
    if width >= height:
        half = (width - height) / 2
        axis = LineString([(-half, 0), (half, 0)])
    else:
        half = (height - width) / 2
        axis = LineString([(0, -half), (0, half)])
    shape = axis.buffer(radius, quad_segs=32, cap_style=1)
    result = affinity_translate(affinity_rotate(shape, -angle, origin=(0, 0)), center[0], center[1])
    statuses.append("oval pad uses a bounded polygon approximation")
    return _safe(result)


def _rounded(center, width, height, radius, angle, statuses) -> BaseGeometry | None:
    radius = max(0.0, min(radius, width / 2, height / 2))
    if radius <= TOL:
        return _rect_from_size(center, width, height, angle)
    from shapely.affinity import rotate as affinity_rotate
    from shapely.affinity import translate as affinity_translate
    base = shapely_box(-width / 2, -height / 2, width / 2, height / 2).buffer(-radius, join_style=1)
    if base.is_empty:
        statuses.append("rounded rectangle radius collapses the pad")
        return None
    rounded = base.buffer(radius, quad_segs=16, join_style=1)
    result = affinity_translate(affinity_rotate(rounded, -angle, origin=(0, 0)), center[0], center[1])
    statuses.append("rounded pad corners are bounded polygon approximations")
    return _safe(result)


def _graphic_geometry(node, origin, angle, statuses) -> BaseGeometry | None:
    from .pcb import _shape_prims
    prims = _shape_prims(node, origin[0], origin[1], angle)
    parts: list[BaseGeometry] = []
    for prim in prims:
        if isinstance(prim, pcb.Seg):
            parts.append(LineString([prim.a, prim.b]).buffer(max(prim.width, TOL) / 2, quad_segs=16))
            if prim.width > 0:
                statuses.append("stroked copper graphic uses a bounded round outline")
        elif isinstance(prim, pcb.Poly):
            if prim.filled:
                parts.append(_polygon(prim.points))
            else:
                parts.append(LineString(prim.points).buffer(max(prim.width, TOL) / 2, quad_segs=16))
            if prim.width > 0:
                statuses.append("stroked copper graphic uses a bounded round outline")
    return _union(parts)


def _text_geometry(anchor, text, angle, size, statuses, *, thickness=None,
                   horizontal="center", vertical="center") -> BaseGeometry | None:
    if size <= 0:
        return None
    from . import font
    layout = font.layout_text(
        text, anchor, size, angle, horizontal=horizontal, vertical=vertical,
        thickness=thickness, multiline=False,
    )
    box = layout.box
    geometry = shapely_box(box.x0, box.y0, box.x1, box.y1)
    statuses.append("text uses a measured glyph ink box")
    return _safe(geometry)


def _silk_item(node, part, origin, angle, layer, index) -> SilkItem | None:
    statuses = []
    if node[0] in ("fp_text", "gr_text"):
        if node[0] == "gr_text":
            if len(node) < 2:
                return None
            text = str(node[1])
        else:
            if len(node) < 3:
                return None
            text = str(node[2])
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            return None
        local_angle = float(at[2]) if len(at) > 2 else 0.0
        anchor = pcb._to_global((at[0], at[1]), origin, angle) if node[0] == "fp_text" else (_mm(at[0]), _mm(at[1]))
        effects = pcb._effects(sexpr.child(node, "effects"))
        geometry = _text_geometry(
            anchor, text, local_angle, effects["size"], statuses,
            thickness=effects.get("thickness"), horizontal=effects.get("horizontal", "center"),
            vertical=effects.get("vertical", "center"),
        )
        return SilkItem(
            f"{part or 'board'}:silk:{sexpr.value(node, 'uuid', index)}", layer, "text",
            geometry, 0.0, text, effects["size"], effects["thickness"], part,
            "bounded" if statuses else "exact",
        )
    geometry = _graphic_geometry(node, origin, angle, statuses)
    if geometry is None:
        return None
    width = pcb._stroke_width(node)
    return SilkItem(f"{part or 'board'}:silk:{sexpr.value(node, 'uuid', index)}", layer, "line",
                    geometry, width, "", 0.0, 0.0, part, "bounded" if statuses else "exact")


def _pad_from_kicad(node, part, origin, angle, layers, nets, statuses, unsupported,
                    footprint_defaults=None) -> Pad | None:
    number = str(node[1]) if len(node) > 1 else ""
    pad_type = str(node[2]) if len(node) > 2 else ""
    shape = str(node[3]) if len(node) > 3 else ""
    at = sexpr.floats(node, "at")
    if len(at) < 2:
        unsupported.append(f"pad {part}.{number} has no position")
        return None
    local = (_mm(at[0]), _mm(at[1]))
    pad_angle = float(at[2]) if len(at) > 2 else 0.0
    from .pcb import _to_global
    center = _to_global(local, origin, angle)
    center = (_mm(center[0]), _mm(center[1]))
    size = sexpr.floats(node, "size")
    drill_node = sexpr.child(node, "drill")
    offset_node = sexpr.child(drill_node, "offset") if drill_node is not None else None
    if offset_node is None:
        offset_node = sexpr.child(node, "offset")
    offset = (0.0, 0.0)
    shape_center = center
    if offset_node is not None and len(offset_node) >= 3:
        local_offset = (_mm(offset_node[1]), _mm(offset_node[2]))
        offset = rotate(local_offset, pad_angle)
        shape_center = (center[0] + offset[0], center[1] + offset[1])
    local_status: list[str] = []
    # Board files store the pad angle in board coordinates, not relative to
    # the footprint orientation. A drill offset moves the copper shape while
    # the pad position remains the hole anchor.
    geometry = _pad_shape(node, shape_center, pad_angle, pad_type, shape, size, local_status)
    status = "exact" if not local_status else ("unsupported" if any("unsupported" in item for item in local_status) else "bounded")
    if status == "unsupported":
        unsupported.append(f"pad {part}.{number}: " + "; ".join(local_status))
    drill = 0.0
    drill_size = (0.0, 0.0)
    drill_geometry = None
    if drill_node is not None:
        raw = [entry for entry in drill_node[1:] if not isinstance(entry, list)]
        oval = "oval" in raw
        if oval:
            raw = [entry for entry in raw if entry != "oval"]
        values = []
        for value in raw:
            try:
                values.append(_mm(value))
            except (TypeError, ValueError):
                pass
        if (pad_type == "smd" and not raw and offset_node is not None
                and len(offset_node) == 3 and drill_node[1:] == [offset_node]):
            # KiCad writes offset-only SMD copper as (drill (offset x y)).
            # The offset applies to the land; there is no drilled hole.
            pass
        elif len(values) == 1:
            drill = values[0]
            drill_size = (drill, drill)
            drill_geometry = Point(center).buffer(drill / 2, quad_segs=48)
        elif len(values) == 2 and oval:
            drill_size = tuple(values)
            drill = min(drill_size)
            drill_geometry = slot_geometry(center, drill_size, -pad_angle)
        else:
            unsupported.append(f"pad {part}.{number}: unsupported drill geometry")
    declared_layers = [str(value) for value in sexpr.values(node, "layers")]
    pad_layers = _copper_layers(declared_layers, layers)
    if not pad_layers:
        return None
    if pad_type == "np_thru_hole" and not drill:
        unsupported.append(f"NPTH pad {part}.{number} has no drill")
    net = pcb._net_name(node, nets)
    defaults = footprint_defaults or {}
    mask_margin = _node_optional_mm(node, "solder_mask_margin", defaults.get("mask_margin"))
    mask_layers = tuple(layer for layer in ("F.Mask", "B.Mask")
                        if layer in declared_layers or "*.Mask" in declared_layers)
    zone_connect = _node_int(node, "zone_connect", defaults.get("zone_connect", -1))
    thermal_gap = _node_optional_mm(node, "thermal_gap", defaults.get("thermal_gap"))
    thermal_bridge = _node_optional_mm(
        node, "thermal_bridge_width", defaults.get("thermal_bridge_width")
    )
    local_clearance = _node_optional_mm(node, "clearance", defaults.get("clearance"))
    return Pad(
        id=f"{part}:{number}:{sexpr.value(node, 'uuid', '')}",
        part=part,
        number=number,
        net=net or None,
        at=center,
        layers=pad_layers,
        geometry=geometry,
        drill_mm=drill,
        drill_geometry=drill_geometry,
        plated=pad_type == "thru_hole",
        pad_type=pad_type,
        shape=shape,
        angle=pad_angle,
        size=(_mm(size[0]) if len(size) else 0.0,
              _mm(size[1]) if len(size) > 1 else _mm(size[0]) if len(size) else 0.0),
        status=status,
        pinfunction=str(sexpr.value(node, "pinfunction", "")),
        pintype=str(sexpr.value(node, "pintype", "")),
        drill_offset=offset,
        drill_size_mm=drill_size,
        mask_margin=mask_margin,
        mask_layers=mask_layers,
        zone_connect=zone_connect,
        thermal_gap=thermal_gap,
        thermal_bridge_width=thermal_bridge,
        local_clearance=local_clearance,
    )


def _from_pcb_geometry(data: dict, path: Path) -> Board:
    if data.get("schema") != "pcb-geometry/1" or data.get("units") != "mm":
        raise ValueError("unsupported pcb geometry schema")
    layers = tuple(str(layer) for layer in data.get("layers", []))
    copper_layers = tuple(layer for layer in layers if layer.endswith(COPPER_SUFFIX))
    nets = tuple(str(net) for net in data.get("nets", []))
    outline_geometry, outline_status = _shape_geometry(data.get("outline", {}))
    outline = _safe(outline_geometry)
    pads = []
    copper: list[CopperObject] = []
    holes: list[Hole] = []
    for index, entry in enumerate(data.get("pads", [])):
        shape, shape_status = _shape_geometry(entry.get("shape", {}))
        drill = _mm(entry.get("drill_mm", 0.0))
        at = (_mm(entry["at"][0]), _mm(entry["at"][1]))
        drill_geometry, drill, drill_size = internal_drill({**entry, "at": at, "drill_mm": drill})
        statuses = []
        if shape_status != "exact":
            statuses.append(f"pad {entry.get('id', index)}: {shape_status}")
        pad_type = entry.get("pad_type", "thru_hole" if entry.get("plated") else "smd" if drill == 0 else "np_thru_hole")
        if pad_type not in ("smd", "thru_hole", "np_thru_hole", "connect"):
            raise ValueError(f"unsupported pad type: {pad_type}")
        mask_layers = entry.get("mask_layers")
        if mask_layers is not None and (not isinstance(mask_layers, list) or not set(mask_layers) <= {"F.Mask", "B.Mask"}):
            raise ValueError("invalid pad mask layers")
        pads.append(Pad(
            id=str(entry.get("id", f"pad{index}")),
            part=str(entry.get("part", "")),
            number=str(entry.get("pin", "")),
            net=entry.get("net"),
            at=at,
            layers=tuple(entry.get("layers", [])),
            geometry=shape,
            drill_mm=drill,
            drill_geometry=drill_geometry,
            drill_size_mm=drill_size,
            plated=bool(entry.get("plated", False)),
            pad_type=pad_type,
            shape=str(entry.get("pad_shape", entry.get("shape", {}).get("kind", ""))),
            angle=float(entry.get("angle_deg", 0.0)),
            size=tuple(_mm(v) for v in entry.get("size_mm", _shape_size(entry.get("shape", {})))),
            status=entry.get("geometry_status", shape_status) if shape_status == "exact" else shape_status,
            mask_margin=_mm(entry["mask_margin_mm"]) if entry.get("mask_margin_mm") is not None else None,
            mask_layers=tuple(mask_layers) if mask_layers is not None else None,
            pinfunction=str(entry.get("pinfunction", "")),
            pintype=str(entry.get("pintype", "")),
            drill_offset=tuple(entry.get("drill_offset_mm", (0.0, 0.0))),
            zone_connect=_int(entry.get("zone_connect"), -1),
            thermal_gap=_mm(entry["thermal_gap"]) if entry.get("thermal_gap") is not None else None,
            thermal_bridge_width=(
                _mm(entry["thermal_bridge_width"])
                if entry.get("thermal_bridge_width") is not None else None
            ),
            local_clearance=(
                _mm(entry["clearance_mm"])
                if entry.get("clearance_mm") is not None else None
            ),
        ))
        pad = pads[-1]
        if pad.geometry is not None and pad.pad_type != "np_thru_hole":
            copper.append(CopperObject(pad.id, "pad", pad.net, pad.layers, pad.geometry,
                                        part=pad.part, pad=pad.number, status=pad.status,
                                        pad_type=pad.pad_type, size=pad.size,
                                        local_clearance=pad.local_clearance))
        if pad.drill_geometry is not None:
            holes.append(Hole(pad.id, pad.drill_geometry, pad.plated, pad.at, pad.drill_mm,
                              abs(drill_size[0]-drill_size[1]) > TOL, size_mm=drill_size))
    tracks = []
    for index, entry in enumerate(data.get("tracks", [])):
        width = _mm(entry["width_mm"])
        a = (_mm(entry["a"][0]), _mm(entry["a"][1]))
        b = (_mm(entry["b"][0]), _mm(entry["b"][1]))
        geometry = track_copper(entry)
        track = Track(str(entry.get("id", f"track{index}")), entry.get("net"), str(entry["layer"]), width,
                      _safe(geometry), status="bounded" if "mid" in entry else "exact", arc="mid" in entry)
        tracks.append(track)
        if track.geometry is not None:
            copper.append(CopperObject(track.id, "track", track.net, (track.layer,), track.geometry, status=track.status))
    vias = []
    for index, entry in enumerate(data.get("vias", [])):
        at = (_mm(entry["at"][0]), _mm(entry["at"][1]))
        diameter = _mm(entry["diameter_mm"])
        drill = _mm(entry["drill_mm"])
        via_layers = tuple(entry.get("layers", copper_layers))
        geometry = Point(at).buffer(diameter / 2, quad_segs=48)
        via = Via(str(entry.get("id", f"via{index}")), entry.get("net"), at, diameter, drill,
                  via_layers, _safe(geometry), Point(at).buffer(drill / 2, quad_segs=48))
        vias.append(via)
        if via.geometry is not None:
            copper.append(CopperObject(via.id, "via", via.net, via.layers, via.geometry, status=via.status))
        if via.drill_geometry is not None:
            holes.append(Hole(via.id, via.drill_geometry, True, via.at, via.drill, False))
    zones = []
    fills = []
    for index, entry in enumerate(data.get("regions", [])):
        shape, status = _shape_geometry(entry.get("shape", {}))
        layer = str(entry.get("layer", ""))
        zone_id = str(entry.get("id", f"zone{index}"))
        fill_entries = entry.get("fills")
        zone_fills = []
        zone_fill_layers = []
        if isinstance(fill_entries, list):
            for fill_entry in fill_entries:
                fill_shape, fill_status = _shape_geometry(fill_entry.get("shape", {}))
                fill_layer = str(fill_entry.get("layer", layer))
                if fill_shape is not None:
                    zone_fills.append(fill_shape)
                    zone_fill_layers.append(fill_layer)
                if fill_status == "unsupported":
                    status = "unsupported"
        elif entry.get("fill_status") not in ("unfilled", "missing"):
            if shape is not None:
                zone_fills.append(shape)
                zone_fill_layers.append(layer)
        final_status = str(entry.get("fill_status", status))
        zones.append(Zone(
            zone_id, entry.get("net"), (layer,), shape,
            fills=zone_fills, fill_layers=zone_fill_layers,
            priority=_int(entry.get("priority"), 0),
            connect_pads=str(entry.get("connect_pads", "")),
            pad_connection=_int(entry.get("pad_connection"), 2),
            connect_clearance=_mm(entry.get("connect_clearance", 0.0)),
            thermal_gap=_mm(entry.get("thermal_gap", 0.0)),
            thermal_bridge=_mm(entry.get("thermal_bridge_width", 0.0)),
            island_removal_mode=_int(entry.get("island_removal_mode"), 0),
            island_removal_area_threshold=_mm(entry.get("island_removal_area_threshold", 0.0)),
            min_thickness=_mm(entry.get("min_thickness", 0.0)),
            status=final_status,
            name=str(entry.get("name", "")),
        ))
        for fill_index, fill_shape in enumerate(zone_fills):
            fills.append(CopperObject(
                f"{zone_id}:fill:{fill_index}", "zone", entry.get("net"),
                (zone_fill_layers[fill_index],), fill_shape, status=final_status,
            ))
    known_layers = set(layers)
    for index, entry in enumerate(data.get("keepouts", [])):
        if not isinstance(entry, dict):
            continue
        shape, status = _shape_geometry(entry.get("shape", {}))
        keepout_layers = tuple(
            str(layer) for layer in entry.get("layers", []) if str(layer) in known_layers
        )
        zones.append(Zone(
            str(entry.get("id", f"keepout{index}")), None, keepout_layers, shape,
            keepout={"pads": "not_allowed", "tracks": "not_allowed",
                     "vias": "not_allowed", "copperpour": "not_allowed",
                     **({"footprints": "not_allowed"} if entry.get("blocks_footprints") else {})},
            status=status, name=str(entry.get("id", f"keepout{index}")),
            owner_footprint=entry.get("owner_footprint"),
        ))
    if data.get("pour_exclusions"):
        # This sidecar participates in fill/DRC, not routing geometry obstacles.
        from .routing.geometry import pour_exclusions
        for entry in pour_exclusions(data, layers):
            shape, status = _shape_geometry(entry["shape"])
            zones.append(Zone(entry["id"], None, tuple(entry["layers"]), shape,
                              keepout={"copperpour": "not_allowed"},
                              status=status, name=entry.get("name", "")))
    parts = []
    for part in data.get("parts", []):
        record = dict(part)
        record.setdefault("reference", record.get("id", ""))
        record.setdefault("library", record.get("footprint", ""))
        parts.append(record)
    context = data.get("project_context")
    if context is not None:
        from .constraints import validate_project_context
        validate_project_context(context)
    return Board(
        path=path,
        schema="pcb-geometry/1",
        layers=layers,
        copper_layers=copper_layers,
        nets=nets,
        parts=parts,
        pads=pads,
        tracks=tracks,
        vias=vias,
        zones=zones,
        copper=copper + fills,
        silk=[],
        outline=outline,
        outline_closed=outline is not None,
        holes=holes,
        net_ties=[],
        approximations=([outline_status] if outline_status != "exact" else [])
                       + (["arc track centerline uses bounded tessellation"] if any(t.arc for t in tracks) else []),
        # The search aliases are not native project rules. Keep the original
        # board setup distinct when checking an imported routing candidate.
        rules=dict(context["board_rules"] if context is not None else data.get("rules", {})),
        project_context=context,
        stackup=list(data.get("stackup", [])) if isinstance(data.get("stackup", []), list) else [],
        thickness_mm=_mm(data.get("thickness_mm", 0.0)),
        material=str(data.get("material", "")),
        constraints_fingerprint=(
            str(data["constraints_fingerprint"])
            if isinstance(data.get("constraints_fingerprint"), str)
            else None
        ),
    )


def _from_kicad(tree: list, path: Path) -> Board:
    board_version = _node_int(tree, "version", 0)
    layers_node = sexpr.child(tree, "layers")
    layers = []
    if layers_node is not None:
        for entry in layers_node[1:]:
            if isinstance(entry, list) and len(entry) >= 2:
                name = str(entry[1])
                if name.endswith(COPPER_SUFFIX):
                    layers.append(name)
    if not layers:
        layers = ["F.Cu", "B.Cu"]
    copper_layers = tuple(layers)
    nets = {}
    for node in sexpr.child_all(tree, "net"):
        if len(node) >= 3:
            nets[str(node[1])] = str(node[2])
    net_names = tuple(dict.fromkeys(nets.values()))
    parts = []
    pads: list[Pad] = []
    net_ties: list[NetTie] = []
    tracks: list[Track] = []
    vias: list[Via] = []
    zones: list[Zone] = []
    copper: list[CopperObject] = []
    holes: list[Hole] = []
    silk: list[SilkItem] = []
    unsupported: list[str] = []
    approximations: list[str] = []
    outline_segments: list[pcb.Seg] = []
    bounded_pads = 0

    for node in tree[1:]:
        if not isinstance(node, list) or not node:
            continue
        tag = node[0]
        try:
            if tag == "footprint":
                at = sexpr.floats(node, "at")
                if len(at) < 2:
                    unsupported.append("footprint without position")
                    continue
                origin = (_mm(at[0]), _mm(at[1]))
                angle = float(at[2]) if len(at) > 2 else 0.0
                reference = pcb._property(node, "Reference")
                value = pcb._property(node, "Value")
                library = str(node[1]) if len(node) > 1 else ""
                attrs = [str(entry) for attr in sexpr.child_all(node, "attr") for entry in attr[1:]]
                footprint_defaults = {
                    "zone_connect": _node_int(node, "zone_connect", -1),
                    "thermal_gap": _node_optional_mm(node, "thermal_gap"),
                    "thermal_bridge_width": _node_optional_mm(node, "thermal_bridge_width"),
                    "clearance": _node_optional_mm(node, "clearance"),
                    "mask_margin": _node_optional_mm(node, "solder_mask_margin"),
                }
                groups = []
                tie_node = sexpr.child(node, "net_tie_pad_groups")
                if tie_node is not None:
                    for entry in tie_node[1:]:
                        if isinstance(entry, str):
                            groups.append(tuple(part.strip() for part in entry.split(",") if part.strip()))
                if groups:
                    net_ties.append(NetTie(reference, tuple(groups)))
                parts.append({
                    "id": reference,
                    "reference": reference,
                    "uuid": str(sexpr.value(node, "uuid", "")),
                    "library": library,
                    "value": value,
                    "layer": str(sexpr.value(node, "layer", "F.Cu")),
                    "at": list(origin),
                    "angle": angle,
                    "attrs": attrs,
                    "dnp": sexpr.flag(node, "dnp"),
                    "on_board": not any("exclude_from_board" in value.casefold() for value in attrs),
                    "zone_connect": footprint_defaults["zone_connect"],
                    "thermal_gap": footprint_defaults["thermal_gap"],
                    "thermal_bridge_width": footprint_defaults["thermal_bridge_width"],
                })
                for child in node[1:]:
                    if not isinstance(child, list) or not child:
                        continue
                    if child[0] == "pad":
                        pad = _pad_from_kicad(
                            child, reference, origin, angle, copper_layers, nets,
                            approximations, unsupported, footprint_defaults,
                        )
                        if pad is not None:
                            pads.append(pad)
                            if pad.status == "bounded":
                                bounded_pads += 1
                            if pad.geometry is not None and pad.pad_type != "np_thru_hole":
                                copper.append(CopperObject(pad.id, "pad", pad.net, pad.layers, pad.geometry,
                                                            part=pad.part, pad=pad.number, status=pad.status,
                                                            pad_type=pad.pad_type, size=pad.size,
                                                            local_clearance=pad.local_clearance))
                            if pad.drill_geometry is not None:
                                holes.append(Hole(pad.id, pad.drill_geometry, pad.plated, pad.at,
                                                  pad.drill_mm, abs(pad.drill_size_mm[0]-pad.drill_size_mm[1]) > TOL,
                                                  size_mm=pad.drill_size_mm))
                    elif child[0] == "zone":
                        local = _zone_from_kicad(child, nets, copper_layers, unsupported, approximations)
                        placement = sexpr.child(child, "placement")
                        if (local is None or not local.is_keepout or local.net or local.fills
                                or (placement and sexpr.value(placement, "enabled", "no") != "no")
                                or local.keepout.get("footprints", "allowed") not in ("allowed", "not_allowed")
                                or not local.id or not local.layers
                                or not 0 < board_version < 20260616):
                            unsupported.append(f"{reference}: unsupported footprint-local zone or placement rule")
                            continue
                        # KiCad 10.0 and earlier store these vertices in the
                        # PCB frame, unlike the adjacent pads and fp_* shapes.
                        local.outline = _embedded_keepout_contour(child)
                        if local.outline is None or local.outline.is_empty or not local.outline.is_valid:
                            unsupported.append(f"{reference}: invalid or unsupported footprint-local keepout contour")
                            continue
                        local.owner_footprint = reference
                        if sexpr.child_all(sexpr.child(sexpr.child(child, "polygon"), "pts"), "arc"):
                            local.status = "bounded"
                            approximations.append(f"{reference}: circular keepout is conservatively circumscribed")
                        zones.append(local)
                    elif child[0] in ("fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve"):
                        layer = str(sexpr.value(child, "layer", ""))
                        if layer.endswith(COPPER_SUFFIX):
                            sub: list[str] = []
                            geometry = _graphic_geometry(child, origin, angle, sub)
                            if geometry is not None:
                                copper.append(CopperObject(f"{reference}:graphic:{sexpr.value(child, 'uuid', '')}",
                                                           "copper_graphic", None, (layer,), geometry,
                                                           part=reference, status="bounded" if sub else "exact"))
                                approximations.extend(f"{reference}: {item}" for item in sub)
                        elif layer in ("F.SilkS", "B.SilkS"):
                            item = _silk_item(child, reference, origin, angle, layer, len(silk))
                            if item is not None:
                                silk.append(item)
                        elif layer.endswith(COPPER_SUFFIX):
                            item = _silk_item(child, reference, origin, angle, layer, len(silk))
                            if item is not None and item.geometry is not None:
                                copper.append(CopperObject(
                                    f"{reference}:coppertext:{sexpr.value(child, 'uuid', '')}",
                                    "copper_graphic", None, (layer,), item.geometry,
                                    part=reference, status="bounded",
                                ))
                                approximations.append(f"{reference}: copper text uses an approximate bounding geometry")
                    elif child[0] == "fp_text":
                        layer = str(sexpr.value(child, "layer", ""))
                        if layer in ("F.SilkS", "B.SilkS"):
                            item = _silk_item(child, reference, origin, angle, layer, len(silk))
                            if item is not None:
                                silk.append(item)
                        elif layer.endswith(COPPER_SUFFIX):
                            item = _silk_item(child, reference, origin, angle, layer, len(silk))
                            if item is not None and item.geometry is not None:
                                copper.append(CopperObject(
                                    f"{reference}:coppertext:{sexpr.value(child, 'uuid', '')}",
                                    "copper_graphic", None, (layer,), item.geometry,
                                    part=reference, status="bounded",
                                ))
                                approximations.append(f"{reference}: copper text uses an approximate bounding geometry")
            elif tag in ("segment", "arc"):
                start = sexpr.floats(node, "start")
                end = sexpr.floats(node, "end")
                width = _mm(sexpr.value(node, "width", 0.0))
                layer = str(sexpr.value(node, "layer", ""))
                if len(start) >= 2 and len(end) >= 2 and width > 0:
                    if tag == "arc":
                        mid = sexpr.floats(node, "mid")
                        if len(mid) != 2:
                            raise ValueError("native circular track arc requires a midpoint")
                        geometry = track_copper({"a":start[:2],"mid":mid,"b":end[:2],"width_mm":width})
                        status = "bounded"
                        approximations.append("arc track centerline uses bounded tessellation")
                    else:
                        geometry = LineString([(_mm(start[0]), _mm(start[1])), (_mm(end[0]), _mm(end[1]))]).buffer(
                            width / 2, quad_segs=16)
                        status = "exact"
                    track = Track(str(sexpr.value(node, "uuid", "")), pcb._net_name(node, nets), layer, width,
                                  _safe(geometry), status=status, arc=tag == "arc")
                    tracks.append(track)
                    if track.geometry is not None:
                        copper.append(CopperObject(track.id, "track", track.net, (track.layer,), track.geometry,
                                                    status=track.status))
            elif tag == "via":
                at = sexpr.floats(node, "at")
                if len(at) < 2:
                    continue
                size = _mm(sexpr.value(node, "size", 0.0))
                drill = _mm(sexpr.value(node, "drill", 0.0))
                via_layers = _layer_range([str(value) for value in sexpr.values(node, "layers")], copper_layers)
                if size <= 0 or drill <= 0 or not via_layers:
                    unsupported.append(f"via {sexpr.value(node, 'uuid', '')} has invalid geometry")
                    continue
                at = (_mm(at[0]), _mm(at[1]))
                via = Via(str(sexpr.value(node, "uuid", "")), pcb._net_name(node, nets), at, size, drill,
                          via_layers, Point(at).buffer(size / 2, quad_segs=48),
                          Point(at).buffer(drill / 2, quad_segs=48))
                vias.append(via)
                if via.geometry is not None:
                    copper.append(CopperObject(via.id, "via", via.net, via.layers, via.geometry))
                if via.drill_geometry is not None:
                    holes.append(Hole(via.id, via.drill_geometry, True, via.at, via.drill, False))
            elif tag == "zone":
                source = _zone_from_kicad(node, nets, copper_layers, unsupported, approximations)
                if source is not None:
                    zones.append(source)
                    for index, fill in enumerate(source.fills):
                        fill_layer = source.fill_layers[index] if index < len(source.fill_layers) else ""
                        layers = (fill_layer,) if fill_layer else source.layers
                        copper.append(CopperObject(f"{source.id}:fill:{index}", "zone", source.net,
                                                   layers, fill, status=source.status))
            elif tag in ("gr_line", "gr_rect", "gr_circle", "gr_arc", "gr_poly", "gr_curve"):
                layer = str(sexpr.value(node, "layer", ""))
                if layer == "Edge.Cuts":
                    outline_segments.extend(_edge_segments(node))
                elif layer.endswith(COPPER_SUFFIX):
                    sub = []
                    geometry = _graphic_geometry(node, (0, 0), 0.0, sub)
                    if geometry is not None:
                        copper.append(CopperObject(str(sexpr.value(node, "uuid", "")), "copper_graphic", None,
                                                   (layer,), geometry, status="bounded" if sub else "exact"))
                        approximations.extend(sub)
                elif layer in ("F.SilkS", "B.SilkS"):
                    item = _silk_item(node, None, (0, 0), 0.0, layer, len(silk))
                    if item is not None:
                        silk.append(item)
            elif tag == "gr_text":
                layer = str(sexpr.value(node, "layer", ""))
                if layer in ("F.SilkS", "B.SilkS"):
                    item = _silk_item(node, None, (0, 0), 0.0, layer, len(silk))
                    if item is not None:
                        silk.append(item)
                elif layer.endswith(COPPER_SUFFIX):
                    item = _silk_item(node, None, (0, 0), 0.0, layer, len(silk))
                    if item is not None and item.geometry is not None:
                        copper.append(CopperObject(
                            f"board:coppertext:{sexpr.value(node, 'uuid', '')}",
                            "copper_graphic", None, (layer,), item.geometry,
                            status="bounded",
                        ))
                        approximations.append("copper text uses an approximate bounding geometry")
        except Exception as error:
            unsupported.append(f"{tag}: {error}")

    if bounded_pads:
        approximations.append(f"{bounded_pads} rounded or custom pads use bounded polygon geometry")
    net_names = tuple(sorted({
        item.net for item in [*pads, *tracks, *vias, *zones]
        if item.net
    }))
    outline, outline_closed = _outline_geometry(outline_segments, approximations, unsupported)
    rules = {}
    stackup = []
    material = ""
    thickness = 0.0
    general = sexpr.child(tree, "general")
    if general is not None:
        general_thickness = sexpr.floats(general, "thickness")
        if general_thickness:
            thickness = _mm(general_thickness[0])
    setup = sexpr.child(tree, "setup")
    if setup is not None:
        mask_margin = sexpr.floats(setup, "pad_to_mask_clearance")
        if mask_margin:
            rules["pad_to_mask_clearance"] = _mm(mask_margin[0])
        bridges = sexpr.value(setup, "allow_soldermask_bridges_in_footprints", "")
        rules["allow_soldermask_bridges_in_footprints"] = str(bridges).lower() in ("yes", "true")
        stack_node = sexpr.child(setup, "stackup")
        if stack_node is not None:
            for entry in sexpr.child_all(stack_node, "layer"):
                if len(entry) < 2:
                    continue
                layer_name = str(entry[1])
                layer_type = str(sexpr.value(entry, "type", ""))
                plies = []
                current = {}
                for element in entry[2:]:
                    if element == "addsublayer":
                        if current:
                            plies.append(current)
                        current = {}
                    elif isinstance(element, list) and len(element) > 1:
                        if element[0] in ("thickness", "epsilon_r", "loss_tangent"):
                            current[element[0]] = _mm(element[1])
                        elif element[0] == "material":
                            current["material"] = str(element[1])
                if current:
                    plies.append(current)
                layer_thickness = sum(p.get("thickness", 0.0) for p in plies)
                layer_material = str(sexpr.value(entry, "material", ""))
                stackup.append({
                    "name": layer_name,
                    "type": layer_type,
                    "thickness_mm": layer_thickness,
                    "material": layer_material,
                    "plies": plies,
                })
                if layer_material and not material and "copper" not in layer_type.casefold():
                    material = layer_material
            if not thickness and stackup:
                thickness = round(sum(item["thickness_mm"] for item in stackup), 6)
    # Net-tie groups bridge pads even when their copper is not geometrically
    # contiguous in the file; this is the documented KiCad footprint contract.
    for tie in net_ties:
        for group in tie.groups:
            members = [pad for pad in pads if pad.part == tie.part and pad.number in group]
            if len(members) < 2:
                unsupported.append(f"net tie {tie.part} group has fewer than two pads")
    return Board(
        path=path,
        schema="kicad-pcb",
        layers=tuple(layers),
        copper_layers=copper_layers,
        nets=net_names,
        parts=parts,
        pads=pads,
        tracks=tracks,
        vias=vias,
        zones=zones,
        copper=copper,
        silk=silk,
        outline=outline,
        outline_closed=outline_closed,
        holes=holes,
        net_ties=net_ties,
        unsupported=unsupported,
        approximations=list(dict.fromkeys(approximations)),
        rules=rules,
        stackup=stackup,
        thickness_mm=thickness,
        material=material,
        constraints_fingerprint=None,
    )


def _edge_segments(node) -> list[pcb.Seg]:
    prims = pcb._shape_prims(node, 0.0, 0.0, 0.0)
    result = []
    for prim in prims:
        if isinstance(prim, pcb.Seg):
            result.append(pcb.Seg(prim.a, prim.b, 0.0))
        elif isinstance(prim, pcb.Poly):
            result.extend(pcb.Seg(prim.points[i], prim.points[i + 1], 0.0) for i in range(len(prim.points) - 1))
            if prim.closed and len(prim.points) > 2:
                result.append(pcb.Seg(prim.points[-1], prim.points[0], 0.0))
    return [segment for segment in result if math.dist(segment.a, segment.b) > TOL]


def _outline_geometry(segments: list[pcb.Seg], approximations: list[str],
                      unsupported: list[str]) -> tuple[BaseGeometry | None, bool]:
    if not segments:
        unsupported.append("board outline is absent")
        return None, False
    loops, closed = pcb._outline_loops(segments)
    if not loops:
        bounds = [min(min(segment.a[0], segment.b[0]) for segment in segments),
                  min(min(segment.a[1], segment.b[1]) for segment in segments),
                  max(max(segment.a[0], segment.b[0]) for segment in segments),
                  max(max(segment.a[1], segment.b[1]) for segment in segments)]
        unsupported.append("board outline has no closed loop; bounding-box fallback used")
        approximations.append("board outline fallback is the edge bounding box")
        return _rect(bounds), False
    roles = pcb._outline_roles(loops)
    polygons = []
    for index, loop in enumerate(loops):
        if roles.get(index) != "outer":
            continue
        from .geom import point_in_poly
        holes = [
            other for other_index, other in enumerate(loops)
            if roles.get(other_index) == "hole" and point_in_poly(other[0], loop)
        ]
        polygon = _polygon(loop, holes)
        if polygon is not None:
            polygons.append(polygon)
    merged = _union(polygons)
    if not isinstance(merged, (Polygon, MultiPolygon)) or merged.area <= TOL:
        unsupported.append("board outline is not a valid closed polygon")
        return None, False
    if not closed:
        unsupported.append("board outline is open; boundary checks are conservative")
    if any(abs(segment.a[0] - segment.b[0]) > TOL and abs(segment.a[1] - segment.b[1]) > TOL for segment in segments):
        approximations.append("diagonal edge geometry is exact; curved edge tessellation remains bounded")
    approximations.append("curved board edges are tessellated")
    return merged, closed


def _zone_from_kicad(node, nets, layers, unsupported, approximations) -> Zone | None:
    points = _points(sexpr.child(node, "polygon"))
    keepout_node = sexpr.child(node, "keepout")
    restrictions = {}
    if keepout_node is not None:
        for entry in keepout_node[1:]:
            if isinstance(entry, list) and len(entry) >= 2:
                restrictions[str(entry[0])] = str(entry[1])
    layer_values = [str(value) for value in sexpr.values(node, "layers")]
    single = sexpr.value(node, "layer")
    if single:
        layer_values.append(str(single))
    zone_layers = _copper_layers(layer_values, layers) or tuple(layers)
    outline = _polygon(points)
    net = pcb._net_name(node, nets) or None
    fills = []
    fill_layers = []
    for fill in sexpr.child_all(node, "filled_polygon"):
        fill_points = _points(fill)
        fill_layer = str(sexpr.value(fill, "layer", ""))
        if fill_layer and fill_layer not in zone_layers:
            zone_layers = tuple(dict.fromkeys((*zone_layers, fill_layer)))
        geometry = zone_contours.decode(fill_points)
        if geometry is not None:
            fills.append(geometry)
            fill_layers.append(fill_layer or (zone_layers[0] if zone_layers else ""))
    if fills:
        approximations.append(f"zone {sexpr.value(node, 'uuid', '')} uses stored filled copper")
    fill = sexpr.child(node, "fill")
    connect = sexpr.child(node, "connect_pads")
    connect_mode = ""
    connect_clearance = 0.0
    if connect is not None:
        if len(connect) > 1 and isinstance(connect[1], str):
            connect_mode = connect[1]
        for entry in connect[1:]:
            if isinstance(entry, list) and entry and entry[0] == "clearance" and len(entry) > 1:
                connect_clearance = _mm(entry[1])
    pad_connection = {
        "no": 0, "thermal": 1, "yes": 2, "solid": 2, "thru_hole_only": 3,
    }.get(connect_mode.lower(), 1)
    island_mode = _node_int(fill, "island_removal_mode", 0) if fill is not None else 0
    island_threshold = _node_optional_mm(fill, "island_removal_area_threshold", 0.0) if fill is not None else 0.0
    return Zone(
        id=str(sexpr.value(node, "uuid", "")),
        net=net,
        layers=zone_layers,
        outline=outline,
        fills=fills,
        fill_layers=fill_layers,
        keepout=restrictions,
        priority=_node_int(node, "priority", 0),
        connect_pads=connect_mode,
        pad_connection=pad_connection,
        connect_clearance=connect_clearance,
        thermal_gap=_mm(sexpr.value(fill, "thermal_gap", 0.0)) if fill is not None else 0.0,
        thermal_bridge=_mm(sexpr.value(fill, "thermal_bridge_width", 0.0)) if fill is not None else 0.0,
        island_removal_mode=island_mode,
        island_removal_area_threshold=island_threshold or 0.0,
        min_thickness=_mm(sexpr.value(node, "min_thickness", 0.0)),
        status="stored_fill" if fills else "unfilled",
        name=str(sexpr.value(node, "name", "")),
    )


def load(path) -> Board:
    path = Path(path)
    if path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(path)
        if resolution.board is None:
            raise ValueError("project has no board")
        path = resolution.board
    if path.suffix.lower() == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return _from_pcb_geometry(data, path)
    if path.suffix.lower() != ".kicad_pcb":
        raise ValueError("PCB model requires .kicad_pcb, .kicad_pro or pcb-geometry/1 JSON")
    tree = sexpr.parse_file(path)
    if sexpr.tag(tree) != "kicad_pcb":
        raise ValueError(f"not a KiCad PCB: {path}")
    return _from_kicad(tree, path)


def board_summary(board: Board) -> dict:
    return {
        "schema": SCHEMA,
        "source_schema": board.schema,
        "path": str(board.path),
        "layers": list(board.layers),
        "nets": len(board.nets),
        "parts": len(board.parts),
        "pads": len(board.pads),
        "tracks": len(board.tracks),
        "vias": len(board.vias),
        "zones": len(board.zones),
        "filled_zone_objects": sum(1 for item in board.copper if item.kind == "zone"),
        "holes": len(board.holes),
        "net_ties": len(board.net_ties),
        "outline_closed": board.outline_closed,
        "unsupported": list(board.unsupported),
        "approximations": list(board.approximations),
    }
