"""Standalone schematic-to-PCB electrical parity.

Parity compares normalized physical terminal partitions, not net-name text.
The schematic side is the standalone netlist; the board side is the logical
pad-to-net assignment in the canonical PCB model.  Physical opens and shorts
are a separate check in :mod:`kicad_scene.pcb_connectivity`.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from hashlib import sha256
from pathlib import Path

from . import netlist, pcb_model, project, project_config

SCHEMA = "kicad-scene-parity/1"


def _finding_id(rule: str, keys) -> str:
    return sha256(repr((rule, tuple(sorted(keys)))).encode()).hexdigest()[:20]


@dataclass(slots=True)
class ParityFinding:
    rule: str
    severity: str
    message: str
    keys: list[str]
    details: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "id": _finding_id(self.rule, self.keys),
            "rule": self.rule,
            "severity": self.severity,
            "message": self.message,
            "items": sorted(self.keys),
            "details": self.details,
        }


@dataclass(slots=True)
class ParityReport:
    project: str
    schematic: str
    board: str
    findings: list[ParityFinding]
    summary: dict
    unsupported: list[str]

    @property
    def status(self) -> str:
        if self.unsupported:
            return "incomplete"
        return "violations" if self.findings else "clean"

    def to_dict(self) -> dict:
        return {
            "schema": SCHEMA,
            "project": self.project,
            "schematic": self.schematic,
            "board": self.board,
            "status": self.status,
            "summary": self.summary,
            "findings": [finding.to_dict() for finding in sorted(self.findings, key=lambda item: (item.rule, item.keys))],
            "unsupported": list(self.unsupported),
        }


def _apply_pin_mapping(groups, by_key, mapping, unsupported):
    if not mapping:
        return groups, by_key
    remapped = {}
    for old_key in by_key:
        ref, pin = old_key
        target = mapping.get(ref, {}).get(str(pin), str(pin)) if isinstance(mapping.get(ref), dict) else str(pin)
        remapped[old_key] = (ref, str(target))
    new_groups = defaultdict(set)
    for group_name, group in groups.items():
        for key in group:
            ref, pin = key
            target = remapped.get(key, key)
            new_groups[group_name].add(target)
    new_by_key = defaultdict(list)
    for key, values in by_key.items():
        new_by_key[remapped.get(key, key)].extend(values)
    return dict(new_groups), dict(new_by_key)


def _normalize_footprint(value: str) -> str:
    value = value.strip()
    return value.split(":", 1)[1] if ":" in value else value


def _part_refs(board: pcb_model.Board):
    refs = defaultdict(list)
    for part in board.parts:
        refs[str(part.get("reference", ""))].append(part)
    return refs


def _board_pin_groups(board: pcb_model.Board):
    pads = [
        pad for pad in board.pads
        if pad.number and pad.pad_type != "np_thru_hole"
    ]
    groups = defaultdict(set)
    by_key = defaultdict(list)
    for pad in pads:
        key = (pad.part, pad.number)
        by_key[key].append(pad)
        if pad.net:
            groups[("net", pad.net)].add(key)
        else:
            groups[("nc", pad.part, pad.number)].add(key)
    # A net tie footprint is an explicit board-level electrical bridge.
    allowed_pairs = set()
    for tie in board.net_ties:
        for group in tie.groups:
            members = [pad for pad in pads if pad.part == tie.part and pad.number in group]
            nets = {pad.net for pad in members if pad.net}
            for first in nets:
                for second in nets:
                    if first != second:
                        allowed_pairs.add(tuple(sorted((first, second))))
    return pads, by_key, groups, allowed_pairs


def _schematic_groups(netlist_data: dict, unsupported: list[str]):
    groups = defaultdict(set)
    by_key = defaultdict(list)
    for component in netlist_data.get("components", []):
        if component.get("virtual") or not component.get("on_board", True):
            continue
        ref = component.get("reference", "")
        for pin in component.get("pins", []):
            key = (ref, str(pin.get("number", "")))
            by_key[key].append(pin)
    net_for_key = {}
    for net in netlist_data.get("nets", []):
        for pin in net.get("pins", []):
            if pin.get("virtual") or not pin.get("on_board", True):
                continue
            key = (pin.get("reference", ""), str(pin.get("pin", "")))
            if key in net_for_key:
                unsupported.append(f"physical pin {key[0]}.{key[1]} occurs in more than one schematic net")
            net_for_key[key] = net
            groups[("net", net.get("id", ""))].add(key)
    for key, pins in by_key.items():
        if key not in net_for_key:
            groups[("nc", key[0], key[1])].add(key)
    return by_key, groups


def _partition_report(expected: set[frozenset], actual: set[frozenset]):
    expected = {group for group in expected if group}
    actual = {group for group in actual if group}
    missing_connections = []
    merged = []
    for group in sorted(expected, key=lambda item: sorted(item)):
        overlaps = [group & observed for observed in actual if group & observed]
        if not overlaps or len(overlaps) != 1 or overlaps[0] != group:
            missing_connections.append(sorted(group))
    for group in sorted(actual, key=lambda item: sorted(item)):
        parents = set()
        for parent in expected:
            if group & parent:
                parents.add(frozenset(parent))
        if len(parents) > 1:
            merged.append(sorted(group))
    return missing_connections, merged


def check(path, board_path=None) -> dict:
    path = Path(path)
    project_path = None
    if path.suffix.lower() == ".kicad_sch":
        candidate = path.with_suffix(".kicad_pro")
        if candidate.is_file():
            project_path = candidate
    else:
        project_path = path
    resolution = project.resolve(project_path) if project_path is not None and project_path.suffix.lower() == ".kicad_pro" else None
    if resolution is not None:
        if resolution.schematic is None:
            raise ValueError("project has no schematic")
        if resolution.board is None and board_path is None:
            raise ValueError("project has no board")
        schematic_path = resolution.schematic
        board_path = Path(board_path) if board_path is not None else resolution.board
        name = project_path.stem
    else:
        schematic_path = path
        board_path = Path(board_path) if board_path is not None else path.with_suffix(".kicad_pcb")
        if not board_path.is_file():
            raise ValueError("no PCB beside schematic; pass --board")
        name = path.stem
    netlist_data = netlist.build(schematic_path)
    board = pcb_model.load(board_path)
    unsupported: list[str] = []
    unsupported.extend(netlist_data.get("unsupported", []))
    unsupported.extend(board.unsupported)
    findings: list[ParityFinding] = []
    schematic_by_key, schematic_groups = _schematic_groups(netlist_data, unsupported)
    config = project_config.load(project_path or path)
    mapping = config.get("pin_mapping", {}) if isinstance(config, dict) else {}
    if isinstance(mapping, dict):
        schematic_groups, schematic_by_key = _apply_pin_mapping(
            schematic_groups, schematic_by_key, mapping, unsupported
        )
    pads, board_by_key, board_groups, allowed_pairs = _board_pin_groups(board)
    part_refs = _part_refs(board)
    schematic_refs = {
        component["reference"] for component in netlist_data.get("components", [])
        if not component.get("virtual") and component.get("on_board", True)
    }
    board_refs = set(part_refs)
    for ref in sorted(schematic_refs - board_refs):
        findings.append(ParityFinding(
            "PARITY-MISSING-FOOTPRINT", "error",
            f"schematic component {ref} has no PCB footprint",
            [f"{ref}*"],
        ))
    for ref in sorted(board_refs - schematic_refs):
        parts = part_refs[ref]
        electrical = [pad for pad in pads if pad.part == ref]
        if electrical:
            findings.append(ParityFinding(
                "PARITY-UNEXPECTED-FOOTPRINT", "error",
                f"PCB footprint {ref} has no corresponding schematic component",
                [f"{ref}:{pad.number}" for pad in electrical],
            ))
        else:
            findings.append(ParityFinding(
                "PARITY-BOARD-ONLY", "info",
                f"PCB footprint {ref} is board-only or mechanical",
                [ref],
            ))
    # Duplicate references are a parity error even when pads happen to match.
    for ref, parts in sorted(part_refs.items()):
        if len(parts) > 1:
            findings.append(ParityFinding(
                "PARITY-DUPLICATE-REF", "error",
                f"PCB contains {len(parts)} footprints with reference {ref}",
                [ref],
            ))
    # Footprint assignment where both sides provide a value.
    components = {
        component["reference"]: component
        for component in netlist_data.get("components", [])
        if not component.get("virtual") and component.get("on_board", True)
    }
    for ref in sorted(schematic_refs & board_refs):
        expected = components[ref].get("footprint", "")
        actual = str(part_refs[ref][0].get("library", ""))
        if expected and actual and _normalize_footprint(expected).casefold() != _normalize_footprint(actual).casefold():
            findings.append(ParityFinding(
                "PARITY-FOOTPRINT", "warning",
                f"footprint assignment differs for {ref}",
                [ref],
                {"schematic": expected, "board": actual},
            ))
    for key in sorted(set(schematic_by_key) - set(board_by_key)):
        findings.append(ParityFinding(
            "PARITY-MISSING-PAD", "error",
            f"PCB has no pad for {key[0]}.{key[1]}",
            [f"{key[0]}.{key[1]}"],
        ))
    for key in sorted(set(board_by_key) - set(schematic_by_key)):
        findings.append(ParityFinding(
            "PARITY-UNEXPECTED-PAD", "warning",
            f"PCB pad {key[0]}.{key[1]} has no schematic pin",
            [f"{key[0]}.{key[1]}"],
        ))
    expected_partition = {frozenset(group) for group in schematic_groups.values() if group}
    actual_partition = {frozenset(group) for group in board_groups.values() if group}
    missing, merged = _partition_report(expected_partition, actual_partition)
    for group in missing:
        findings.append(ParityFinding(
            "PARITY-MISSING-CONNECTION", "error",
            "schematic connectivity is missing on the PCB",
            [f"{ref}.{pin}" for ref, pin in group],
            {"pins": group},
        ))
    for group in merged:
        findings.append(ParityFinding(
            "PARITY-MERGED-CONNECTION", "error",
            "PCB merges terminals that are separate in the schematic",
            [f"{ref}.{pin}" for ref, pin in group],
            {"pins": group},
        ))
    # Pads with different net names but identical partitions are electrically
    # equivalent for this check; net names are not used as identity.
    summary = {
        "schematic_components": len(schematic_refs),
        "board_footprints": len(board_refs),
        "schematic_nets": len(schematic_groups),
        "board_nets": len(board_groups),
        "schematic_pins": len(schematic_by_key),
        "board_pins": len(board_by_key),
        "partition_expected": len(expected_partition),
        "partition_actual": len(actual_partition),
    }
    report = ParityReport(name, str(schematic_path), str(board_path), findings, summary,
                          sorted(dict.fromkeys(unsupported)))
    return report.to_dict()


def exit_code(report, strict=False) -> int:
    if strict and report.get("status") == "incomplete":
        return 3
    if any(finding["severity"] in ("error", "warning") for finding in report.get("findings", [])):
        return 1
    return 0


def report_text(report) -> str:
    summary = report.get("summary", {})
    lines = [
        f"parity {report.get('status')}: {summary.get('schematic_components', 0)} components, "
        f"{summary.get('schematic_pins', 0)} schematic pins, "
        f"{summary.get('board_pins', 0)} board pins, "
        f"{len(report.get('findings', []))} findings"
    ]
    lines.extend(
        f"{finding['severity']} {finding['rule']} {finding['id']}: {finding['message']}"
        for finding in report.get("findings", [])
    )
    lines.extend(f"unsupported: {item}" for item in report.get("unsupported", []))
    return "\n".join(lines)
