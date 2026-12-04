"""Standalone electrical rules check for KiCad schematics.

The connectivity graph is resolved by :mod:`kicad_scene.connectivity`; this
module only applies policy.  The default profile is intentionally smaller than
KiCad's configurable ERC: it implements the checks that matter for deterministic
agent workflows and reports every construct it cannot represent.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
import json
from pathlib import Path

from . import connectivity, project
from .connectivity import Pin

PROFILE = "scene-erc-v2"
SCHEMA = "scene-erc/2"

# KiCad's default 12x12 pin conflict map in enum order:
# input, output, bidirectional, tri_state, passive, free, unspecified,
# power_in, power_out, open_collector, open_emitter, no_connect.
PIN_ORDER = [
    "input", "output", "bidirectional", "tri_state", "passive", "free",
    "unspecified", "power_in", "power_out", "open_collector", "open_emitter",
    "no_connect",
]
PIN_INDEX = {name: index for index, name in enumerate(PIN_ORDER)}
DEFAULT_PIN_MAP = (
    (0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2),
    (0, 2, 0, 1, 0, 0, 1, 0, 2, 2, 2, 2),
    (0, 0, 0, 0, 0, 0, 1, 0, 1, 0, 1, 2),
    (0, 1, 0, 0, 0, 0, 1, 1, 2, 1, 1, 2),
    (0, 0, 0, 0, 0, 0, 1, 0, 0, 0, 0, 2),
    (0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 2),
    (1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 2),
    (0, 0, 0, 1, 0, 0, 1, 0, 0, 0, 0, 2),
    (0, 2, 1, 2, 0, 0, 1, 0, 2, 2, 2, 2),
    (0, 2, 0, 1, 0, 0, 1, 0, 2, 0, 0, 2),
    (0, 2, 1, 1, 0, 0, 1, 0, 2, 0, 0, 2),
    (2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2),
)

DEFAULT_SEVERITY = {
    "pin_not_connected": "error",
    "pin_not_driven": "error",
    "power_pin_not_driven": "error",
    "pin_to_pin": "warning",
    "duplicate_pins": "error",
    "hier_label_mismatch": "error",
    "no_connect_connected": "warning",
    "no_connect_dangling": "warning",
    "label_dangling": "error",
    "isolated_pin_label": "warning",
    "similar_labels": "warning",
    "similar_power": "warning",
    "similar_label_and_power": "warning",
    "same_local_global_label": "warning",
    "same_local_global_power": "warning",
    "different_unit_net": "error",
    "different_unit_footprint": "error",
    "different_unit_value": "error",
    "bus_definition_conflict": "error",
    "multiple_net_names": "warning",
    "net_not_bus_member": "warning",
    "bus_to_bus_conflict": "error",
    "bus_to_net_conflict": "error",
    "bus_entry_needed": "error",
    "unresolved_variable": "error",
    "wire_dangling": "error",
    "unconnected_wire_endpoint": "warning",
    "unannotated": "error",
    "duplicate_reference": "error",
    "extra_units": "error",
    "missing_unit": "warning",
    "missing_input_pin": "warning",
    "missing_bidi_pin": "warning",
    "missing_power_pin": "error",
    "unit_value_mismatch": "error",
    "ground_pin_not_ground": "warning",
    "four_way_junction": "warning",
    "label_multiple_wires": "warning",
    "stacked_pin_name": "warning",
}

RULE_KEYS = {
    "ERC-PIN-UNCONNECTED": "pin_not_connected",
    "ERC-INPUT-UNDRIVEN": "pin_not_driven",
    "ERC-POWER-UNDRIVEN": "power_pin_not_driven",
    "ERC-OUTPUT-CONFLICT": "pin_to_pin",
    "ERC-PIN-CONFLICT": "pin_to_pin",
    "ERC-DUPLICATE-PIN": "duplicate_pins",
    "ERC-SHEET-PORT": "hier_label_mismatch",
    "ERC-NC-CONNECTED": "no_connect_connected",
    "ERC-NC-MISPLACED": "no_connect_dangling",
    "ERC-NC-PIN": "no_connect_connected",
    "ERC-LABEL-DANGLING": "label_dangling",
    "ERC-WIRE-DANGLING": "wire_dangling",
    "ERC-UNCONNECTED-WIRE-ENDPOINT": "unconnected_wire_endpoint",
    "ERC-UNRESOLVED-VARIABLE": "unresolved_variable",
    "ERC-BUS-ALIAS-CONFLICT": "bus_definition_conflict",
    "ERC-BUS-TO-NET": "bus_to_net_conflict",
    "ERC-BUS-TO-BUS": "bus_to_bus_conflict",
    "ERC-NET-NOT-BUS-MEMBER": "net_not_bus_member",
    "ERC-BUS-ENTRY-CONFLICT": "net_not_bus_member",
    "ERC-MULTIPLE-NET-NAMES": "multiple_net_names",
    "ERC-DIFFERENT-UNIT-NET": "different_unit_net",
    "ERC-DIFFERENT-UNIT-FP": "different_unit_footprint",
    "ERC-DIFFERENT-UNIT-VALUE": "different_unit_value",
    "ERC-UNANNOTATED": "unannotated",
    "ERC-DUPLICATE-REF": "duplicate_reference",
    "ERC-EXTRA-UNIT": "extra_units",
    "ERC-MISSING-UNIT": "missing_unit",
    "ERC-SIMILAR-LABELS": "similar_labels",
    "ERC-SAME-LOCAL-GLOBAL": "same_local_global_label",
}

DRIVING_PIN_TYPES = {"output", "bidirectional", "tri_state", "passive", "power_out"}
DRIVING_POWER_PIN_TYPES = {"power_out"}


@dataclass(slots=True)
class ErcConfig:
    pin_map: tuple[tuple[int, ...], ...] = DEFAULT_PIN_MAP
    severities: dict[str, str] = field(default_factory=dict)
    exclusions: list[tuple[str, str]] = field(default_factory=list)
    variables: dict[str, str] = field(default_factory=dict)
    source: str = "default"
    unsupported: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def severity(self, key: str) -> str:
        return self.severities.get(key, DEFAULT_SEVERITY.get(key, "error"))

    def matrix(self, first: str, second: str) -> int:
        return int(self.pin_map[PIN_INDEX[first]][PIN_INDEX[second]])

    def ignored(self, key: str) -> bool:
        return self.severity(key) == "ignore"

    def to_dict(self) -> dict:
        overrides = sorted(self.severities.items())
        return {
            "source": self.source,
            "pin_map": "project" if self.pin_map != DEFAULT_PIN_MAP else "default",
            "severity_overrides": {key: value for key, value in overrides},
            "exclusions": len(self.exclusions),
            "unsupported": list(self.unsupported),
            "warnings": list(self.warnings),
        }


def _load_json(path: Path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise ValueError(f"project JSON could not be read: {path}: {exc}") from exc
    return data if isinstance(data, dict) else {}


def config_for(path: Path, project_name: str) -> ErcConfig:
    """Read supported ERC settings from the sibling project file."""
    project_path = path if path.suffix.lower() == ".kicad_pro" else path.with_suffix(".kicad_pro")
    config = ErcConfig()
    if not project_path.is_file():
        return config
    try:
        data = _load_json(project_path)
    except ValueError as exc:
        config.unsupported.append(str(exc))
        return config
    config.source = project_path.name
    variables = data.get("text_variables", {})
    if isinstance(variables, dict):
        config.variables = {str(key): str(value) for key, value in variables.items() if isinstance(value, str)}
    erc = data.get("erc", {})
    if not isinstance(erc, dict):
        config.unsupported.append("project ERC settings are not an object; defaults used")
        return config
    raw_map = erc.get("pin_map")
    if raw_map is not None:
        valid = True
        matrix = []
        try:
            for row in raw_map:
                if not isinstance(row, list) or len(row) != len(PIN_ORDER):
                    valid = False
                    break
                matrix.append(tuple(int(value) for value in row))
            if len(matrix) != len(PIN_ORDER):
                valid = False
        except (TypeError, ValueError):
            valid = False
        if valid and all(value in (0, 1, 2) for row in matrix for value in row):
            config.pin_map = tuple(matrix)
        else:
            config.unsupported.append("project ERC pin_map is invalid; default pin conflicts used")
    raw_severity = erc.get("rule_severities")
    if isinstance(raw_severity, dict):
        for key, value in raw_severity.items():
            if not isinstance(key, str) or not isinstance(value, str):
                continue
            if value not in ("error", "warning", "ignore"):
                config.unsupported.append(f"unsupported ERC severity {value!r} for {key}")
                continue
            config.severities[key] = value
    elif raw_severity is not None:
        config.unsupported.append("project ERC rule_severities is not an object")
    raw_exclusions = erc.get("erc_exclusions")
    if isinstance(raw_exclusions, list):
        for entry in raw_exclusions:
            if isinstance(entry, str):
                config.exclusions.append((entry, ""))
            elif isinstance(entry, list) and entry and isinstance(entry[0], str):
                config.exclusions.append((entry[0], str(entry[1]) if len(entry) > 1 else ""))
            else:
                config.unsupported.append("unsupported ERC exclusion entry")
    elif raw_exclusions is not None:
        config.unsupported.append("project ERC erc_exclusions is not an array")
    for key in erc:
        if key not in {"pin_map", "rule_severities", "erc_exclusions", "meta"}:
            config.warnings.append(f"unknown project ERC setting {key!r} ignored")
    return config


def _finding_id(rule: str, keys) -> str:
    return sha256(repr((rule, sorted(set(keys)))).encode()).hexdigest()[:20]


class Checker:
    def __init__(self, conn: connectivity.Connectivity, config: ErcConfig):
        self.conn = conn
        self.config = config
        self.findings = []
        self.excluded = []
        self.exclusion_entries = []
        self.net_by_root = {net.root: net for net in conn.all_nets}
        self.pin_net = {pin.node: self.net_by_root.get(self._root(pin.node)) for pin in conn.pins}
        self._prepare_exclusions()

    def _root(self, node):
        return self.conn.roots.get(node, node)

    def _prepare_exclusions(self):
        for serialized, comment in self.config.exclusions:
            parts = serialized.split("|")
            if len(parts) < 5:
                self.config.unsupported.append(f"unsupported ERC exclusion format: {serialized[:80]}")
                continue
            key = parts[0]
            try:
                position = (int(parts[1]), int(parts[2]))
            except ValueError:
                position = None
            self.exclusion_entries.append({
                "key": key, "position": position, "items": [parts[3], parts[4]],
                "sheet_path": parts[5] if len(parts) > 5 else "",
                "main_path": parts[6] if len(parts) > 6 else "",
                "aux_path": parts[7] if len(parts) > 7 else "",
                "comment": comment, "serialized": serialized,
            })

    def finding(self, rule: str, message: str, keys, *, severity=None,
                native_key: str | None = None, objects=None):
        keys = sorted(set(keys))
        key = native_key or RULE_KEYS.get(rule, rule)
        level = severity or self.config.severity(key)
        if level == "ignore" or self.config.ignored(key):
            return
        uid = _finding_id(rule, keys)
        record = {
            "id": uid,
            "rule": rule,
            "severity": level,
            "message": message,
            "items": keys,
            "native_type": key,
        }
        if objects:
            record["objects"] = objects
        if self._is_excluded(record):
            record["excluded"] = True
            self.excluded.append(record)
            return
        self.findings.append(record)

    def _is_excluded(self, record) -> bool:
        if not self.exclusion_entries:
            return False
        item_ids = {value for obj in record.get("objects", []) for value in (obj.get("uuid", ""), obj.get("parent", "")) if value}
        for exclusion in self.exclusion_entries:
            if exclusion["key"] != record["native_type"]:
                continue
            if any(value and value in item_ids for value in exclusion["items"]):
                return True
        return False

    def run(self) -> dict:
        self.check_annotation()
        self.check_units()
        self.check_net_policy()
        self.check_no_connects()
        self.check_hierarchy()
        self.check_buses()
        self.check_wires()
        self.check_labels()
        self.check_variables()
        findings = sorted(self.findings, key=lambda item: (item["rule"], item["id"]))
        excluded = sorted(self.excluded, key=lambda item: (item["rule"], item["id"]))
        nets = []
        for net in self.conn.nets:
            candidates = sorted(
                (alias for alias in net.aliases if not alias.implicit),
                key=lambda alias: (self._priority(alias.kind), alias.name.casefold(), alias.name, alias.sheet),
            )
            aliases = []
            seen = set()
            for alias in candidates:
                key = (alias.name, alias.sheet, alias.kind)
                if key in seen:
                    continue
                seen.add(key)
                aliases.append({
                    "name": alias.name,
                    "sheet": alias.sheet,
                    "kind": alias.kind,
                    "global": alias.kind in ("global", "power"),
                })
            pins = [self._pin_dict(pin) for pin in net.pins]
            nets.append({
                "name": net.name,
                "unnamed": net.unnamed,
                "aliases": aliases,
                "pins": pins,
            })
        status = "incomplete" if self.conn.unsupported else ("violations" if findings else "clean")
        return {
            "schema": SCHEMA,
            "profile": PROFILE,
            "status": status,
            "sheets": self.conn.sheets,
            "pins": len(self.conn.pins),
            "nets": nets,
            "findings": findings,
            "excluded": excluded,
            "unsupported": list(self.conn.unsupported),
            "config": self.config.to_dict(),
            "policy": (
                "Independent scene profile. Supports documented scalar connectivity, "
                "bus vectors/groups/aliases, hierarchical sheets, power symbols, "
                "duplicate-pin jumpers and a configurable pin-conflict matrix. "
                "KiCad library, footprint and simulation checks are out of scope."
            ),
        }

    @staticmethod
    def _priority(kind: str) -> int:
        return {"global": 0, "power": 1, "power_local": 1, "local": 2,
                "hier": 3, "sheet": 4, "bus": 5}.get(kind, 9)

    @staticmethod
    def _pin_dict(pin: Pin) -> dict:
        return {
            "sheet": pin.sheet,
            "symbol": pin.symbol,
            "uuid": pin.uuid,
            "reference": pin.reference,
            "number": pin.number,
            "name": pin.name,
            "type": pin.type,
            "at": list(pin.at),
            "on_board": pin.on_board,
        }

    def check_annotation(self):
        by_reference = defaultdict(list)
        for symbol in self.conn.symbols:
            reference = symbol.reference
            if not reference or reference.endswith("?"):
                self.finding(
                    "ERC-UNANNOTATED",
                    f"Unannotated symbol {symbol.lib_id}",
                    [f"{symbol.sheet}:{symbol.uuid}"],
                    objects=[{"uuid": symbol.uuid, "sheet": symbol.sheet}],
                )
                continue
            by_reference[reference].append(symbol)
        for reference, symbols in sorted(by_reference.items()):
            if reference.startswith("#"):
                continue
            libs = {symbol.lib_id for symbol in symbols}
            units = [symbol.unit for symbol in symbols]
            duplicate = len(libs) > 1 or len(set(units)) != len(units)
            if not duplicate and len(units) > 1:
                maximum = max(symbol.unit_count for symbol in symbols)
                duplicate = any(unit > maximum for unit in units)
            if duplicate:
                self.finding(
                    "ERC-DUPLICATE-REF",
                    f"Duplicate reference {reference}",
                    [f"{symbol.sheet}:{symbol.uuid}" for symbol in symbols],
                    objects=[{"uuid": symbol.uuid, "sheet": symbol.sheet} for symbol in symbols],
                )
            multiunit = (len(libs) == 1 and len(units) > 1
                         and len(set(units)) == len(units))
            if multiunit:
                values = {symbol.value for symbol in symbols if symbol.value}
                if len(values) > 1:
                    self.finding(
                        "ERC-DIFFERENT-UNIT-VALUE",
                        f"Units of {reference} have different values: {', '.join(sorted(values))}",
                        [f"{symbol.sheet}:{symbol.uuid}" for symbol in symbols],
                        objects=[{"uuid": symbol.uuid, "sheet": symbol.sheet} for symbol in symbols],
                    )
                footprints = {symbol.footprint for symbol in symbols if symbol.footprint}
                if len(footprints) > 1:
                    self.finding(
                        "ERC-DIFFERENT-UNIT-FP",
                        f"Units of {reference} have different footprints",
                        [f"{symbol.sheet}:{symbol.uuid}" for symbol in symbols],
                        objects=[{"uuid": symbol.uuid, "sheet": symbol.sheet} for symbol in symbols],
                    )

    def check_units(self):
        by_reference = defaultdict(list)
        for symbol in self.conn.symbols:
            if symbol.reference and not symbol.reference.endswith("?") and not symbol.reference.startswith("#"):
                by_reference[symbol.reference].append(symbol)
        for reference, symbols in sorted(by_reference.items()):
            libs = {symbol.lib_id for symbol in symbols}
            if len(libs) != 1:
                continue
            maximum = max(symbol.unit_count for symbol in symbols)
            placed = {symbol.unit for symbol in symbols}
            for symbol in symbols:
                if symbol.unit > maximum:
                    self.finding(
                        "ERC-EXTRA-UNIT",
                        f"{reference} unit {symbol.unit} exceeds symbol unit count {maximum}",
                        [f"{symbol.sheet}:{symbol.uuid}"],
                        objects=[{"uuid": symbol.uuid, "sheet": symbol.sheet}],
                    )
            missing = sorted(set(range(1, maximum + 1)) - placed)
            if missing:
                self.finding(
                    "ERC-MISSING-UNIT",
                    f"{reference} is missing unit(s) {', '.join(map(str, missing))}",
                    [f"{symbol.sheet}:{symbol.uuid}" for symbol in symbols],
                    objects=[{"uuid": symbol.uuid, "sheet": symbol.sheet} for symbol in symbols],
                )
        # Duplicate pin numbers are allowed when all copies land on one net.
        for symbol in self.conn.symbols:
            by_number = defaultdict(list)
            for pin in symbol.pins:
                by_number[pin.number].append(pin)
            for number, pins in sorted(by_number.items()):
                if len(pins) < 2:
                    continue
                roots = {self._root(pin.node) for pin in pins}
                if len(roots) > 1:
                    self.finding(
                        "ERC-DUPLICATE-PIN",
                        f"Pins numbered {number} on {symbol.reference} are connected to different nets",
                        [pin.key for pin in pins],
                        objects=[{"uuid": pin.uuid, "sheet": pin.sheet, "parent": symbol.uuid} for pin in pins],
                    )
        # A shared physical pin in different units must resolve to one net.
        shared = defaultdict(list)
        for pin in self.conn.pins:
            if not pin.reference.startswith("#"):
                shared[(pin.reference, pin.number)].append(pin)
        for (reference, number), pins in sorted(shared.items()):
            units = {pin.unit for pin in pins}
            if len(units) < 2:
                continue
            roots = {self._root(pin.node) for pin in pins}
            if len(roots) > 1:
                self.finding(
                    "ERC-DIFFERENT-UNIT-NET",
                    f"Pin {number} on {reference} is connected to different nets in different units",
                    [pin.key for pin in pins],
                    objects=[{"uuid": pin.uuid, "sheet": pin.sheet} for pin in pins],
                )

    def check_net_policy(self):
        for net in self.conn.all_nets:
            if not net.pins:
                continue
            has_nc = bool(net.no_connects)
            pin_types = {pin.type for pin in net.pins}
            # Pin not connected: a singleton pin with no label, sheet pin or
            # no-connect exemption.
            if len(net.pins) == 1 and not has_nc:
                pin = net.pins[0]
                on_bus = any(bus.sheet == pin.sheet and connectivity.on_segment(pin.at, bus.a, bus.b)
                             for bus in self.conn.buses)
                if pin.type not in ("no_connect", "free") and not net.labels and not on_bus:
                    self.finding(
                        "ERC-PIN-UNCONNECTED",
                        f"{pin.display} is unconnected",
                        [pin.key],
                        objects=[{"uuid": pin.uuid, "sheet": pin.sheet, "parent": pin.symbol}],
                    )
            if "power_in" in pin_types and not has_nc:
                if not any(pin.type in DRIVING_POWER_PIN_TYPES for pin in net.pins):
                    pins = [pin for pin in net.pins if pin.type == "power_in"]
                    self.finding(
                        "ERC-POWER-UNDRIVEN",
                        f"{pins[0].display} has no power output driver"
                        + (f" ({len(pins)} power input pins on net)" if len(pins) > 1 else ""),
                        [pin.key for pin in pins],
                        objects=[{"uuid": pin.uuid, "sheet": pin.sheet, "parent": pin.symbol}
                                 for pin in pins],
                    )
            elif "input" in pin_types and not has_nc:
                if not any(pin.type in DRIVING_PIN_TYPES for pin in net.pins):
                    pins = [pin for pin in net.pins if pin.type == "input"]
                    self.finding(
                        "ERC-INPUT-UNDRIVEN",
                        f"{pins[0].display} has no driver on its net"
                        + (f" ({len(pins)} input pins on net)" if len(pins) > 1 else ""),
                        [pin.key for pin in pins],
                        objects=[{"uuid": pin.uuid, "sheet": pin.sheet, "parent": pin.symbol}
                                 for pin in pins],
                    )
            self.check_pin_matrix(net)
            self.check_net_names(net)

    def check_pin_matrix(self, net):
        if self.config.ignored("pin_to_pin"):
            return
        for index, first in enumerate(net.pins):
            if first.type == "no_connect":
                continue
            for second in net.pins[index + 1:]:
                if second.type == "no_connect":
                    continue
                if self._stacked(first, second):
                    continue
                value = self.config.matrix(first.type, second.type)
                if value == 0:
                    continue
                if first.type in ("output", "power_out") and second.type in ("output", "power_out"):
                    rule = "ERC-OUTPUT-CONFLICT"
                    message = f"{first.display} and {second.display} are both outputs"
                else:
                    rule = "ERC-PIN-CONFLICT"
                    message = (f"Pins of type {first.type.replace('_', ' ')} and "
                               f"{second.type.replace('_', ' ')} are connected")
                self.finding(
                    rule, message, [first.key, second.key],
                    severity="error" if value == 2 else "warning",
                    objects=[
                        {"uuid": first.uuid, "sheet": first.sheet, "parent": first.symbol},
                        {"uuid": second.uuid, "sheet": second.sheet, "parent": second.symbol},
                    ],
                )

    @staticmethod
    def _stacked(first: Pin, second: Pin) -> bool:
        if first.symbol != second.symbol or first.at != second.at or first.name != second.name:
            return False
        return (first.type == second.type
                or first.type in ("passive", "free")
                or second.type in ("passive", "free"))

    def check_net_names(self, net):
        if self.config.ignored("multiple_net_names"):
            return
        by_sheet = defaultdict(set)
        for alias in net.aliases:
            if not alias.implicit and alias.kind not in ("bus", "sheet"):
                by_sheet[alias.sheet].add(alias.name)
        for sheet, names in sorted(by_sheet.items()):
            if len(names) > 1:
                self.finding(
                    "ERC-MULTIPLE-NET-NAMES",
                    f"Multiple names are attached to one net on {sheet}: {', '.join(sorted(names))}",
                    [f"{sheet}:{name}" for name in sorted(names)],
                    severity="warning",
                )

    def check_no_connects(self):
        by_root = self.net_by_root
        for marker in self.conn.no_connects:
            net = by_root.get(self._root(marker.node))
            pins_here = [pin for pin in self.conn.pins
                         if pin.sheet == marker.sheet and pin.at == marker.at]
            if not pins_here:
                # KiCad silently accepts a marker attached to a labelled
                # net/wire rather than a pin; only a fully isolated marker is
                # reported as dangling in the scene profile.
                if net is not None and (net.wires or net.labels):
                    continue
                self.finding(
                    "ERC-NC-MISPLACED",
                    "No-connect marker has no pin",
                    [f"{marker.sheet}:{marker.at}"],
                    objects=[{"uuid": marker.uuid, "sheet": marker.sheet, "position": list(marker.at)}],
                )
                continue
            if len(net.pins) > 1 or net.wires or net.labels:
                self.finding(
                    "ERC-NC-CONNECTED",
                    "No-connect marker is on a connected pin or net",
                    [f"{marker.sheet}:{marker.at}"],
                    objects=[{"uuid": marker.uuid, "sheet": marker.sheet, "position": list(marker.at)}],
                )
        for pin in self.conn.pins:
            if pin.type != "no_connect":
                continue
            net = by_root.get(self._root(pin.node))
            if net is not None and (len(net.pins) > 1 or net.wires or net.labels):
                self.finding(
                    "ERC-NC-PIN",
                    f"{pin.display} is an unconnected pin type but is connected",
                    [pin.key],
                    objects=[{"uuid": pin.uuid, "sheet": pin.sheet, "parent": pin.symbol}],
                )

    def check_hierarchy(self):
        root_scope = self.conn.root_scope
        for sheet_pin in (label for label in self.conn.labels if label.kind == "sheet"):
            matches = [label for label in self.conn.labels
                       if label.kind == "hier" and label.sheet == sheet_pin.child_sheet
                       and label.name == sheet_pin.name]
            if not matches:
                self.finding(
                    "ERC-SHEET-PORT",
                    f"Sheet pin {sheet_pin.name} has no matching child label",
                    [f"{sheet_pin.child_sheet}:{sheet_pin.name}"],
                    objects=[{"uuid": sheet_pin.uuid, "sheet": sheet_pin.sheet}],
                )
            elif sheet_pin.spec is not None:
                for match in matches:
                    if match.spec is not None and match.spec.key_set != sheet_pin.spec.key_set:
                        self.finding(
                            "ERC-SHEET-PORT",
                            f"Sheet pin {sheet_pin.name} and child label {match.name} have different bus members",
                            [f"{sheet_pin.sheet}:{sheet_pin.uuid}", f"{match.sheet}:{match.uuid}"],
                            objects=[{"uuid": sheet_pin.uuid, "sheet": sheet_pin.sheet},
                                     {"uuid": match.uuid, "sheet": match.sheet}],
                        )
        for label in (item for item in self.conn.labels if item.kind == "hier"):
            parent = any(sheet_pin.child_sheet == label.sheet and sheet_pin.name == label.name
                         for sheet_pin in self.conn.labels if sheet_pin.kind == "sheet")
            if label.sheet == root_scope:
                self.finding(
                    "ERC-SHEET-PORT",
                    f"Hierarchical label {label.name} has no parent sheet",
                    [f"{label.sheet}:{label.name}"],
                    objects=[{"uuid": label.uuid, "sheet": label.sheet}],
                )
            elif not parent:
                self.finding(
                    "ERC-SHEET-PORT",
                    f"Hierarchical label {label.name} has no matching sheet pin",
                    [f"{label.sheet}:{label.name}"],
                    objects=[{"uuid": label.uuid, "sheet": label.sheet}],
                )

    def check_buses(self):
        for name, first, second in self.conn.bus_alias_conflicts:
            self.finding(
                "ERC-BUS-ALIAS-CONFLICT",
                f"Bus alias {name} has conflicting member lists",
                [f"bus_alias:{name}"],
            )
        # Buses connected together must share at least one member.
        for root, specs in self.conn.bus_groups.items():
            unique = [spec.key_set for spec in specs]
            if len(unique) > 1 and not frozenset.intersection(*unique):
                self.finding(
                    "ERC-BUS-TO-BUS",
                    "Buses are connected but share no members",
                    [f"bus:{root}"],
                )
        # A wire, pin or junction touching a bus without a bus entry is a
        # bus-to-net conflict.  Bus labels themselves are exempt.
        for bus in self.conn.buses:
            for pin in self.conn.pins:
                if pin.sheet == bus.sheet and connectivity.on_segment(pin.at, bus.a, bus.b):
                    self.finding(
                        "ERC-BUS-TO-NET",
                        f"Pin {pin.display} is directly connected to a bus",
                        [pin.key],
                        objects=[{"uuid": pin.uuid, "sheet": pin.sheet, "parent": pin.symbol}],
                    )
            for wire in self.conn.wires:
                if wire.sheet != bus.sheet:
                    continue
                touches = connectivity.on_segment(wire.a, bus.a, bus.b) or connectivity.on_segment(wire.b, bus.a, bus.b)
                if touches and not self._bus_entry_at(wire.sheet, wire.a if connectivity.on_segment(wire.a, bus.a, bus.b) else wire.b):
                    self.finding(
                        "ERC-BUS-TO-NET",
                        "Wire is directly connected to a bus without a bus entry",
                        [f"{wire.sheet}:{wire.uuid}"],
                        objects=[{"uuid": wire.uuid, "sheet": wire.sheet}],
                    )
            for label in self.conn.labels:
                if not label.bus and label.sheet == bus.sheet and connectivity.on_segment(label.at, bus.a, bus.b):
                    self.finding(
                        "ERC-BUS-TO-NET",
                        f"Label {label.name} is directly connected to a bus",
                        [f"{label.sheet}:{label.uuid}"],
                        objects=[{"uuid": label.uuid, "sheet": label.sheet}],
                    )
        for entry in self.conn.bus_entries:
            specs = self.conn.bus_groups.get(entry.bus_root, []) if entry.bus_root else []
            net = self.net_by_root.get(entry.wire_root) if entry.wire_root else None
            names = [alias.name for alias in (net.aliases if net else []) if not alias.implicit]
            if not names:
                self.finding(
                    "ERC-BUS-ENTRY-CONFLICT",
                    "Bus entry connects an unnamed net",
                    [f"{entry.sheet}:{entry.uuid}"],
                    severity="warning",
                    objects=[{"uuid": entry.uuid, "sheet": entry.sheet}],
                )
                continue
            members = set().union(*(spec.member_set for spec in specs)) if specs else set()
            if members and not any(name in members for name in names):
                self.finding(
                    "ERC-NET-NOT-BUS-MEMBER",
                    f"Net {names[0]} is connected to a bus but is not a bus member",
                    [f"{entry.sheet}:{entry.uuid}"] + [f"{entry.sheet}:{name}" for name in names],
                    severity="warning",
                    objects=[{"uuid": entry.uuid, "sheet": entry.sheet}],
                )

    def _bus_entry_at(self, sheet, point):
        return any(entry.sheet == sheet and entry.wire_point == point for entry in self.conn.bus_entries)

    def check_wires(self):
        pins_at = defaultdict(int)
        labels_at = defaultdict(int)
        ncs_at = defaultdict(int)
        junctions_at = defaultdict(int)
        entries_at = defaultdict(int)
        for pin in self.conn.pins:
            pins_at[(pin.sheet, pin.at)] += 1
        for label in self.conn.labels:
            labels_at[(label.sheet, label.at)] += 1
        for marker in self.conn.no_connects:
            ncs_at[(marker.sheet, marker.at)] += 1
        for scope, location, _node in self.conn.junctions:
            junctions_at[(scope, location)] += 1
        for entry in self.conn.bus_entries:
            if entry.wire_point is not None:
                entries_at[(entry.sheet, entry.wire_point)] += 1
        endpoints = defaultdict(list)
        for wire in self.conn.wires:
            endpoints[(wire.sheet, wire.a)].append(wire)
            endpoints[(wire.sheet, wire.b)].append(wire)
        for wire in sorted(self.conn.wires, key=lambda item: (item.sheet, item.uuid, item.a, item.b)):
            missing = []
            for index, location in ((0, wire.a), (1, wire.b)):
                point_key = (wire.sheet, location)
                connected = bool(
                    pins_at.get(point_key) or labels_at.get(point_key)
                    or ncs_at.get(point_key) or junctions_at.get(point_key)
                    or entries_at.get(point_key)
                    or len(endpoints.get(point_key, [])) > 1
                )
                if not connected:
                    for other in self.conn.wires:
                        if other is not wire and other.sheet == wire.sheet and connectivity.on_segment(location, other.a, other.b):
                            connected = True
                            break
                if not connected:
                    connected = any(
                        bus.sheet == wire.sheet and connectivity.on_segment(location, bus.a, bus.b)
                        for bus in self.conn.buses
                    )
                if not connected:
                    missing.append((index, location))
            if not missing:
                continue
            if len(missing) == 2:
                self.finding(
                    "ERC-WIRE-DANGLING",
                    "Wire is not connected to anything",
                    [f"{wire.sheet}:{wire.uuid}"],
                    objects=[{"uuid": wire.uuid, "sheet": wire.sheet, "position": list(wire.a)}],
                )
            for index, location in missing:
                self.finding(
                    "ERC-UNCONNECTED-WIRE-ENDPOINT",
                    "Wire endpoint is unconnected",
                    [f"{wire.sheet}:{wire.uuid}:{index}"],
                    objects=[{"uuid": wire.uuid, "sheet": wire.sheet, "position": list(location)}],
                )

    def check_labels(self):
        for net in self.conn.all_nets:
            if net.pins:
                continue
            dangling = [label for label in net.labels
                        if label.kind in ("local", "global") and not label.bus]
            if dangling:
                self.finding(
                    "ERC-LABEL-DANGLING",
                    f"Label {dangling[0].name} is not connected to any pin",
                    [f"{label.sheet}:{label.uuid}" for label in dangling],
                    objects=[{"uuid": label.uuid, "sheet": label.sheet} for label in dangling],
                )

    def check_variables(self):
        for scope, what, missing, raw in self.conn.variable_issues:
            self.finding(
                "ERC-UNRESOLVED-VARIABLE",
                f"Unresolved variable in {what}: {', '.join(missing)}",
                [f"{scope}:{what}"],
                objects=[{"uuid": "", "sheet": scope, "text": raw}],
            )


def check(path) -> dict:
    """Resolve and check a modern KiCad schematic or project.

    The result is deterministic and never depends on a KiCad installation.
    """
    path = Path(path)
    project_name = path.stem
    warnings: list[str] = []
    config_path = path
    original = path
    if path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(path)
        if resolution.schematic is None:
            raise ValueError("project has no schematic")
        path = resolution.schematic
        warnings.extend(resolution.warnings)
        config_path = original
    elif path.suffix.lower() != ".kicad_sch":
        raise ValueError("ERC requires a .kicad_sch or .kicad_pro")
    config = config_for(config_path, project_name)
    config.unsupported.extend(warnings)
    conn = connectivity.resolve(path, project_name, config.variables)
    checker = Checker(conn, config)
    report = checker.run()
    report["unsupported"] = sorted(set(report["unsupported"]) | set(config.unsupported))
    if report["unsupported"]:
        report["status"] = "incomplete"
    # Configuration warnings are not connectivity coverage failures.
    report["config"]["warnings"] = list(config.warnings)
    return report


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
    lines.extend(f"{finding['severity']} {finding['rule']} {finding['id']}: {finding['message']}"
                 for finding in report["findings"])
    if report.get("excluded"):
        lines.append(f"excluded {len(report['excluded'])} finding(s)")
    lines.extend(f"unsupported: {item}" for item in report["unsupported"])
    lines.append(report["policy"])
    return "\n".join(lines)
