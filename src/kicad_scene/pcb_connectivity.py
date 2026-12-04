"""Physical copper connectivity for canonical PCB models.

This module deliberately does not use assigned net names as an electrical
assumption.  It unions copper objects that physically touch on a shared layer,
bridges plated through-holes and vias across their declared layers, applies
explicit net-tie groups, and then derives opens and shorts from the resulting
components.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256

from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.strtree import STRtree

from .pcb_model import Board, CopperObject, Pad

SCHEMA = "kicad-scene-pcb-connectivity/1"
TOL = 1e-6


class UnionFind:
    def __init__(self):
        self.parent: dict[tuple[str, str], tuple[str, str]] = {}

    def add(self, node: tuple[str, str]) -> tuple[str, str]:
        self.parent.setdefault(node, node)
        return node

    def root(self, node: tuple[str, str]) -> tuple[str, str]:
        self.add(node)
        while self.parent[node] != node:
            self.parent[node] = self.parent[self.parent[node]]
            node = self.parent[node]
        return node

    def union(self, first: tuple[str, str], second: tuple[str, str]) -> None:
        a, b = self.root(first), self.root(second)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


def _finding_id(prefix: str, values) -> str:
    return sha256(repr((prefix, tuple(sorted(values)))).encode()).hexdigest()[:20]


@dataclass(slots=True)
class PhysicalComponent:
    root: tuple[str, str]
    objects: set[str] = field(default_factory=set)
    layers: set[str] = field(default_factory=set)
    nets: set[str] = field(default_factory=set)
    terminals: set[str] = field(default_factory=set)


@dataclass(slots=True)
class NetResult:
    name: str
    terminals: list[str]
    components: list[list[str]]
    required: int
    completed: int
    missing: int
    status: str


@dataclass(slots=True)
class ConnectivityResult:
    board: Board
    components: list[PhysicalComponent]
    nets: dict[str, NetResult]
    shorts: list[dict]
    opens: list[dict]
    unsupported: list[str]

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA,
            "source": str(self.board.path),
            "summary": {
                "copper_objects": len(self.board.copper_objects()),
                "components": len(self.components),
                "nets": len(self.nets),
                "open_nets": sum(1 for net in self.nets.values() if net.missing),
                "shorts": len(self.shorts),
                "unsupported": len(self.unsupported),
            },
            "nets": {
                name: {
                    "terminals": net.terminals,
                    "terminal_count": len(net.terminals),
                    "physical_components": net.components,
                    "component_count": len(net.components),
                    "required_connections": net.required,
                    "completed_connections": net.completed,
                    "missing_connections": net.missing,
                    "status": net.status,
                }
                for name, net in sorted(self.nets.items())
            },
            "shorts": self.shorts,
            "opens": self.opens,
            "unsupported": list(self.unsupported),
        }


def _geometry_kind(geometry) -> str:
    if isinstance(geometry, (Polygon, MultiPolygon)):
        return "area"
    if isinstance(geometry, GeometryCollection):
        return "collection"
    return "line"


def analyze(board: Board) -> ConnectivityResult:
    graph = UnionFind()
    objects = {item.id: item for item in board.copper_objects()}
    unsupported: list[str] = []
    object_nodes: dict[str, list[tuple[str, str]]] = defaultdict(list)
    for obj in objects.values():
        if obj.geometry is None:
            unsupported.append(f"copper object {obj.id} has no geometry")
            continue
        if not obj.layers:
            unsupported.append(f"copper object {obj.id} has no copper layer")
            continue
        # Copper text and decorative graphics are fabrication copper for
        # clearance and fill, but they are not electrical connectivity items.
        if obj.kind == "copper_graphic":
            continue
        for layer in obj.layers:
            node = graph.add((obj.id, layer))
            object_nodes[obj.id].append(node)
        for node in object_nodes[obj.id][1:]:
            graph.union(object_nodes[obj.id][0], node)

    # Same-layer physical contact, independent of assigned net.
    by_layer: dict[str, list[CopperObject]] = defaultdict(list)
    for obj in objects.values():
        if obj.geometry is None:
            continue
        for layer in obj.layers:
            by_layer[layer].append(obj)
    contacts = set()
    for layer, entries in sorted(by_layer.items()):
        tree = STRtree([entry.geometry for entry in entries])
        for index, first in enumerate(entries):
            search = first.geometry.buffer(TOL * 4)
            for other_index in tree.query(search, predicate="intersects"):
                other_index = int(other_index)
                if other_index <= index:
                    continue
                second = entries[other_index]
                if first.id == second.id:
                    continue
                if first.geometry.distance(second.geometry) > TOL:
                    continue
                graph.union((first.id, layer), (second.id, layer))
                if first.net != second.net:
                    contacts.add(tuple(sorted((first.id, second.id))) + (layer,))
    # Explicit net-tie groups are intentional electrical bridges.
    allowed_pairs: set[tuple[str, str]] = set()
    for tie in board.net_ties:
        for group in tie.groups:
            members = [pad for pad in board.pads if pad.part == tie.part and pad.number in group]
            if len(members) < 2:
                unsupported.append(f"net tie {tie.part} group {group} has fewer than two pads")
                continue
            for pad in members[1:]:
                for layer in set(members[0].layers) & set(pad.layers):
                    graph.union((members[0].id, layer), (pad.id, layer))
                nets = {pad.net for pad in members if pad.net}
                for first in nets:
                    for second in nets:
                        if first != second:
                            allowed_pairs.add(tuple(sorted((first, second))))

    # Component aggregation.
    components: dict[tuple[str, str], PhysicalComponent] = {}
    for obj in objects.values():
        for node in object_nodes[obj.id]:
            root = graph.root(node)
            component = components.setdefault(root, PhysicalComponent(root))
            component.objects.add(obj.id)
            component.layers.add(node[1])
            if obj.net:
                component.nets.add(obj.net)
            if obj.kind == "pad" and obj.pad is not None:
                pass

    terminal_by_net: dict[str, list[Pad]] = defaultdict(list)
    terminal_component: dict[str, PhysicalComponent] = {}
    for pad in board.pads:
        if not pad.terminal:
            continue
        nodes = [node for node in object_nodes.get(pad.id, [])]
        if not nodes:
            unsupported.append(f"terminal pad {pad.id} has no copper node")
            continue
        root = graph.root(nodes[0])
        component = components.setdefault(root, PhysicalComponent(root))
        component.terminals.add(pad.id)
        terminal_component[pad.id] = component
        if pad.net:
            terminal_by_net[pad.net].append(pad)
    for root, component in components.items():
        for terminal in component.terminals:
            pad = next((item for item in board.pads if item.id == terminal), None)
            if pad is not None and pad.net:
                component.nets.add(pad.net)

    shorts = []
    reported = set()
    for component in sorted(components.values(), key=lambda item: item.root):
        nets = sorted(component.nets)
        if len(nets) < 2:
            continue
        if all(tuple(sorted(pair)) in allowed_pairs for pair in _pairs(nets)):
            continue
        key = (tuple(nets), tuple(sorted(component.objects)))
        if key in reported:
            continue
        reported.add(key)
        shorts.append({
            "id": _finding_id("short", [*nets, *sorted(component.objects)]),
            "nets": nets,
            "objects": sorted(component.objects),
            "layers": sorted(component.layers),
            "terminals": sorted(component.terminals),
            "position": _component_position(component, objects),
        })

    nets: dict[str, NetResult] = {}
    opens = []
    for name in sorted(terminal_by_net):
        pads = terminal_by_net[name]
        groups: dict[tuple[str, str], list[Pad]] = defaultdict(list)
        for pad in pads:
            component = terminal_component.get(pad.id)
            if component is None:
                continue
            groups[component.root].append(pad)
        ordered = [sorted(group, key=lambda pad: pad.id) for _, group in sorted(groups.items())]
        required = max(0, len(pads) - 1)
        completed = max(0, len(pads) - len(ordered))
        missing = required - completed
        status = "connected" if len(ordered) <= 1 else "open"
        nets[name] = NetResult(
            name=name,
            terminals=sorted(pad.id for pad in pads),
            components=[[pad.id for pad in group] for group in ordered],
            required=required,
            completed=completed,
            missing=missing,
            status=status,
        )
        if len(ordered) > 1:
            opens.append({
                "id": _finding_id("open", [name, *[pad.id for pad in pads]]),
                "net": name,
                "required_connections": required,
                "completed_connections": completed,
                "missing_connections": missing,
                "groups": [[pad.id for pad in group] for group in ordered],
                "terminals": sorted(pad.id for pad in pads),
            })

    for component in components.values():
        if not component.nets and component.objects:
            # Unassigned copper is reported by DRC as isolated copper, not as a
            # logical net open.
            pass

    return ConnectivityResult(board, sorted(components.values(), key=lambda item: item.root),
                              nets, sorted(shorts, key=lambda item: item["id"]),
                              sorted(opens, key=lambda item: item["id"]), sorted(dict.fromkeys(unsupported)))


def _pairs(values: list[str]) -> list[tuple[str, str]]:
    result = []
    for index, first in enumerate(values):
        for second in values[index + 1:]:
            result.append((first, second))
    return result


def _component_position(component: PhysicalComponent, objects: dict[str, CopperObject]) -> list[float] | None:
    points = []
    for obj in component.objects:
        item = objects.get(obj)
        if item is None or item.geometry is None:
            continue
        point = item.geometry.representative_point()
        points.append((point.x, point.y))
    if not points:
        return None
    return [round(sum(x for x, _ in points) / len(points), 6),
            round(sum(y for _, y in points) / len(points), 6)]
