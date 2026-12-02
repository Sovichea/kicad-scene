"""Dependency-free extraction of copper geometry from native KiCad boards.

This is intentionally a small reader, not a second EDA engine.  It reads the
actual ``.kicad_pcb`` primitives that the pattern generators wrote and exposes
the lengths, widths, via barrels and stackup spacing needed by the analytical
and SPICE models.  It never guesses copper from a bounding box.
"""

from __future__ import annotations

import math
import sys
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from kicad_scene import sexpr  # noqa: E402

COPPER_RESISTIVITY = 1.72e-8  # ohm metre at 20 C
COPPER_TCR = 0.00393  # 1/K
MU0 = 4 * math.pi * 1e-7
C0 = 299_792_458.0


@dataclass(frozen=True)
class Track:
    start: tuple[float, float]
    end: tuple[float, float]
    width: float
    layer: str
    net: str

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)


@dataclass(frozen=True)
class Via:
    at: tuple[float, float]
    size: float
    drill: float
    layers: tuple[str, ...]
    net: str


@dataclass(frozen=True)
class Pad:
    number: str
    at: tuple[float, float]
    size: tuple[float, float]
    net: str
    layers: tuple[str, ...]


@dataclass(frozen=True)
class Footprint:
    ref: str
    library: str
    at: tuple[float, float]
    rotation: float
    pads: dict[str, Pad]


@dataclass(frozen=True)
class Zone:
    net: str
    layer: str
    outline: list[tuple[float, float]]
    holes: list[list[tuple[float, float]]]


@dataclass(frozen=True)
class Board:
    path: Path
    tracks: list[Track]
    vias: list[Via]
    footprints: dict[str, Footprint]
    stackup: dict[str, float]
    nets: dict[str, int]
    zones: list[Zone]
    outline: list[tuple[float, float]]

    def tracks_for(self, net: str) -> list[Track]:
        return [track for track in self.tracks if track.net == net]

    def vias_for(self, net: str) -> list[Via]:
        return [via for via in self.vias if via.net == net]

    def dielectric_height(self, from_layer: str = "F.Cu", to_layer: str = "B.Cu") -> float:
        order = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
        if from_layer not in order or to_layer not in order:
            return self.stackup.get("dielectric_total", 1.5)
        i, j = sorted((order.index(from_layer), order.index(to_layer)))
        total = 0.0
        for layer in order[i:j]:
            total += self.stackup.get(f"{layer}_to_next", 0.0)
        return total


def _floats(node, name: str) -> tuple[float, ...]:
    return sexpr.floats(node, name)


def _at(node) -> tuple[float, float]:
    values = _floats(node, "at")
    return (values[0], values[1]) if len(values) >= 2 else (0.0, 0.0)


def _rotation(node) -> float:
    values = _floats(node, "at")
    return values[2] if len(values) >= 3 else 0.0


def _rotate(point: tuple[float, float], degrees: float) -> tuple[float, float]:
    angle = math.radians(degrees)
    x, y = point
    return (x * math.cos(angle) - y * math.sin(angle),
            x * math.sin(angle) + y * math.cos(angle))


def parse_board(path: str | Path) -> Board:
    path = Path(path)
    root = sexpr.parse_file(path)
    nets = {}
    for node in sexpr.find_all(root, "net"):
        if len(node) >= 3:
            nets[str(node[2])] = int(node[1])
    tracks = []
    for node in sexpr.find_all(root, "segment"):
        start = _floats(node, "start")
        end = _floats(node, "end")
        width = _floats(node, "width")
        layer = sexpr.value(node, "layer", "")
        net = sexpr.value(node, "net", "")
        if len(start) >= 2 and len(end) >= 2 and width:
            tracks.append(Track((start[0], start[1]), (end[0], end[1]), width[0], str(layer), str(net)))
    vias = []
    for node in sexpr.find_all(root, "via"):
        at = _at(node)
        size = _floats(node, "size")
        drill = _floats(node, "drill")
        layers = tuple(str(item) for item in sexpr.values(node, "layers"))
        net = sexpr.value(node, "net", "")
        vias.append(Via(at, size[0] if size else 0.0, drill[0] if drill else 0.0, layers, str(net)))
    footprints = {}
    for node in sexpr.find_all(root, "footprint"):
        ref = ""
        for prop in sexpr.child_all(node, "property"):
            if len(prop) >= 3 and prop[1] == "Reference":
                ref = str(prop[2])
        if not ref:
            for text in sexpr.child_all(node, "fp_text"):
                if len(text) >= 3 and text[1] == "reference":
                    ref = str(text[2])
        at = _at(node)
        rotation = _rotation(node)
        pads = {}
        for pad in sexpr.child_all(node, "pad"):
            number = str(pad[1]) if len(pad) > 1 else ""
            pad_at = _at(pad)
            size = _floats(pad, "size")
            net = sexpr.value(pad, "net", "")
            layers = tuple(str(item) for item in sexpr.values(pad, "layers"))
            absolute = (at[0] + _rotate(pad_at, rotation)[0], at[1] + _rotate(pad_at, rotation)[1])
            pads[number] = Pad(number, absolute, (size[0], size[1]) if size else (0.0, 0.0), str(net), layers)
        footprints[ref] = Footprint(ref, str(sexpr.value(node, "footprint", "")), at, rotation, pads)
    zones = []
    for node in sexpr.find_all(root, "zone"):
        net = sexpr.value(node, "net_name", sexpr.value(node, "net", ""))
        layer = sexpr.value(node, "layer", "")
        polygons = []
        for polygon in sexpr.child_all(node, "polygon"):
            pts = sexpr.find(polygon, "pts")
            if pts:
                polygons.append([(float(xy[1]), float(xy[2])) for xy in sexpr.child_all(pts, "xy")])
        outline = polygons[0] if polygons else []
        holes = polygons[1:]
        for filled in sexpr.child_all(node, "filled_polygon"):
            pts = sexpr.find(filled, "pts")
            if pts and not outline:
                outline = [(float(xy[1]), float(xy[2])) for xy in sexpr.child_all(pts, "xy")]
        zones.append(Zone(str(net), str(layer), outline, holes))
    segments = []
    for node in sexpr.find_all(root, "gr_line"):
        if str(sexpr.value(node, "layer", "")) != "Edge.Cuts":
            continue
        start = _floats(node, "start")
        end = _floats(node, "end")
        if len(start) >= 2 and len(end) >= 2:
            segments.append(((start[0], start[1]), (end[0], end[1])))
    outline = []
    if segments:
        current = segments[0][0]
        outline = [current]
        remaining = list(segments)
        while remaining:
            match = None
            for index, (start, end) in enumerate(remaining):
                if math.dist(start, current) < 1e-6:
                    match = (index, end)
                    break
                if math.dist(end, current) < 1e-6:
                    match = (index, start)
                    break
            if match is None:
                break
            index, current = match
            remaining.pop(index)
            if math.dist(current, outline[0]) < 1e-6:
                break
            outline.append(current)
        if len(outline) < 3:
            xs = [x for segment in segments for x, _ in segment]
            ys = [y for segment in segments for _, y in segment]
            outline = [(min(xs), min(ys)), (max(xs), min(ys)), (max(xs), max(ys)), (min(xs), max(ys))]
    stackup: dict[str, float] = {}
    stack = sexpr.find(root, "stackup")
    if stack:
        copper_order = ["F.Cu", "In1.Cu", "In2.Cu", "In3.Cu", "In4.Cu", "B.Cu"]
        current = None
        for layer in sexpr.child_all(stack, "layer"):
            name = str(layer[1]) if len(layer) > 1 else ""
            thickness = _floats(layer, "thickness")
            if name in copper_order:
                current = name
                stackup[f"{name}_thickness"] = thickness[0] if thickness else 0.0
            elif name.startswith("dielectric") and current and thickness:
                following = copper_order[copper_order.index(current) + 1]
                stackup[f"{current}_to_next"] = thickness[0]
                stackup[f"{following}_from_previous"] = thickness[0]
        stackup["dielectric_total"] = sum(
            stackup.get(f"{name}_to_next", 0.0) for name in copper_order[:-1]
        )
    return Board(path, tracks, vias, footprints, stackup, nets, zones, outline)


def shortest_path(board: Board, net: str, start: tuple[float, float],
                  end: tuple[float, float]) -> list[Track]:
    """Shortest copper path along a net, using actual track endpoints."""
    import heapq

    tracks = board.tracks_for(net)
    nodes = set()
    for track in tracks:
        nodes.add(track.start)
        nodes.add(track.end)
    if not nodes:
        raise RuntimeError(f"net {net} has no tracks")

    def nearest(point: tuple[float, float]) -> tuple[float, float]:
        if point in nodes:
            return point
        return min(nodes, key=lambda candidate: math.dist(candidate, point))

    source, target = nearest(start), nearest(end)
    adjacency: dict[tuple[float, float], list[tuple[tuple[float, float], float, Track]]] = {node: [] for node in nodes}
    for track in tracks:
        adjacency[track.start].append((track.end, track.length, track))
        adjacency[track.end].append((track.start, track.length, track))
    distances = {source: 0.0}
    previous: dict[tuple[float, float], tuple[tuple[float, float], Track]] = {}
    queue = [(0.0, source)]
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances.get(node):
            continue
        if node == target:
            break
        for neighbour, weight, track in adjacency[node]:
            new_distance = distance + weight
            if new_distance < distances.get(neighbour, float("inf")):
                distances[neighbour] = new_distance
                previous[neighbour] = (node, track)
                heapq.heappush(queue, (new_distance, neighbour))
    if target not in distances:
        raise RuntimeError(f"no {net} path from {source} to {target}")
    path = []
    node = target
    while node != source:
        parent, track = previous[node]
        path.append(track)
        node = parent
    path.reverse()
    return path


def trace_resistance(length_mm: float, width_mm: float, thickness_mm: float,
                     temperature_c: float = 20.0) -> float:
    area = (width_mm * 1e-3) * (thickness_mm * 1e-3)
    rho = COPPER_RESISTIVITY * (1.0 + COPPER_TCR * (temperature_c - 20.0))
    return rho * (length_mm * 1e-3) / area


def microstrip_z0(width_mm: float, height_mm: float, er: float = 4.4,
                  thickness_mm: float = 0.035) -> tuple[float, float]:
    """Hammerstad-Jensen microstrip Z0 and effective permittivity."""
    w = width_mm / height_mm
    t = thickness_mm / height_mm
    if w <= 0 or height_mm <= 0:
        return (0.0, 1.0)
    # Hammerstad's thick-metal correction.
    du = t / math.pi * math.log(1 + 4 * math.e / (t * (1 / math.tanh(math.sqrt(6.517 * w))) ** 2))
    w_eff = w + du
    a = 1 + 1 / 49 * math.log((w_eff ** 4 + (w_eff / 52) ** 2) / (w_eff ** 4 + 0.432)) + 1 / 18.7 * math.log(1 + (w_eff / 18.1) ** 3)
    b = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    eeff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / w_eff) ** (-a * b)
    if w_eff <= 1:
        z0 = 60 / math.sqrt(eeff) * math.log(8 / w_eff + w_eff / 4)
    else:
        z0 = 120 * math.pi / (math.sqrt(eeff) * (w_eff + 1.393 + 0.667 * math.log(w_eff + 1.444)))
    return (z0, eeff)


def microstrip_inductance_per_mm(width_mm: float, height_mm: float, er: float = 4.4,
                                 thickness_mm: float = 0.035) -> float:
    z0, eeff = microstrip_z0(width_mm, height_mm, er, thickness_mm)
    velocity = C0 / math.sqrt(eeff)
    return z0 / velocity * 1e-3  # H per mm


def via_inductance(height_mm: float, diameter_mm: float) -> float:
    h = height_mm * 1e-3
    d = max(diameter_mm, 1e-6) * 1e-3
    return MU0 * h / (2 * math.pi) * (math.log(4 * h / d) + 1.0)


def loop_area(length_mm: float, height_mm: float) -> float:
    """Projected loop area in mm^2 for a trace over a plane."""
    return length_mm * height_mm
