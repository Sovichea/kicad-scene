"""Independent scalar schematic connectivity and electrical rule checks.

This is a scene-specific ERC profile, not an implementation of KiCad's
configurable ERC matrix.  It operates on embedded symbol definitions and
sheet instances, not on rendered geometry or a native netlist.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import asdict, dataclass
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import re

from . import sexpr
from .geom import transform_point
from .project import resolve

PROFILE = "scene-erc-v1"
PIN_TYPES = {
    "input", "output", "bidirectional", "tri_state", "passive",
    "free", "unspecified", "power_in", "power_out", "open_collector",
    "open_emitter", "no_connect",
}
# Integer nanometres: avoid a floating-point distance tolerance that could
# connect two distinct schematic anchors.
Point = tuple[int, int]
Node = tuple[str, Point]


def _point(x, y) -> Point:
    return round(float(x) * 1_000_000), round(float(y) * 1_000_000)


def _at(node) -> Point:
    x, y = sexpr.floats(node, "at")[:2]
    return _point(x, y)


def _prop(node, name):
    return next((p[2] for p in sexpr.child_all(node, "property")
                 if len(p) > 2 and p[1].casefold() == name.casefold()), "")


def _on(p, a, b):
    return (min(a[0], b[0]) <= p[0] <= max(a[0], b[0])
            and min(a[1], b[1]) <= p[1] <= max(a[1], b[1])
            and (p[0]-a[0])*(b[1]-a[1]) == (p[1]-a[1])*(b[0]-a[0]))


class Graph:
    def __init__(self):
        self.parent = {}

    def add(self, node):
        self.parent.setdefault(node, node)
        return node

    def root(self, node):
        self.add(node)
        while self.parent[node] != node:
            self.parent[node] = self.parent[self.parent[node]]
            node = self.parent[node]
        return node

    def join(self, a, b):
        a, b = self.root(a), self.root(b)
        if a != b:
            self.parent[max(a, b)] = min(a, b)


@dataclass(frozen=True)
class Pin:
    sheet: str
    symbol: str
    uuid: str
    reference: str
    number: str
    name: str
    type: str
    at: Point

    @property
    def node(self):
        return self.sheet, self.at

    @property
    def key(self):
        return f"{self.sheet}:{self.symbol}:{self.uuid}:{self.number}"


class Checker:
    def __init__(self, path, project_name):
        self.path = path
        self.project_name = project_name
        self.graph = Graph()
        self.pins = []
        self.aliases = defaultdict(list)
        self.names = []
        self.nc = []
        self.wire_nodes = set()
        self.label_nodes = set()
        self.findings = []
        self.unsupported = set()
        self.references = defaultdict(list)
        self.sheets = 0

    def finding(self, rule, message, keys, *, severity="error"):
        keys = sorted(set(keys))
        uid = sha256(repr((rule, keys)).encode()).hexdigest()[:20]
        self.findings.append({"id": uid, "rule": rule, "severity": severity,
                              "message": message, "items": keys})

    def unsupported_at(self, sheet, message):
        self.unsupported.add(f"{sheet}: {message}")

    def alias(self, node, name, *, global_=False):
        self.aliases[(node[0], name)].append(node)
        if global_:
            self.aliases[("", name)].append(node)
        self.names.append((node, name, global_))

    def instance(self, symbol, scope):
        matches = []
        projects = sexpr.child_all(sexpr.child(symbol, "instances"), "project")
        for project in projects:
            for path in sexpr.child_all(project, "path"):
                if len(path) > 1 and path[1] == scope:
                    matches.append((project[1], path))
        preferred = [p for n, p in matches if n == self.project_name]
        paths = preferred or [p for _, p in matches]
        if len(paths) == 1:
            return (sexpr.value(paths[0], "reference", _prop(symbol, "Reference")),
                    int(sexpr.value(paths[0], "unit", sexpr.value(symbol, "unit", 1))))
        if projects:
            self.unsupported_at(scope, "missing or ambiguous symbol instance annotation")
        return _prop(symbol, "Reference"), int(sexpr.value(symbol, "unit", 1))

    def symbol(self, node, scope, library):
        lib_id = sexpr.value(node, "lib_id", "")
        symbol_id = sexpr.value(node, "uuid", "")
        if not symbol_id:
            self.unsupported_at(scope, "symbol without UUID")
            return
        lib = library.get(lib_id)
        if lib is None or sexpr.has(lib, "extends"):
            self.unsupported_at(scope, f"unresolved embedded symbol {lib_id}")
            return
        reference, unit = self.instance(node, scope)
        if not reference or reference.endswith("?"):
            self.finding("ERC-UNANNOTATED", f"Unannotated symbol {lib_id}",
                         [f"{scope}:{symbol_id}"])
        else:
            self.references[reference].append((lib_id, unit, scope, symbol_id))
        style = int(sexpr.value(node, "body_style", sexpr.value(node, "convert", 1)))
        at = sexpr.floats(node, "at")
        if len(at) < 2:
            self.unsupported_at(scope, f"missing placement for {reference}")
            return
        angle = at[2] if len(at) > 2 else 0
        mirror = sexpr.value(node, "mirror")
        if angle % 90 or mirror not in (None, "x", "y"):
            self.unsupported_at(scope, f"unsupported transform for {reference}")
            return
        pin_defs = []
        for part in sexpr.child_all(lib, "symbol"):
            match = re.search(r"_(\d+)_(\d+)$", part[1])
            if not match:
                self.unsupported_at(scope, f"unknown symbol unit format {lib_id}")
                continue
            u, s = map(int, match.groups())
            if u in (0, unit) and s in (0, style):
                pin_defs.extend(sexpr.child_all(part, "pin"))
        pin_defs.extend(sexpr.child_all(lib, "pin"))
        instance_pins = {p[1]: sexpr.value(p, "uuid", "")
                         for p in sexpr.child_all(node, "pin") if len(p) > 1}
        if not pin_defs and instance_pins:
            self.unsupported_at(scope, f"no matching pin definitions for {reference}")
        if set(instance_pins) - {sexpr.value(p, "number", "") for p in pin_defs}:
            self.unsupported_at(scope, f"instance pin absent from selected unit: {reference}")
        power = sexpr.child(lib, "power")
        seen_numbers = set()
        for p in pin_defs:
            number = sexpr.value(p, "number", "")
            name = sexpr.value(p, "name", "")
            typ = p[1]
            if not number or typ not in PIN_TYPES:
                self.unsupported_at(scope, f"unknown pin type/number on {reference}.{number}")
                continue
            x, y = sexpr.floats(p, "at")[:2]
            point = _point(*transform_point((x, -y), at[:2], angle, mirror))
            if number in seen_numbers:
                self.unsupported_at(scope, f"stacked or duplicate pin number {reference}.{number}")
                continue
            seen_numbers.add(number)
            pin = Pin(scope, symbol_id, instance_pins.get(number) or number,
                      reference, number, name, typ, point)
            self.pins.append(pin)
            self.graph.add(pin.node)
            if power is not None and typ == "power_in":
                # Modern power symbols use their Value. PWR_FLAG is a
                # power_out and must never alias unrelated supply nets.
                value = _prop(node, "Value") or _prop(lib, "Value")
                mode = power[1] if len(power) > 1 else "global"
                if value and mode in ("global", "local"):
                    self.alias(pin.node, value, global_=mode == "global")
                else:
                    self.unsupported_at(scope, f"unsupported power symbol {reference}")
            elif typ == "power_in" and sexpr.flag(p, "hide"):
                self.unsupported_at(scope, f"legacy hidden power pin {reference}.{number}")
        if sexpr.flag(lib, "duplicate_pin_numbers_are_jumpers"):
            self.unsupported_at(scope, f"jumper pin semantics on {reference}")

    def sheet(self, path, scope, ancestors):
        path = path.resolve()
        if path in ancestors:
            self.unsupported_at(scope, f"recursive sheet {path.name}")
            return {}
        try:
            tree = sexpr.parse_file(path)
        except (OSError, ValueError) as exc:
            self.unsupported_at(scope, f"cannot read sheet {path.name}: {exc}")
            return {}
        if sexpr.tag(tree) != "kicad_sch":
            self.unsupported_at(scope, "not a KiCad schematic")
            return {}
        self.sheets += 1
        library = {s[1]: s for s in sexpr.child_all(sexpr.child(tree, "lib_symbols"), "symbol")}
        for kind in ("bus", "bus_entry", "bus_alias"):
            if sexpr.child_all(tree, kind):
                self.unsupported_at(scope, "bus connectivity is not implemented")
        for symbol in sexpr.child_all(tree, "symbol"):
            self.symbol(symbol, scope, library)
        wires = []
        anchors = {p.at for p in self.pins if p.sheet == scope}
        for wire in sexpr.child_all(tree, "wire"):
            points = [_point(*p[1:3]) for p in sexpr.child_all(sexpr.child(wire, "pts"), "xy")]
            if len(points) != 2:
                self.unsupported_at(scope, "wire without exactly two endpoints")
                continue
            a, b = points
            wires.append((a, b))
            anchors.update((a, b))
        for junction in sexpr.child_all(tree, "junction"):
            anchors.add(_at(junction))
        ports = defaultdict(list)
        for kind in ("label", "global_label", "hierarchical_label"):
            for label in sexpr.child_all(tree, kind):
                name = label[1]
                if not name or "${" in name or re.search(r"\[\d+\.\.\d+\]|\{.*\}", name):
                    self.unsupported_at(scope, f"unsupported label expression {name!r}")
                    continue
                at = _at(label)
                anchors.add(at)
                n = self.graph.add((scope, at))
                self.label_nodes.add(n)
                self.alias(n, name, global_=kind == "global_label")
                if kind == "hierarchical_label":
                    ports[name].append(n)
        for marker in sexpr.child_all(tree, "no_connect"):
            at = _at(marker)
            anchors.add(at)
            self.nc.append((scope, at))
        for child in sexpr.child_all(tree, "sheet"):
            uid = sexpr.value(child, "uuid", "")
            filename = _prop(child, "Sheetfile")
            if not uid or not filename or "${" in filename:
                self.unsupported_at(scope, "unresolved sheet filename or UUID")
                continue
            child_scope = f"{scope}/{uid}"
            child_ports = self.sheet(path.parent / filename, child_scope, (*ancestors, path))
            parent_names = set()
            for pin in sexpr.child_all(child, "pin"):
                name = pin[1]
                at = _at(pin)
                anchors.add(at)
                n = self.graph.add((scope, at))
                parent_names.add(name)
                if name not in child_ports:
                    self.finding("ERC-SHEET-PORT", f"Sheet pin {name} has no matching child label",
                                 [f"{child_scope}:{name}"])
                for target in child_ports.get(name, []):
                    self.graph.join(n, target)
            for name in sorted(set(child_ports) - parent_names):
                self.finding("ERC-SHEET-PORT", f"Child label {name} has no matching sheet pin",
                             [f"{child_scope}:{name}"])
        # An unmarked interior/interior crossing has no anchor and does
        # not join. Endpoints, T junctions, explicit junctions and pins do.
        for a, b in wires:
            start = self.graph.add((scope, a))
            for p in anchors:
                if _on(p, a, b):
                    n = self.graph.add((scope, p))
                    self.graph.join(start, n)
                    self.wire_nodes.add(n)
        return ports

    def run(self):
        tree = sexpr.parse_file(self.path)
        if sexpr.tag(tree) != "kicad_sch":
            raise ValueError(f"not a KiCad schematic: {self.path}")
        root = sexpr.value(tree, "uuid", "")
        if not root:
            self.unsupported_at("/", "root schematic has no UUID")
        self.sheet(self.path, "/" + root, ())
        for nodes in self.aliases.values():
            for n in nodes[1:]:
                self.graph.join(nodes[0], n)
        groups = defaultdict(list)
        for pin in self.pins:
            groups[self.graph.root(pin.node)].append(pin)
        nc_nodes = set(self.nc)
        nc_roots = {self.graph.root(n) for n in nc_nodes}
        wire_roots = {self.graph.root(n) for n in self.wire_nodes}
        label_roots = {self.graph.root(n) for n in self.label_nodes}
        names = defaultdict(set)
        for n, name, global_ in self.names:
            names[self.graph.root(n)].add((0 if global_ else 1, n[0], name))
        for reference, entries in self.references.items():
            units = [e[1] for e in entries]
            if len(set(e[0] for e in entries)) > 1 or len(set(units)) != len(units):
                self.finding("ERC-DUPLICATE-REF", f"Duplicate reference {reference}",
                             [f"{e[2]}:{e[3]}" for e in entries])
        for n in sorted(nc_nodes):
            pins = groups.get(self.graph.root(n), [])
            if not any(p.node == n for p in pins):
                self.finding("ERC-NC-MISPLACED", "No-connect marker has no pin",
                             [f"{n[0]}:{n[1]}"])
        nets = []
        for root, pins in sorted(groups.items()):
            pins.sort(key=lambda p: p.key)
            keys = [p.key for p in pins]
            candidates = sorted(names[root])
            net_name = candidates[0][2] if candidates else ""
            nets.append({"name": net_name,
                         "aliases": [{"name": name, "sheet": scope, "global": rank == 0}
                                     for rank, scope, name in candidates],
                         "pins": [asdict(p) for p in pins]})
            marked = root in nc_roots
            if marked and (len(pins) != 1 or root in wire_roots or root in label_roots):
                self.finding("ERC-NC-CONNECTED", "No-connect marker on connected copper intent",
                             keys)
            if marked:
                if len(pins) == 1 and root not in wire_roots and root not in label_roots:
                    continue
            if len(pins) == 1:
                p = pins[0]
                if p.type not in ("no_connect", "free"):
                    self.finding("ERC-PIN-UNCONNECTED", f"{p.reference}.{p.number} is unconnected",
                                 [p.key])
            for p in pins:
                if p.type == "no_connect" and (len(pins) > 1 or root in wire_roots or root in label_roots):
                    self.finding("ERC-NC-PIN", f"{p.reference}.{p.number} must not be connected", [p.key])
            if any(p.type == "power_in" for p in pins) and not any(p.type == "power_out" for p in pins):
                for p in pins:
                    if p.type == "power_in":
                        self.finding("ERC-POWER-UNDRIVEN", f"{p.reference}.{p.number} has no power output driver", [p.key])
            if len(pins) > 1 and all(p.type == "input" for p in pins):
                self.finding("ERC-INPUT-UNDRIVEN", "Net contains only input pins", keys)
            for a, b in combinations(pins, 2):
                if a.type in ("output", "power_out") and b.type in ("output", "power_out"):
                    self.finding("ERC-OUTPUT-CONFLICT", f"{a.reference}.{a.number} and {b.reference}.{b.number} are both outputs",
                                 [a.key, b.key])
        findings = sorted(self.findings, key=lambda f: (f["rule"], f["id"]))
        return {"profile": PROFILE, "status": "incomplete" if self.unsupported else
                ("violations" if findings else "clean"),
                "sheets": self.sheets, "pins": len(self.pins), "nets": nets,
                "findings": findings, "unsupported": sorted(self.unsupported),
                "policy": "Built-in scene rules; KiCad ERC settings/exclusions are not applied."}


def check(path) -> dict:
    """Check a modern KiCad schematic/project using the built-in scalar profile."""
    path = Path(path)
    project_name = path.stem
    warnings = ()
    if path.suffix.lower() == ".kicad_pro":
        resolution = resolve(path)
        if resolution.schematic is None:
            raise ValueError("project has no schematic")
        path = resolution.schematic
        warnings = resolution.warnings
    elif path.suffix.lower() != ".kicad_sch":
        raise ValueError("ERC requires a .kicad_sch or .kicad_pro")
    checker = Checker(path, project_name)
    checker.unsupported.update(warnings)
    return checker.run()


def exit_code(report, strict=False):
    if strict and report["status"] == "incomplete":
        return 3
    if report["findings"]:
        return 1
    return 0


def report_text(report):
    lines = [f"ERC {report['status']} ({report['profile']}): "
             f"{report['sheets']} sheets, {report['pins']} pins, "
             f"{len(report['nets'])} nets, {len(report['findings'])} findings"]
    lines.extend(f"{f['severity']} {f['rule']} {f['id']}: {f['message']}"
                 for f in report["findings"])
    lines.extend(f"unsupported: {u}" for u in report["unsupported"])
    lines.append(report["policy"])
    return "\n".join(lines)
