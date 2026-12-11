"""Independent schematic connectivity resolution.

This module turns a KiCad schematic hierarchy into an electrical graph.  It
does not know about ERC policy or rendering: pins, labels, wires, junctions,
no-connect markers, buses and hierarchical sheets are resolved to stable
instance-scoped nodes, then exposed as nets for any downstream consumer
(ERC, netlist export, schematic-to-PCB parity, or a future standalone DRC).

The resolver is deliberately limited to documented, deterministic KiCad file
semantics.  Constructs it cannot represent are collected in ``unsupported``
instead of being silently ignored.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
import re

from . import sexpr
from .geom import rotate

Point = tuple[int, int]
# (scope, x, y, kind, identity).  Keeping every field the same type makes
# union-find ordering deterministic without a custom comparator.
Node = tuple[str, int, int, str, str]

PIN_TYPES = {
    "input", "output", "bidirectional", "tri_state", "passive",
    "free", "unspecified", "power_in", "power_out", "open_collector",
    "open_emitter", "no_connect",
}
PIN_TYPE_ALIASES = {
    "tristate": "tri_state",
    "tri-state": "tri_state",
    "unconnected": "no_connect",
    "not_connected": "no_connect",
    "nic": "free",
}
LABEL_KINDS = {"label": "local", "global_label": "global", "hierarchical_label": "hier"}
POWER_MODES = {"global", "local"}
_VECTOR = re.compile(r"^(?P<prefix>.*?)\[(?P<start>\d+)\.\.(?P<end>\d+)\]$")
_UNIT = re.compile(r"_(\d+)_(\d+)$")
_VARIABLE = re.compile(r"\$\{([^}]*)\}")


def point(x, y) -> Point:
    return round(float(x) * 1_000_000), round(float(y) * 1_000_000)


def at(node) -> Point:
    values = sexpr.floats(node, "at")
    if len(values) < 2:
        raise ValueError("missing at coordinates")
    return point(values[0], values[1])


def symbol_point(local: Point, origin, angle: float, mirror: str | None = None) -> Point:
    """Transform a library pin point with KiCad's symbol transform.

    KiCad stores library coordinates y-up but applies the placed symbol's
    rotation first and the incremental mirror second in screen space.  The
    renderer has its own visual convention; connectivity follows the matrix
    used by KiCad's ``TRANSFORM`` class so pad and net identities agree with
    native netlists for every rotation/mirror combination.
    """
    x, y = local
    x, y = rotate((x, -y), angle)
    if mirror == "x":
        y = -y
    elif mirror == "y":
        x = -x
    return origin[0] + x, origin[1] + y


def prop(node, name) -> str:
    for entry in sexpr.child_all(node, "property"):
        if len(entry) > 2 and str(entry[1]).casefold() == name.casefold():
            return str(entry[2])
    return ""


def on_segment(p: Point, a: Point, b: Point) -> bool:
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
            and (p[0] - a[0]) * (b[1] - a[1]) == (p[1] - a[1]) * (b[0] - a[0]))


class Graph:
    """Small deterministic union-find graph."""

    def __init__(self):
        self.parent: dict[Node, Node] = {}

    def add(self, node: Node) -> Node:
        self.parent.setdefault(node, node)
        return node

    def root(self, node: Node) -> Node:
        self.add(node)
        while self.parent[node] != node:
            self.parent[node] = self.parent[self.parent[node]]
            node = self.parent[node]
        return node

    def join(self, first: Node, second: Node) -> None:
        a, b = self.root(first), self.root(second)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


@dataclass(frozen=True, slots=True)
class BusSpec:
    display: str
    kind: str                 # vector, group, alias
    prefix: str
    members: tuple[str, ...]
    keys: tuple[str, ...] = ()

    @property
    def member_set(self) -> frozenset[str]:
        return frozenset(self.members)

    @property
    def key_set(self) -> frozenset[str]:
        return frozenset(self.keys or self.members)

    @property
    def by_key(self) -> dict[str, str]:
        keys = self.keys or self.members
        return {key: member for key, member in zip(keys, self.members)}


@dataclass(slots=True)
class Pin:
    sheet: str
    symbol: str
    uuid: str
    reference: str
    number: str
    name: str
    type: str
    at: Point
    node: Node
    lib_id: str = ""
    unit: int = 1
    shown_number: str = ""
    hidden: bool = False
    power: bool = False
    on_board: bool = True
    stacked_numbers: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return f"{self.sheet}:{self.symbol}:{self.uuid}"

    @property
    def display(self) -> str:
        return f"{self.reference}.{self.shown_number or self.number}"


@dataclass(slots=True)
class Label:
    sheet: str
    at: Point
    name: str
    kind: str                 # local, global, hier, sheet
    uuid: str
    node: Node
    shape: str = ""
    bus: bool = False
    spec: BusSpec | None = None
    parent_sheet: str = ""
    child_sheet: str = ""


@dataclass(slots=True)
class Wire:
    sheet: str
    a: Point
    b: Point
    uuid: str
    node: Node
    bus: bool = False
    connected: set[int] = field(default_factory=set)


@dataclass(slots=True)
class NoConnect:
    sheet: str
    at: Point
    uuid: str
    node: Node


@dataclass(slots=True)
class BusEntry:
    sheet: str
    a: Point
    b: Point
    uuid: str
    bus_point: Point | None = None
    wire_point: Point | None = None
    bus_node: Node | None = None
    wire_node: Node | None = None
    bus_root: Node | None = None
    wire_root: Node | None = None


@dataclass(slots=True)
class Symbol:
    sheet: str
    uuid: str
    lib_id: str
    reference: str
    unit: int
    value: str
    footprint: str
    at: Point
    angle: float
    mirror: str | None
    unit_count: int
    power_mode: str | None
    on_board: bool = True
    dnp: bool = False
    in_bom: bool = True
    properties: dict[str, str] = field(default_factory=dict)
    pins: list[Pin] = field(default_factory=list)
    all_pin_numbers: tuple[str, ...] = ()
    jumper_groups: tuple[tuple[str, ...], ...] = ()


@dataclass(slots=True)
class Alias:
    node: Node
    name: str
    kind: str
    sheet: str
    uuid: str = ""
    at: Point | None = None
    implicit: bool = False


@dataclass(slots=True)
class Net:
    root: Node
    pins: list[Pin]
    labels: list[Label]
    wires: list[Wire]
    no_connects: list[NoConnect]
    aliases: list[Alias]
    name: str
    unnamed: bool = False
    netclasses: tuple[str, ...] = ()

    @property
    def pin_keys(self) -> list[str]:
        return [pin.key for pin in self.pins]

    @property
    def driver_names(self) -> list[str]:
        names = []
        for alias in self.aliases:
            if not alias.implicit and alias.kind != "bus":
                names.append(alias.name)
        return sorted(set(names))


@dataclass
class Connectivity:
    path: Path
    project: str
    sheets: int
    pins: list[Pin]
    symbols: list[Symbol]
    labels: list[Label]
    wires: list[Wire]
    buses: list[Wire]
    bus_entries: list[BusEntry]
    no_connects: list[NoConnect]
    junctions: list[tuple[str, Point, Node]]
    nets: list[Net]
    all_nets: list[Net]
    aliases: list[Alias]
    unsupported: list[str]
    variable_issues: list[tuple[str, str, tuple[str, ...], str]]
    bus_alias_conflicts: list[tuple[str, tuple[str, ...], tuple[str, ...]]]
    bus_specs: dict[Node, BusSpec]
    bus_groups: dict[Node, list[BusSpec]]
    roots: dict[Node, Node]
    root_scope: str

    def pin_index(self) -> dict[Node, list[Pin]]:
        index = defaultdict(list)
        for pin in self.pins:
            index[pin.node].append(pin)
        return index


def _merge_spec(prefix: str, spec: BusSpec) -> BusSpec:
    if not prefix:
        return spec
    members = tuple(f"{prefix}.{member}" for member in spec.members)
    keys = spec.keys or spec.members
    return BusSpec(f"{prefix}{{{spec.display}}}", "group", prefix, members, keys)


def parse_bus_name(text: str, aliases: dict[str, tuple[str, ...]],
                   depth: int = 0) -> BusSpec | None:
    """Parse a KiCad vector, group, or alias bus name.

    Group members may be vectors, aliases, or plain net names.  A prefix on a
    group is applied with a dot, matching KiCad's ``PREFIX{MEMBER}`` syntax.
    """
    if depth > 16 or not text:
        return None
    text = text.strip()
    vector = _VECTOR.match(text)
    if vector:
        prefix = vector.group("prefix")
        start, end = int(vector.group("start")), int(vector.group("end"))
        step = 1 if end >= start else -1
        indices = tuple(range(start, end + step, step))
        members = tuple(f"{prefix}{index}" for index in indices)
        keys = tuple(str(index) for index in indices)
        return BusSpec(text, "vector", prefix, members, keys)
    if text.endswith("}") and "{" in text:
        brace = None
        for index, char in enumerate(text):
            if char == "{" and (index == 0 or text[index - 1] != "~"):
                brace = index
                break
        if brace is None:
            return None
        prefix = text[:brace]
        body = text[brace + 1:-1].strip()
        if not body:
            return None
        tokens = []
        current = []
        brace_depth = 0
        for char in body:
            if char == "{":
                brace_depth += 1
            elif char == "}":
                brace_depth = max(0, brace_depth - 1)
            if brace_depth == 0 and (char.isspace() or char == ","):
                if current:
                    tokens.append("".join(current))
                    current = []
                continue
            current.append(char)
        if current:
            tokens.append("".join(current))
        members: dict[str, str] = {}
        for token in tokens:
            token = token.strip()
            if not token:
                continue
            if token.startswith("~{"):
                members.setdefault(token, f"{prefix}.{token}" if prefix else token)
                continue
            nested = parse_bus_name(token, aliases, depth + 1)
            if nested is not None:
                merged = _merge_spec(prefix, nested)
                keys = merged.keys or merged.members
                for key, member in zip(keys, merged.members):
                    members.setdefault(key, member)
            else:
                members.setdefault(token, f"{prefix}.{token}" if prefix else token)
        if not members:
            return None
        return BusSpec(text, "group", prefix, tuple(members.values()), tuple(members))
    if text in aliases:
        members = []
        keys = []
        for member in aliases[text]:
            if member == text:
                continue
            nested = parse_bus_name(member, aliases, depth + 1)
            if nested is not None and nested.display != text:
                members.extend(nested.members)
                keys.extend(nested.keys or nested.members)
            else:
                members.append(member)
                keys.append(member)
        seen = {}
        for key, member in zip(keys, members):
            seen.setdefault(key, member)
        return BusSpec(text, "alias", "", tuple(seen.values()), tuple(seen))
    return None


class Resolver:
    def __init__(self, path, project_name: str, variables: dict[str, str] | None = None, *, read_tree=None):
        self.path = Path(path)
        self.read_tree = read_tree or sexpr.parse_file
        self.project_name = project_name
        self.variables = dict(variables or {})
        self.graph = Graph()
        self.sheets = 0
        self.pins: list[Pin] = []
        self.symbols: list[Symbol] = []
        self.labels: list[Label] = []
        self.wires: list[Wire] = []
        self.buses: list[Wire] = []
        self.bus_entries: list[BusEntry] = []
        self.no_connects: list[NoConnect] = []
        self.junctions: list[tuple[str, Point, Node]] = []
        self.aliases: list[Alias] = []
        self.local_aliases: dict[tuple[str, str], list[Node]] = defaultdict(list)
        self.global_aliases: dict[str, list[Node]] = defaultdict(list)
        self.unsupported: list[str] = []
        self.bus_aliases: dict[str, tuple[str, ...]] = {}
        self.bus_alias_conflicts: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = []
        self.bus_specs: dict[Node, BusSpec] = {}
        self.variable_issues: list[tuple[str, str, tuple[str, ...], str]] = []
        self.connectable_points: set[tuple[str, Point]] = set()
        self.bus_points: set[tuple[str, Point]] = set()
        self.nc_at: dict[tuple[str, Point], list[Pin]] = defaultdict(list)
        self.hier_ports: dict[str, dict[str, list[Label]]] = {}
        self.hier_labels: list[Label] = []
        self.class_sources = []
        self.class_areas = []

    def unsupported_at(self, scope: str, message: str) -> None:
        self.unsupported.append(f"{scope}: {message}")

    def resolve_text(self, text: str, scope: str, what: str) -> str:
        if "${" not in text:
            return text
        missing = []

        def replace(match):
            key = match.group(1)
            if key == "PROJECTNAME":
                return self.project_name
            if key in self.variables:
                return self.variables[key]
            missing.append(key)
            return match.group(0)

        result = _VARIABLE.sub(replace, text)
        if missing:
            unique = tuple(sorted(set(missing)))
            self.variable_issues.append((scope, what, unique, text))
            if what.startswith("sheet filename"):
                self.unsupported.append(
                    f"{scope}: unresolved variable(s) in {what}: {', '.join(unique)}"
                )
        return result

    def add_alias(self, node: Node, name: str, kind: str, sheet: str, *,
                  uuid: str = "", at: Point | None = None, implicit: bool = False) -> None:
        if not name:
            return
        alias = Alias(node, name, kind, sheet, uuid, at, implicit)
        self.aliases.append(alias)
        if kind in ("local", "hier", "power_local"):
            self.local_aliases[(sheet, name)].append(node)
        elif kind in ("global", "power"):
            self.global_aliases[name].append(node)

    def member_node(self, scope: str, name: str) -> Node:
        return self.graph.add((scope, 0, 0, "member", name))

    def register_bus_members(self, spec: BusSpec, kind: str, scope: str,
                             uuid: str, at: Point) -> None:
        alias_kind = "global" if kind == "global" else ("hier" if kind == "hier" else "local")
        for member in spec.members:
            node = self.member_node(scope, member)
            self.add_alias(node, member, "bus" if alias_kind == "local" else alias_kind,
                           scope, uuid=uuid, at=at, implicit=True)
            if alias_kind == "local":
                # The alias registry above deliberately marks implicit bus
                # members as local connectivity.  Register the same node in the
                # local namespace so ordinary labels with the member name join.
                self.local_aliases[(scope, member)].append(node)
            elif alias_kind == "hier":
                self.local_aliases[(scope, member)].append(node)

    def symbol_library(self, tree) -> dict[str, list]:
        library = {}
        for symbol in sexpr.child_all(sexpr.child(tree, "lib_symbols"), "symbol"):
            if len(symbol) > 1 and isinstance(symbol[1], str):
                library[symbol[1]] = symbol
        return library

    def resolve_library_symbol(self, lib_id: str, library: dict[str, list], scope: str):
        symbol = library.get(lib_id)
        if symbol is None and ":" in lib_id:
            symbol = library.get(lib_id.split(":", 1)[1])
        if symbol is None:
            return None
        seen = set()
        while sexpr.has(symbol, "extends"):
            base_id = sexpr.value(symbol, "extends", "")
            if base_id in seen:
                self.unsupported_at(scope, f"recursive symbol inheritance {lib_id}")
                return None
            seen.add(base_id)
            base = library.get(base_id)
            if base is None and ":" in base_id:
                base = library.get(base_id.split(":", 1)[1])
            if base is None:
                self.unsupported_at(scope, f"unresolved base symbol {base_id} for {lib_id}")
                return None
            symbol = base
        return symbol

    def instance_data(self, symbol, scope: str):
        matches = []
        projects = sexpr.child_all(sexpr.child(symbol, "instances"), "project")
        for project in projects:
            for path in sexpr.child_all(project, "path"):
                if len(path) > 1 and path[1] == scope:
                    matches.append((project[1], path))
        preferred = [p for name, p in matches if name == self.project_name]
        paths = preferred or [p for _, p in matches]
        if len(paths) == 1:
            reference = sexpr.value(paths[0], "reference", prop(symbol, "Reference"))
            unit = int(sexpr.value(paths[0], "unit", sexpr.value(symbol, "unit", 1)))
            return str(reference), unit
        if projects:
            self.unsupported_at(scope, "missing or ambiguous symbol instance annotation")
        return prop(symbol, "Reference"), int(sexpr.value(symbol, "unit", 1))

    def pin_definitions(self, lib, unit: int, style: int):
        definitions = []
        units = []
        all_numbers = set()
        for part in sexpr.child_all(lib, "symbol"):
            if len(part) < 2 or not isinstance(part[1], str):
                continue
            match = _UNIT.search(part[1])
            if not match:
                self.unsupported_at("", f"unknown symbol unit format {part[1]}")
                continue
            part_unit, part_style = map(int, match.groups())
            units.append(part_unit)
            pins = sexpr.child_all(part, "pin")
            for pin in pins:
                number = sexpr.value(pin, "number", "")
                if number:
                    all_numbers.add(str(number))
            if part_unit in (0, unit) and part_style in (0, style):
                definitions.extend(pins)
        if not definitions:
            root_pins = sexpr.child_all(lib, "pin")
            definitions.extend(root_pins)
            for pin in root_pins:
                number = sexpr.value(pin, "number", "")
                if number:
                    all_numbers.add(str(number))
        unit_count = max((value for value in units if value > 0), default=1)
        return definitions, unit_count, all_numbers

    def power_mode(self, lib) -> str | None:
        node = sexpr.child(lib, "power")
        if node is None:
            return None
        if len(node) > 1 and str(node[1]) in POWER_MODES:
            return str(node[1])
        return "global"

    def jumper_groups(self, lib) -> tuple[tuple[str, ...], ...]:
        node = sexpr.child(lib, "jumper_pin_groups")
        if node is None:
            return ()
        groups = []
        for group in node[1:]:
            if isinstance(group, list):
                groups.append(tuple(str(value) for value in group if isinstance(value, str)))
        return tuple(groups)

    def add_symbol(self, node, scope: str, library: dict[str, list]) -> None:
        lib_id = sexpr.value(node, "lib_id", "")
        lib_name = sexpr.value(node, "lib_name", "")
        symbol_id = sexpr.value(node, "uuid", "")
        if not symbol_id:
            self.unsupported_at(scope, "symbol without UUID")
            return
        lib = None
        if lib_name and lib_name in library:
            lib = self.resolve_library_symbol(lib_name, library, scope)
        if lib is None:
            lib = self.resolve_library_symbol(lib_id, library, scope)
        if lib is None:
            self.unsupported_at(scope, f"unresolved embedded symbol {lib_id}")
            return
        reference, unit = self.instance_data(node, scope)
        if not reference or reference.endswith("?"):
            # Finding generation belongs to the ERC layer; the symbol is still
            # resolved so other checks can run.
            pass
        values = sexpr.floats(node, "at")
        if len(values) < 2:
            self.unsupported_at(scope, f"missing placement for {reference}")
            return
        angle = values[2] if len(values) > 2 else 0
        mirror = sexpr.value(node, "mirror")
        if angle % 90 or mirror not in (None, "x", "y"):
            self.unsupported_at(scope, f"unsupported transform for {reference}")
            return
        style = int(sexpr.value(node, "body_style", sexpr.value(node, "convert", 1)))
        pin_defs, unit_count, all_numbers = self.pin_definitions(lib, unit, style)
        instance_pins = {}
        alternates = {}
        for pin in sexpr.child_all(node, "pin"):
            if len(pin) > 1 and isinstance(pin[1], str):
                instance_pins[pin[1]] = sexpr.value(pin, "uuid", "")
                alternate = sexpr.value(pin, "alternate")
                if alternate:
                    alternates[pin[1]] = alternate
        definitions_by_number = {}
        for definition in pin_defs:
            number = str(sexpr.value(definition, "number", ""))
            definitions_by_number.setdefault(number, definition)
        if not pin_defs and instance_pins:
            self.unsupported_at(scope, f"no matching pin definitions for {reference}")
        if set(instance_pins) - all_numbers:
            self.unsupported_at(scope, f"instance pin absent from symbol definition: {reference}")
        power = self.power_mode(lib)
        on_board = str(sexpr.value(node, "on_board", "yes")).lower() not in ("no", "false", "0")
        dnp = str(sexpr.value(node, "dnp", "no")).lower() in ("yes", "true", "1")
        in_bom = str(sexpr.value(node, "in_bom", "yes")).lower() not in ("no", "false", "0")
        properties = {
            str(entry[1]): str(entry[2])
            for entry in sexpr.child_all(node, "property")
            if len(entry) > 2
        }
        symbol = Symbol(scope, symbol_id, lib_id, reference, unit, prop(node, "Value"),
                        prop(node, "Footprint"), point(*values[:2]), angle, mirror,
                        unit_count, power, on_board, dnp, in_bom, properties,
                        all_pin_numbers=tuple(sorted(all_numbers)),
                        jumper_groups=self.jumper_groups(lib))
        seen_numbers: set[str] = set()
        for definition in pin_defs:
            number = str(sexpr.value(definition, "number", ""))
            name = str(sexpr.value(definition, "name", ""))
            typ = str(definition[1]) if len(definition) > 1 else ""
            typ = PIN_TYPE_ALIASES.get(typ, typ)
            alternate = alternates.get(number)
            if alternate:
                for alt in sexpr.child_all(definition, "alternate"):
                    if len(alt) > 2 and str(alt[1]) == alternate:
                        name = str(alt[1])
                        typ = PIN_TYPE_ALIASES.get(str(alt[2]), str(alt[2]))
                        break
                else:
                    self.unsupported_at(scope, f"unknown alternate function {alternate} on {reference}.{number}")
            if not number or typ not in PIN_TYPES:
                self.unsupported_at(scope, f"unknown pin type/number on {reference}.{number}")
                continue
            coordinates = sexpr.floats(definition, "at")
            if len(coordinates) < 2:
                self.unsupported_at(scope, f"missing pin placement on {reference}.{number}")
                continue
            location = point(*symbol_point((coordinates[0], coordinates[1]), values[:2], angle, mirror))
            hidden = sexpr.flag(definition, "hide")
            if number in seen_numbers:
                # Duplicate pin numbers are real physical pins.  They are kept
                # as separate entries and joined only for jumper semantics.
                pass
            seen_numbers.add(number)
            if typ == "no_connect":
                pin_node = self.graph.add((scope, location[0], location[1], "nc", instance_pins.get(number) or number))
            else:
                pin_node = self.graph.add((scope, location[0], location[1], "net", ""))
                self.connectable_points.add((scope, location))
            pin = Pin(scope, symbol_id, instance_pins.get(number) or number, reference,
                      number, name, typ, location, pin_node, lib_id, unit,
                      number, hidden, power is not None, symbol.on_board)
            self.pins.append(pin)
            symbol.pins.append(pin)
            if typ == "no_connect":
                self.nc_at[(scope, location)].append(pin)
        self.symbols.append(symbol)
        # Jumper semantics: duplicate numbers connect within one symbol, and
        # explicit jumper groups connect listed numbers.
        if power is not None:
            value = prop(node, "Value") or prop(lib, "Value")
            value = self.resolve_text(value, scope, f"power symbol {reference}")
            power_pins = [pin for pin in symbol.pins if pin.type == "power_in"]
            if value and power_pins:
                alias_kind = "power" if power == "global" else "power_local"
                for power_pin in power_pins:
                    self.add_alias(power_pin.node, value, alias_kind, scope,
                                   uuid=symbol_id, at=symbol.at)
            elif not value:
                self.unsupported_at(scope, f"power symbol without value {reference}")
        if sexpr.flag(lib, "duplicate_pin_numbers_are_jumpers"):
            by_number = defaultdict(list)
            for pin in symbol.pins:
                by_number[pin.number].append(pin)
            for pins in by_number.values():
                for other in pins[1:]:
                    self.graph.join(pins[0].node, other.node)
        for group in symbol.jumper_groups:
            selected = []
            for number in group:
                matches = [pin for pin in symbol.pins if pin.number == number or number in pin.stacked_numbers]
                if not matches:
                    self.unsupported_at(scope, f"jumper group references missing pin {reference}.{number}")
                selected.extend(matches)
            for other in selected[1:]:
                self.graph.join(selected[0].node, other.node)
        # Hidden power pins are legacy global connections.  They remain global
        # even when wired, matching KiCad's documented legacy behavior.
        if power is None:
            for pin in symbol.pins:
                if pin.type == "power_in" and pin.hidden:
                    self.add_alias(pin.node, pin.name, "power", scope,
                                   uuid=pin.uuid, at=pin.at)
        # Stacked pins are physically connected by coordinate.  The contact
        # point registry makes a later pass join them.

    def add_wire(self, node, scope: str, *, bus: bool = False) -> None:
        points = [point(*entry[1:3]) for entry in sexpr.child_all(sexpr.child(node, "pts"), "xy")]
        if len(points) != 2:
            self.unsupported_at(scope, ("bus" if bus else "wire") + " without exactly two endpoints")
            return
        a, b = points
        first = self.graph.add((scope, a[0], a[1], "bus" if bus else "net", ""))
        wire = Wire(scope, a, b, sexpr.value(node, "uuid", ""), first, bus)
        (self.buses if bus else self.wires).append(wire)
        if not bus:
            self.connectable_points.add((scope, a))
            self.connectable_points.add((scope, b))

    def add_bus_entry(self, node, scope: str) -> None:
        try:
            a = at(node)
        except ValueError:
            self.unsupported_at(scope, "bus entry without placement")
            return
        size = sexpr.floats(node, "size")
        if len(size) < 2:
            self.unsupported_at(scope, "bus entry without size")
            return
        b = (a[0] + round(size[0] * 1_000_000), a[1] + round(size[1] * 1_000_000))
        self.bus_entries.append(BusEntry(scope, a, b, sexpr.value(node, "uuid", "")))

    def add_label(self, node, scope: str, kind: str) -> None:
        if len(node) < 2 or not isinstance(node[1], str):
            self.unsupported_at(scope, "label without text")
            return
        raw = node[1]
        name = self.resolve_text(raw, scope, f"{kind} {raw!r}")
        location = at(node)
        label = Label(scope, location, name, kind, sexpr.value(node, "uuid", ""),
                      self.graph.add((scope, location[0], location[1], "net", "")),
                      shape=sexpr.value(node, "shape", ""))
        self.labels.append(label)
        classes = self._class_fields(node, scope)
        if classes:
            self.class_sources.append((scope, location, classes, label))
        self.connectable_points.add((scope, location))
        if kind == "hier":
            self.hier_labels.append(label)
        # Bus membership is decided after all bus segments are known.

    def _class_fields(self, node, scope):
        return tuple(sorted({self.resolve_text(str(p[2]), scope, "Net Class")
                             for p in sexpr.child_all(node, "property")
                             if len(p) > 2 and str(p[1]).casefold() == "net class"
                             and str(p[2]).strip()}))

    def _collect_class_geometry(self, tree, scope):
        from shapely.geometry import Polygon
        for area in sexpr.child_all(tree, "rule_area"):
            poly = sexpr.child(area, "polyline")
            pts = sexpr.child(poly, "pts") if poly else None
            try:
                vertices = [point(*v[1:3]) for v in sexpr.child_all(pts or [], "xy")]
                geometry = Polygon(vertices)
                if not geometry.is_valid or geometry.area <= 0:
                    raise ValueError("invalid polygon")
                self.class_areas.append((scope, geometry))
            except (TypeError, ValueError):
                self.unsupported_at(scope, "invalid schematic rule area")
        for directive in sexpr.child_all(tree, "directive_label"):
            classes = self._class_fields(directive, scope)
            if classes:
                self.class_sources.append((scope, at(directive), classes, None))

    def _assign_netclasses(self, all_nets, bus_instances):
        if not self.class_sources:
            return
        from shapely.geometry import Point as ShapePoint, LineString
        memberships = defaultdict(set)
        def roots_for(item):
            root = self.graph.root(item.node)
            if getattr(item, "bus", False):
                return {self.graph.root(self.member_node(scope, member))
                        for scope, spec in bus_instances.get(root, [])
                        for member in spec.members}
            return {root}
        for scope, location, classes, label in self.class_sources:
            roots = set()
            if label is not None:
                roots = roots_for(label)
            else:
                here = ShapePoint(location)
                areas = [shape for sc, shape in self.class_areas
                         if sc == scope and shape.boundary.covers(here)]
                if len(areas) > 1:
                    self.unsupported_at(scope, "net class directive touches multiple rule areas")
                    continue
                if areas:
                    area = areas[0]
                    for wire in (*self.wires, *self.buses):
                        if wire.sheet == scope and area.intersects(LineString([wire.a, wire.b])):
                            roots.update(roots_for(wire))
                    for item in (*self.pins, *self.labels):
                        if item.sheet == scope and area.covers(ShapePoint(item.at)):
                            roots.update(roots_for(item))
                else:
                    for wire in (*self.wires, *self.buses):
                        if wire.sheet == scope and on_segment(location, wire.a, wire.b):
                            roots.update(roots_for(wire))
                    for item in (*self.pins, *self.labels):
                        if item.sheet == scope and item.at == location:
                            roots.update(roots_for(item))
                    if len(roots) > 1 and not any(
                            bus.sheet == scope and on_segment(location, bus.a, bus.b)
                            for bus in self.buses):
                        self.unsupported_at(scope, "ambiguous net class directive at crossing")
                        continue
            if not roots:
                self.unsupported_at(scope, "net class directive has no electrical target")
            for root in roots:
                memberships[root].update(classes)
        for net in all_nets:
            net.netclasses = tuple(sorted(memberships[net.root]))

    def add_no_connect(self, node, scope: str) -> None:
        location = at(node)
        self.no_connects.append(NoConnect(scope, location, sexpr.value(node, "uuid", ""),
                                          self.graph.add((scope, location[0], location[1], "net", ""))))

    def add_junction(self, node, scope: str) -> None:
        location = at(node)
        graph_node = self.graph.add((scope, location[0], location[1], "net", ""))
        self.junctions.append((scope, location, graph_node))
        self.connectable_points.add((scope, location))

    def add_bus_aliases(self, tree, scope: str) -> None:
        for alias in sexpr.child_all(tree, "bus_alias"):
            if len(alias) < 2 or not isinstance(alias[1], str):
                self.unsupported_at(scope, "bus alias without name")
                continue
            members = tuple(str(value) for value in sexpr.values(alias, "members"))
            if not members:
                self.unsupported_at(scope, f"bus alias {alias[1]} has no members")
                continue
            previous = self.bus_aliases.get(alias[1])
            if previous is None:
                self.bus_aliases[alias[1]] = members
            elif previous != members:
                self.bus_alias_conflicts.append((alias[1], previous, members))


    def sheet(self, path: Path, scope: str, ancestors: tuple[Path, ...]) -> dict[str, list[Label]]:
        path = path.resolve()
        if path in ancestors:
            self.unsupported_at(scope, f"recursive sheet {path.name}")
            return {}
        try:
            tree = self.read_tree(path)
        except (OSError, ValueError) as exc:
            self.unsupported_at(scope, f"cannot read sheet {path.name}: {exc}")
            return {}
        if sexpr.tag(tree) != "kicad_sch":
            self.unsupported_at(scope, "not a KiCad schematic")
            return {}
        self.sheets += 1
        library = self.symbol_library(tree)
        self.add_bus_aliases(tree, scope)
        self._collect_class_geometry(tree, scope)
        for symbol in sexpr.child_all(tree, "symbol"):
            self.add_symbol(symbol, scope, library)
        for wire in sexpr.child_all(tree, "wire"):
            self.add_wire(wire, scope)
        for bus in sexpr.child_all(tree, "bus"):
            self.add_wire(bus, scope, bus=True)
        for bus_entry in sexpr.child_all(tree, "bus_entry"):
            self.add_bus_entry(bus_entry, scope)
        for junction in sexpr.child_all(tree, "junction"):
            self.add_junction(junction, scope)
        for kind, alias_kind in LABEL_KINDS.items():
            for node in sexpr.child_all(tree, kind):
                self.add_label(node, scope, alias_kind)
        for marker in sexpr.child_all(tree, "no_connect"):
            self.add_no_connect(marker, scope)
        ports = defaultdict(list)
        for child in sexpr.child_all(tree, "sheet"):
            uid = sexpr.value(child, "uuid", "")
            filename = prop(child, "Sheetfile")
            if not uid or not filename:
                self.unsupported_at(scope, "unresolved sheet filename or UUID")
                continue
            filename = self.resolve_text(filename, scope, "sheet filename")
            child_scope = f"{scope}/{uid}"
            child_ports = self.sheet(path.parent / filename, child_scope, (*ancestors, path))
            for sheet_pin in sexpr.child_all(child, "pin"):
                if len(sheet_pin) < 2 or not isinstance(sheet_pin[1], str):
                    self.unsupported_at(scope, "sheet pin without name")
                    continue
                raw = sheet_pin[1]
                name = self.resolve_text(raw, scope, f"sheet pin {raw!r}")
                location = at(sheet_pin)
                spec = parse_bus_name(name, self.bus_aliases)
                pin_node = self.graph.add(
                    (scope, location[0], location[1], "bus" if spec is not None else "net", "")
                )
                label = Label(scope, location, name, "sheet", sexpr.value(sheet_pin, "uuid", ""),
                              pin_node, shape=sexpr.value(sheet_pin, "shape", ""),
                              child_sheet=child_scope)
                self.labels.append(label)
                targets = child_ports.get(name, [])
                if spec is not None:
                    label.bus = True
                    label.spec = spec
                    self.bus_points.add((scope, location))
                    self.bus_specs[pin_node] = spec
                    self.register_bus_members(spec, "sheet", scope, label.uuid, location)
                    for target in targets:
                        child_spec = target.spec
                        if child_spec is None:
                            child_spec = parse_bus_name(target.name, self.bus_aliases)
                        if child_spec is not None:
                            for key in sorted(spec.key_set & child_spec.key_set):
                                self.graph.join(
                                    self.member_node(scope, spec.by_key[key]),
                                    self.member_node(child_scope, child_spec.by_key[key]),
                                )
                else:
                    self.add_alias(pin_node, name, "sheet", scope,
                                   uuid=label.uuid, at=location)
                    for target in targets:
                        self.graph.join(pin_node, target.node)
        for label in self.labels:
            if label.sheet == scope and label.kind == "hier":
                ports[label.name].append(label)
        self.hier_ports[scope] = dict(ports)
        return dict(ports)

    def annotate_labels(self) -> None:
        """Classify labels on buses and register bus member aliases."""
        # Bus entries: determine which endpoint is on a bus segment.
        for entry in self.bus_entries:
            for point_value in (entry.a, entry.b):
                if (entry.sheet, point_value) in self.bus_points:
                    entry.bus_point = point_value
                    break
                for bus in self.buses:
                    if bus.sheet == entry.sheet and on_segment(point_value, bus.a, bus.b):
                        entry.bus_point = point_value
                        break
                if entry.bus_point is not None:
                    break
            if entry.bus_point is None:
                self.unsupported_at(entry.sheet, f"bus entry {entry.uuid} does not touch a bus")
                continue
            entry.wire_point = entry.b if entry.bus_point == entry.a else entry.a
            entry.bus_node = self.graph.add((entry.sheet, entry.bus_point[0], entry.bus_point[1], "bus", ""))
            entry.wire_node = self.graph.add((entry.sheet, entry.wire_point[0], entry.wire_point[1], "net", ""))
            self.connectable_points.add((entry.sheet, entry.wire_point))
        for bus in self.buses:
            start = self.graph.add((bus.sheet, bus.a[0], bus.a[1], "bus", ""))
            for label in self.labels:
                if label.sheet == bus.sheet and not label.bus and on_segment(label.at, bus.a, bus.b):
                    bus_node = self.graph.add((bus.sheet, label.at[0], label.at[1], "bus", ""))
                    self.graph.join(start, bus_node)
                    self.graph.join(label.node, bus_node)
                    label.bus = True
                    label.spec = parse_bus_name(label.name, self.bus_aliases)
                    if label.spec is None:
                        self.unsupported_at(bus.sheet, f"unparseable bus label {label.name!r}")
                        continue
                    self.bus_specs[bus_node] = label.spec
                    if label.kind == "global":
                        self.register_bus_members(label.spec, "global", bus.sheet, label.uuid, label.at)
                    elif label.kind == "hier":
                        self.register_bus_members(label.spec, "hier", bus.sheet, label.uuid, label.at)
                    else:
                        self.register_bus_members(label.spec, "local", bus.sheet, label.uuid, label.at)
            for entry in self.bus_entries:
                if entry.sheet == bus.sheet and entry.bus_node is not None and on_segment(entry.bus_point, bus.a, bus.b):
                    self.graph.join(start, entry.bus_node)
        # Signal and hierarchical labels participate in the alias namespace.
        # Bus labels contribute member aliases instead of their full name.
        for label in self.labels:
            if label.bus or label.kind == "sheet":
                continue
            kind = "global" if label.kind == "global" else ("hier" if label.kind == "hier" else "local")
            self.add_alias(label.node, label.name, kind, label.sheet,
                           uuid=label.uuid, at=label.at)
        # Sheet-pin labels were registered before child ports were available;
        # their bus members are handled in sheet().

    def join_points(self) -> None:
        points: dict[tuple[str, Point], list[Node]] = defaultdict(list)
        for pin in self.pins:
            if pin.type != "no_connect":
                points[(pin.sheet, pin.at)].append(pin.node)
        for label in self.labels:
            if not label.bus:
                points[(label.sheet, label.at)].append(label.node)
        for marker in self.no_connects:
            points[(marker.sheet, marker.at)].append(marker.node)
        for scope, location, node in self.junctions:
            points[(scope, location)].append(node)
        for entry in self.bus_entries:
            if entry.wire_node is not None:
                points[(entry.sheet, entry.wire_point)].append(entry.wire_node)
        for nodes in points.values():
            for node in nodes[1:]:
                self.graph.join(nodes[0], node)

    def join_aliases(self) -> None:
        for nodes in self.local_aliases.values():
            for node in nodes[1:]:
                self.graph.join(nodes[0], node)
        for nodes in self.global_aliases.values():
            for node in nodes[1:]:
                self.graph.join(nodes[0], node)
        # A local and global label with the same name on the same sheet are
        # both drivers of one net in KiCad (with a warning); local labels on
        # other sheets remain local.
        for (scope, name), local_nodes in self.local_aliases.items():
            global_nodes = self.global_aliases.get(name, [])
            same_sheet = [node for node in global_nodes if node[0] == scope]
            if same_sheet:
                for node in local_nodes:
                    self.graph.join(same_sheet[0], node)
        # NC pins join a point only when some other connectable item exists
        # there.  Stacked NC pins remain isolated from one another.
        for (scope, location), pins in self.nc_at.items():
            if (scope, location) in self.connectable_points:
                general = self.graph.add((scope, location[0], location[1], "net", ""))
                for pin in pins:
                    self.graph.join(pin.node, general)

    def join_wires(self) -> None:
        anchors: dict[str, list[tuple[Point, Node]]] = defaultdict(list)
        for pin in self.pins:
            anchors[pin.sheet].append((pin.at, pin.node))
        for label in self.labels:
            anchors[label.sheet].append((label.at, label.node))
        for marker in self.no_connects:
            anchors[marker.sheet].append((marker.at, marker.node))
        for entry in self.bus_entries:
            if entry.wire_node is not None:
                anchors[entry.sheet].append((entry.wire_point, entry.wire_node))
            if entry.bus_node is not None:
                anchors[entry.sheet].append((entry.bus_point, entry.bus_node))
        for scope, location, node in self.junctions:
            anchors[scope].append((location, node))
        for wire in self.wires:
            start = wire.node
            for location, node in anchors[wire.sheet]:
                if on_segment(location, wire.a, wire.b):
                    self.graph.join(start, node)
            for other in self.wires:
                if other is wire or other.sheet != wire.sheet:
                    continue
                for index, location in ((0, other.a), (1, other.b)):
                    if on_segment(location, wire.a, wire.b):
                        self.graph.join(start, other.node)
                        other.connected.add(index)
                        if location == wire.a:
                            wire.connected.add(0)
                        elif location == wire.b:
                            wire.connected.add(1)
        for bus in self.buses:
            start = self.graph.add((bus.sheet, bus.a[0], bus.a[1], "bus", ""))
            end = self.graph.add((bus.sheet, bus.b[0], bus.b[1], "bus", ""))
            self.graph.join(start, end)
            for label in self.labels:
                if label.sheet == bus.sheet and label.bus and on_segment(label.at, bus.a, bus.b):
                    node = self.graph.add((bus.sheet, label.at[0], label.at[1], "bus", ""))
                    self.graph.join(start, node)
            for entry in self.bus_entries:
                if entry.sheet == bus.sheet and entry.bus_node is not None and on_segment(entry.bus_point, bus.a, bus.b):
                    self.graph.join(start, entry.bus_node)
            for scope, location in self.bus_points:
                if scope == bus.sheet and on_segment(location, bus.a, bus.b):
                    self.graph.join(start, self.graph.add((scope, location[0], location[1], "bus", "")))
            for other in self.buses:
                if other is bus or other.sheet != bus.sheet:
                    continue
                for location in (other.a, other.b):
                    if on_segment(location, bus.a, bus.b):
                        self.graph.join(start, self.graph.add((bus.sheet, location[0], location[1], "bus", "")))
        # A wire endpoint lying on another wire interior is connected even
        # without an explicit junction, as in KiCad's T connections.
        for wire in self.wires:
            for location, index in ((wire.a, 0), (wire.b, 1)):
                for other in self.wires:
                    if other is wire or other.sheet != wire.sheet:
                        continue
                    if on_segment(location, other.a, other.b):
                        wire.connected.add(index)
                        break
                for bus in self.buses:
                    if bus.sheet == wire.sheet and on_segment(location, bus.a, bus.b):
                        # A wire directly on a bus without an entry is an
                        # explicit conflict, handled by the ERC layer.
                        wire.connected.add(index)
                        break

    def build_nets(self) -> list[Net]:
        by_root: dict[Node, Net] = {}

        def net_for(root: Node) -> Net:
            root = self.graph.root(root)
            if root not in by_root:
                by_root[root] = Net(root, [], [], [], [], [], "")
            return by_root[root]

        for pin in self.pins:
            net_for(pin.node).pins.append(pin)
        for label in self.labels:
            net_for(label.node).labels.append(label)
        for wire in self.wires:
            net_for(wire.node).wires.append(wire)
        for marker in self.no_connects:
            net_for(marker.node).no_connects.append(marker)
        for alias in self.aliases:
            net_for(alias.node).aliases.append(alias)
        for net in by_root.values():
            net.pins.sort(key=lambda pin: pin.key)
            net.labels.sort(key=lambda label: (label.sheet, label.at, label.name, label.uuid))
            net.wires.sort(key=lambda wire: (wire.sheet, wire.a, wire.b, wire.uuid))
            net.no_connects.sort(key=lambda marker: (marker.sheet, marker.at, marker.uuid))
            net.aliases.sort(key=lambda alias: (alias.kind, alias.name, alias.sheet, alias.uuid))
            drivers = []
            for alias in net.aliases:
                if alias.implicit:
                    continue
                drivers.append((self.alias_priority(alias.kind), alias.name, alias))
            if drivers:
                drivers.sort(key=lambda entry: (entry[0], entry[1].casefold(), entry[1]))
                net.name = drivers[0][1]
            elif net.pins:
                first = net.pins[0]
                net.unnamed = True
                if len(net.pins) == 1:
                    net.name = f"unconnected-({first.reference}-{first.name or first.number}-Pad{first.number})"
                else:
                    net.name = f"Net-({first.reference}-{first.name or first.number})"
        nets = list(by_root.values())
        nets.sort(key=lambda net: net.root)
        return nets

    @staticmethod
    def alias_priority(kind: str) -> int:
        return {
            "global": 0,
            "power": 1,
            "local": 2,
            "hier": 3,
            "sheet": 4,
            "bus": 5,
        }.get(kind, 9)

    def preload_aliases(self, path: Path, seen: set[Path]) -> None:
        """Collect project-wide bus aliases before resolving any sheet.

        KiCad aliases are project-wide, so a root sheet pin may reference an
        alias defined only in a child sheet.  A single forward pass would
        misparse that group as plain member names.
        """
        path = path.resolve()
        if path in seen:
            return
        seen.add(path)
        try:
            tree = self.read_tree(path)
        except (OSError, ValueError):
            return
        if sexpr.tag(tree) != "kicad_sch":
            return
        self.add_bus_aliases(tree, "/" + path.stem)
        for sheet in sexpr.child_all(tree, "sheet"):
            filename = prop(sheet, "Sheetfile")
            if not filename or "${" in filename:
                continue
            self.preload_aliases(path.parent / filename, seen)

    def run(self) -> Connectivity:
        try:
            tree = self.read_tree(self.path)
        except (OSError, ValueError) as exc:
            raise ValueError(f"cannot read schematic {self.path}: {exc}") from exc
        if sexpr.tag(tree) != "kicad_sch":
            raise ValueError(f"not a KiCad schematic: {self.path}")
        self.preload_aliases(self.path, set())
        root_uuid = sexpr.value(tree, "uuid", "")
        if not root_uuid:
            self.unsupported_at("/", "root schematic has no UUID")
            root_uuid = self.project_name
        self.sheet(self.path, "/" + root_uuid, ())
        self.annotate_labels()
        self.join_points()
        self.join_wires()
        self.join_aliases()
        bus_groups: dict[Node, list[BusSpec]] = defaultdict(list)
        for label in self.labels:
            if label.bus and label.spec is not None:
                root = self.graph.root(label.node)
                if label.spec not in bus_groups[root]:
                    bus_groups[root].append(label.spec)
        for bus in self.buses:
            bus_groups[self.graph.root(bus.node)]
        bus_instances: dict[Node, list[tuple[str, BusSpec]]] = defaultdict(list)
        for label in self.labels:
            if label.bus and label.spec is not None:
                bus_instances[self.graph.root(label.node)].append((label.sheet, label.spec))
        for node, spec in self.bus_specs.items():
            root = self.graph.root(node)
            if spec not in bus_groups[root]:
                bus_groups[root].append(spec)
            bus_instances[root].append((node[0], spec))
        # Physically connected bus groups join corresponding member
        # identities, not their display prefixes.  Thus I2C{SCL,SDA} connected
        # to I2C_54{SCL,SDA} merges SCL with SCL and SDA with SDA, while a
        # partial overlap {P,Q} and {P,R} only merges P.
        for root, instances in bus_instances.items():
            for index, (scope, spec) in enumerate(instances):
                for other_scope, other in instances[index + 1:]:
                    for key in spec.key_set & other.key_set:
                        self.graph.join(
                            self.member_node(scope, spec.by_key[key]),
                            self.member_node(other_scope, other.by_key[key]),
                        )
        for root, specs in bus_groups.items():
            if not specs:
                self.unsupported_at(root[0], "bus group has no vector, group, or alias label")
        all_nets = self.build_nets()
        self._assign_netclasses(all_nets, bus_instances)
        nets = [net for net in all_nets if net.pins]
        for entry in self.bus_entries:
            if entry.bus_node is not None:
                entry.bus_root = self.graph.root(entry.bus_node)
            if entry.wire_node is not None:
                entry.wire_root = self.graph.root(entry.wire_node)
        roots = {node: self.graph.root(node) for node in self.graph.parent}
        return Connectivity(
            path=self.path,
            project=self.project_name,
            sheets=self.sheets,
            pins=self.pins,
            symbols=self.symbols,
            labels=self.labels,
            wires=self.wires,
            buses=self.buses,
            bus_entries=self.bus_entries,
            no_connects=self.no_connects,
            junctions=self.junctions,
            nets=nets,
            all_nets=all_nets,
            aliases=self.aliases,
            unsupported=sorted(set(self.unsupported)),
            variable_issues=self.variable_issues,
            bus_alias_conflicts=self.bus_alias_conflicts,
            bus_specs=self.bus_specs,
            bus_groups=dict(bus_groups),
            roots=roots,
            root_scope="/" + root_uuid,
        )


def resolve(path, project_name: str | None = None,
            variables: dict[str, str] | None = None) -> Connectivity:
    path = Path(path)
    return Resolver(path, project_name or path.stem, variables).run()
