"""Deterministic ERC defect-injection validation.

Each case builds or mutates a temporary schematic, runs the standalone ERC
(and optionally KiCad ERC/netlist), and records true positives, false
negatives and false positives by supported rule category.

The checked-in demos are never modified.  Demo cases copy a generated demo
into a temporary directory first.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

from kicad_scene import erc, sexpr

ROOT = Path(__file__).resolve().parents[1]
# A mutation can legitimately produce secondary findings (for example,
# merging two named nets also reports multiple net names).  These are recorded
# separately rather than counted as false positives.
SECONDARY_FINDINGS = {
    "ERC-MULTIPLE-NET-NAMES",
    "ERC-UNCONNECTED-WIRE-ENDPOINT",
    "ERC-PIN-UNCONNECTED",
    "ERC-INPUT-UNDRIVEN",
    "ERC-NC-MISPLACED",
    "ERC-OUTPUT-CONFLICT",
}
NATIVE_TYPE = {
    "ERC-PIN-UNCONNECTED": "pin_not_connected",
    "ERC-INPUT-UNDRIVEN": "pin_not_driven",
    "ERC-POWER-UNDRIVEN": "power_pin_not_driven",
    "ERC-OUTPUT-CONFLICT": "pin_to_pin",
    "ERC-PIN-CONFLICT": "pin_to_pin",
    "ERC-NC-CONNECTED": "no_connect_connected",
    "ERC-NC-MISPLACED": "no_connect_dangling",
    "ERC-NC-PIN": "no_connect_connected",
    "ERC-LABEL-DANGLING": "label_dangling",
    "ERC-WIRE-DANGLING": "wire_dangling",
    "ERC-UNCONNECTED-WIRE-ENDPOINT": "unconnected_wire_endpoint",
    "ERC-UNRESOLVED-VARIABLE": "unresolved_variable",
    "ERC-DUPLICATE-REF": "duplicate_reference",
    "ERC-DUPLICATE-PIN": "duplicate_pins",
    "ERC-DIFFERENT-UNIT-NET": "different_unit_net",
    "ERC-SHEET-PORT": "hier_label_mismatch",
    "ERC-BUS-ALIAS-CONFLICT": "bus_definition_conflict",
    "ERC-BUS-TO-NET": "bus_to_net_conflict",
    "ERC-BUS-TO-BUS": "bus_to_bus_conflict",
    "ERC-NET-NOT-BUS-MEMBER": "net_not_bus_member",
    "ERC-BUS-ENTRY-CONFLICT": "net_not_bus_member",
}


@dataclass
class Case:
    name: str
    path: Path
    expected_rules: set[str] = field(default_factory=set)
    expected_native: set[str] = field(default_factory=set)
    expected_net_count: int | None = None
    expected_unsupported: bool = False
    note: str = ""


def pin_text(typ, number, x=0, y=0, name="P", hide=False):
    return (f'(pin {typ} line (at {x} {y} 0) (length 0)'
            + (" (hide yes)" if hide else "")
            + f' (name "{name}") (number "{number}"))')


def lib(name, pins, *, power=None, extra=""):
    return (f'(symbol "{name}"' + (f" ({power})" if power else "")
            + f' (pin_names (offset 0)) (in_bom yes) (on_board yes) {extra}'
            + f' (property "Reference" "U" (at 0 0 0))'
            + f' (property "Value" "{name}" (at 0 0 0))'
            + f' (symbol "{name}_1_1" ' + " ".join(pins) + "))")


def symbol(libid, ref, x=0, y=0, *, unit=1, pins=("1",), value=None, uid=None):
    uid = uid or ref
    pin_nodes = " ".join(f'(pin "{number}" (uuid "{uid}-{number}"))' for number in pins)
    return (f'(symbol (lib_id "{libid}") (at {x} {y} 0) (unit {unit})'
            + f' (in_bom yes) (on_board yes) (dnp no) (uuid "{uid}")'
            + f' (property "Reference" "{ref}" (at {x} {y} 0))'
            + f' (property "Value" "{value or libid}" (at {x} {y} 0))'
            + f' {pin_nodes})')


def wire(x1, y1, x2, y2, uid):
    return f'(wire (pts (xy {x1} {y1}) (xy {x2} {y2})) (uuid "{uid}"))'


def bus(x1, y1, x2, y2, uid):
    return f'(bus (pts (xy {x1} {y1}) (xy {x2} {y2})) (uuid "{uid}"))'


def entry(x, y, dx, dy, uid):
    return f'(bus_entry (at {x} {y}) (size {dx} {dy}) (uuid "{uid}"))'


def label(name, x, y=0, kind="label", uid=None):
    return f'({kind} "{name}" (at {x} {y} 0) (uuid "{uid or name}"))'


def nc(x, y, uid):
    return f'(no_connect (at {x} {y}) (uuid "{uid}"))'


def write_schematic(directory, name, body, libs, extra=""):
    path = directory / f"{name}.kicad_sch"
    path.write_text(
        f'(kicad_sch (version 20260306) (uuid "{name}") (paper "A4")'
        f' (lib_symbols ' + " ".join(libs) + f") {extra} {body})",
        encoding="utf-8",
    )
    return path


def iter_nodes(text, tag):
    pattern = re.compile(r"\(" + re.escape(tag) + r"(?=[\s)])")
    for match in pattern.finditer(text):
        start = match.start()
        depth = 0
        quoted = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
                continue
            if char == '"':
                quoted = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    yield start, index + 1, text[start:index + 1]
                    break


def remove_first(text, tag, predicate=lambda node: True):
    for start, end, node in iter_nodes(text, tag):
        if predicate(node):
            return text[:start] + text[end:], node
    return text, None


def append_nodes(text, *nodes):
    position = text.rfind(")")
    return text[:position] + "\n  " + "\n  ".join(nodes) + "\n" + text[position:]


def partition(report):
    groups = set()
    for net in report["nets"]:
        pins = frozenset((pin["reference"], pin["number"]) for pin in net["pins"]
                         if not pin["reference"].startswith("#")
                         and pin.get("on_board", True))
        if pins:
            groups.add(pins)
    return groups


def physical_pins(report):
    return [(pin["reference"], pin["number"], tuple(pin["at"]), pin["type"])
            for net in report["nets"] for pin in net["pins"]
            if not pin["reference"].startswith("#") and pin.get("on_board", True)]


def rule_set(report):
    return {finding["rule"] for finding in report["findings"]}


def native_result(path, cli):
    with tempfile.TemporaryDirectory() as directory:
        net_path = Path(directory) / "native.net"
        net_run = subprocess.run(
            [cli, "sch", "export", "netlist", "-o", str(net_path), str(path)],
            capture_output=True, text=True, timeout=120,
        )
        groups = set()
        if net_run.returncode == 0 and net_path.is_file():
            tree = sexpr.parse_file(net_path)
            for net in sexpr.child_all(sexpr.child(tree, "nets"), "net"):
                pins = frozenset((sexpr.value(pin, "ref"), sexpr.value(pin, "pin"))
                                 for pin in sexpr.child_all(net, "node")
                                 if not sexpr.value(pin, "ref", "").startswith("#"))
                if pins:
                    groups.add(pins)
        report_path = Path(directory) / "erc.json"
        run = subprocess.run(
            [cli, "sch", "erc", "--format", "json", "--severity-all",
             "-o", str(report_path), str(path)],
            capture_output=True, text=True, timeout=120,
        )
        if run.returncode != 0 or not report_path.is_file():
            return {"error": (run.stderr or run.stdout).strip()[:1500]}
        data = json.loads(report_path.read_text(encoding="utf-8"))
        violations = [violation for sheet in data.get("sheets", [])
                      for violation in sheet.get("violations", [])]
        types = {violation.get("type", "") for violation in violations}
        return {
            "types": sorted(types),
            "net_count": len(groups),
            "violations": [
                {
                    "type": violation.get("type", ""),
                    "severity": violation.get("severity", ""),
                    "description": violation.get("description", ""),
                }
                for violation in violations
            ],
        }


def evaluate(case, native_cli):
    report = erc.check(case.path)
    findings = rule_set(report)
    missing = sorted(case.expected_rules - findings)
    extra = sorted(findings - case.expected_rules)
    net_count = len(partition(report))
    net_ok = case.expected_net_count is None or net_count == case.expected_net_count
    unsupported_ok = (not case.expected_unsupported) or bool(report["unsupported"])
    result = {
        "case": case.name,
        "note": case.note,
        "expected_rules": sorted(case.expected_rules),
        "standalone_rules": sorted(findings),
        "true_positives": sorted(case.expected_rules & findings),
        "false_negatives": missing,
        "additional_findings": extra,
        "false_positives": sorted(set(extra) - SECONDARY_FINDINGS),
        "net_count": net_count,
        "expected_net_count": case.expected_net_count,
        "unsupported": report["unsupported"],
        "detected": not missing and net_ok and unsupported_ok,
        "standalone_clean": report["status"] == "clean",
    }
    if native_cli:
        native = native_result(case.path, native_cli)
        expected_native = case.expected_native or {NATIVE_TYPE[rule] for rule in case.expected_rules
                                                   if rule in NATIVE_TYPE}
        actual = set(native.get("types", []))
        result["native"] = native
        result["native_true_positives"] = sorted(expected_native & actual)
        result["native_false_negatives"] = sorted(expected_native - actual)
        net_count_ok = (case.expected_net_count is None
                        or native.get("net_count") == case.expected_net_count)
        result["native_net_count_ok"] = net_count_ok if case.expected_net_count is not None else None
        if case.expected_net_count is not None and not expected_native:
            result["native_detected"] = net_count_ok
        else:
            result["native_detected"] = bool(expected_native) and not (expected_native - actual) and net_count_ok
    return result


def mutation_case(directory, name, source, mutate, expected, **kwargs):
    target = directory / f"{name}.kicad_sch"
    shutil.copyfile(source, target)
    text = target.read_text(encoding="utf-8")
    text, mutation_note = mutate(text, erc.check(target))
    target.write_text(text, encoding="utf-8")
    requested = kwargs.pop("note", "")
    return Case(name, target, expected,
                note=(requested + ("; " if requested and mutation_note else "") + str(mutation_note)),
                **kwargs)


def demo_cases(directory, source, *, include_power_flag=True):
    # A hierarchical demo keeps child sheets beside its root schematic.
    # Copy the sibling tree before mutating the root so sheet-file lookups
    # resolve inside the temporary case directory.
    for sheet in source.parent.rglob("*.kicad_sch"):
        if sheet == source:
            continue
        target = directory / sheet.relative_to(source.parent)
        if target.exists():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(sheet, target)
    cases = []
    cases.append(mutation_case(
        directory, "demo_removed_wire", source,
        mutate_remove_wire, {"ERC-PIN-UNCONNECTED"},
        expected_native={"pin_not_connected"},
        note="remove a wire endpoint that carried a physical pin",
    ))
    if include_power_flag:
        cases.append(mutation_case(
            directory, "demo_removed_power_flag", source,
            mutate_remove_power_flag, {"ERC-POWER-UNDRIVEN"},
            expected_native={"power_pin_not_driven"},
            note="remove a PWR_FLAG symbol",
        ))
    cases.append(mutation_case(
        directory, "demo_conflicting_outputs", source,
        mutate_conflicting_outputs, {"ERC-OUTPUT-CONFLICT"},
        expected_native={"pin_to_pin"},
        note="wire an output pin to a power output pin",
    ))
    cases.append(mutation_case(
        directory, "demo_nc_on_connected_pin", source,
        mutate_nc_on_connected_pin, {"ERC-NC-CONNECTED"},
        expected_native={"no_connect_connected"},
        note="put a no-connect marker on a connected pin",
    ))
    cases.append(mutation_case(
        directory, "demo_duplicate_reference", source,
        mutate_duplicate_reference, {"ERC-DUPLICATE-REF"},
        expected_native={"duplicate_reference"},
        note="duplicate a component reference",
    ))
    cases.append(mutation_case(
        directory, "demo_missing_embedded_symbol", source,
        mutate_missing_embedded_symbol, set(),
        expected_unsupported=True,
        note="remove an embedded symbol definition",
    ))
    cases.append(mutation_case(
        directory, "demo_accidental_merge", source,
        mutate_accidental_merge, set(),
        expected_net_count=len(partition(erc.check(source))) - 1,
        note="wire two unrelated passive nets together",
    ))
    return cases


def mutate_remove_wire(text, report):
    pins = {(x, y, size) for reference, _number, (x, y), _typ in physical_pins(report)
            for size in [None]}
    net_sizes = {}
    for net in report["nets"]:
        for pin in net["pins"]:
            net_sizes[(pin["reference"], pin["number"])] = len(net["pins"])
    candidates = set()
    for reference, number, (x, y), _typ in physical_pins(report):
        if net_sizes.get((reference, number), 0) > 1:
            candidates.add((x, y))
    for start, end, node in iter_nodes(text, "wire"):
        points = [(round(float(x) * 1_000_000), round(float(y) * 1_000_000))
                  for x, y in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", node)]
        if any(point in candidates for point in points):
            return text[:start] + text[end:], "removed wire " + node.split("(uuid")[0].strip()[:80]
    return text, "no removable wire found"


def mutate_remove_power_flag(text, report):
    return remove_first(text, "symbol", lambda node: 'power:PWR_FLAG' in node)


def mutate_conflicting_outputs(text, report):
    pins = [pin for pin in physical_pins(report) if pin[3] in ("output", "power_out")]
    nets = {}
    for index, net in enumerate(report["nets"]):
        for pin in net["pins"]:
            nets[(pin["reference"], pin["number"])] = index
    for index, first in enumerate(pins):
        for second in pins[index + 1:]:
            if nets.get((first[0], first[1])) == nets.get((second[0], second[1])):
                continue
            if "output" not in (first[3], second[3]) and {first[3], second[3]} != {"power_out"}:
                continue
            new_wire = wire(first[2][0] / 1e6, first[2][1] / 1e6,
                            second[2][0] / 1e6, second[2][1] / 1e6,
                            "defect-output-conflict")
            return append_nodes(text, new_wire), f"wired {first[0]}.{first[1]} to {second[0]}.{second[1]}"
    return text, "no output pair found"


def mutate_nc_on_connected_pin(text, report):
    wire_points = set()
    for _start, _end, node in iter_nodes(text, "wire"):
        for x, y in re.findall(r"\(xy ([-\d.]+) ([-\d.]+)\)", node):
            wire_points.add((round(float(x) * 1_000_000), round(float(y) * 1_000_000)))
    for net in report["nets"]:
        if len(net["pins"]) < 2:
            continue
        for pin in net["pins"]:
            if pin["reference"].startswith("#"):
                continue
            if tuple(pin["at"]) in wire_points:
                x, y = pin["at"]
                return append_nodes(text, nc(x / 1e6, y / 1e6, "defect-nc")), \
                    f"NC on wired pin {pin['reference']}.{pin['number']}"
    return text, "no connected pin found"


def mutate_duplicate_reference(text, report):
    references = [pin[0] for pin in physical_pins(report) if not pin[0].startswith("#")]
    target = next((ref for ref in references if ref.startswith("R")), references[0] if references else None)
    other = next((ref for ref in references if ref != target and ref.startswith("R")),
                 next((ref for ref in references if ref != target), None))
    if not target or not other:
        return text, "no reference pair found"
    return text.replace(f'"{target}"', f'"{other}"'), f"renamed {target} to {other}"


def mutate_missing_embedded_symbol(text, report):
    symbols = [node for _, _, node in iter_nodes(text, "symbol")
               if node.startswith('(symbol "') and ":" in node.split('"')[1]]
    if not symbols:
        return text, "no embedded symbol found"
    target = symbols[0]
    return text.replace(target, "", 1), "removed " + target.split('"')[1]


def mutate_accidental_merge(text, report):
    pins = physical_pins(report)
    nets = {}
    for net in report["nets"]:
        for pin in net["pins"]:
            nets[(pin["reference"], pin["number"])] = net["name"]
    for index, first in enumerate(pins):
        for second in pins[index + 1:]:
            if first[0] == second[0] or first[3] != "passive" or second[3] != "passive":
                continue
            if nets.get((first[0], first[1])) == nets.get((second[0], second[1])):
                continue
            new_wire = wire(first[2][0] / 1e6, first[2][1] / 1e6,
                            second[2][0] / 1e6, second[2][1] / 1e6, "defect-merge")
            return append_nodes(text, new_wire), f"merged {first[0]}.{first[1]} with {second[0]}.{second[1]}"
    return text, "no passive pair found"


def synthetic_cases(directory):
    cases = []

    def case(name, body, libs, expected, native, *, extra="", net_count=None,
             unsupported=False, note=""):
        path = write_schematic(directory, name, body, libs, extra)
        cases.append(Case(name, path, set(expected), set(native),
                          expected_net_count=net_count,
                          expected_unsupported=unsupported, note=note))
        return path

    passive = lib("P", [pin_text("passive", "1")])
    output = lib("O", [pin_text("output", "1")])

    case("synth_output_conflict",
         symbol("O", "U1", 0) + symbol("O", "U2", 10) + wire(0, 0, 10, 0, "w"),
         [output], {"ERC-OUTPUT-CONFLICT"}, {"pin_to_pin"},
         note="two output pins on one net")

    case("synth_power_undriven",
         symbol("PWR", "U1", 0) + symbol("O", "U2", 10) + wire(0, 0, 10, 0, "w"),
         [lib("PWR", [pin_text("power_in", "1")]), output],
         {"ERC-POWER-UNDRIVEN"}, {"power_pin_not_driven"},
         note="power input with an output rather than a power output")

    case("synth_nc_connected",
         symbol("P", "R1", 0) + symbol("P", "R2", 10) + wire(0, 0, 10, 0, "w")
         + nc(0, 0, "n"),
         [passive], {"ERC-NC-CONNECTED"}, {"no_connect_connected"},
         note="no-connect marker on a connected pin")

    case("synth_nc_pin_connected",
         symbol("NC", "U1", 0) + symbol("P", "R1", 10) + wire(0, 0, 10, 0, "w"),
         [lib("NC", [pin_text("no_connect", "1")]), passive],
         {"ERC-NC-PIN"}, {"no_connect_connected"},
         note="unconnected pin type wired to a passive pin")

    case("synth_label_dangling",
         wire(0, 0, 10, 0, "w") + label("A", 0, 0, uid="l"),
         [], {"ERC-LABEL-DANGLING", "ERC-UNCONNECTED-WIRE-ENDPOINT"},
         {"label_dangling", "unconnected_wire_endpoint"},
         note="label and wire with no pins")

    case("synth_wire_dangling",
         wire(0, 0, 10, 0, "w"),
         [], {"ERC-WIRE-DANGLING", "ERC-UNCONNECTED-WIRE-ENDPOINT"},
         {"wire_dangling", "unconnected_wire_endpoint"},
         note="wire with no connection")

    case("synth_unresolved_variable",
         symbol("P", "R1") + label("${MISSING}", 0, 0, uid="l"),
         [passive], {"ERC-UNRESOLVED-VARIABLE"}, {"unresolved_variable"},
         note="unresolved project variable in a label")

    case("synth_duplicate_reference",
         symbol("P", "R1", 0, uid="U1") + symbol("P", "R1", 10, uid="U2"),
         [passive], {"ERC-DUPLICATE-REF", "ERC-PIN-UNCONNECTED"},
         {"duplicate_reference", "pin_not_connected"},
         note="two symbols with the same reference")

    case("synth_bus_not_member",
         bus(0, 0, 0, 10, "b") + label("D[0..3]", 0, 0, uid="bl")
         + entry(0, 4, 2, 2, "e") + wire(2, 6, 10, 6, "w")
         + label("D9", 10, 6, uid="l") + symbol("P", "R1", 10, 6),
         [passive], {"ERC-NET-NOT-BUS-MEMBER"}, {"net_not_bus_member"},
         note="bus entry wire is not a member of the vector")

    case("synth_bus_to_net",
         bus(0, 0, 10, 0, "b") + label("D[0..3]", 0, 0, uid="bl")
         + symbol("P", "R1", 10, 0),
         [passive], {"ERC-BUS-TO-NET"}, {"bus_to_net_conflict"},
         note="pin directly on a bus without an entry")

    case("synth_duplicate_pin",
         symbol("DUP", "U1", 0, pins=("1",))
         + wire(0, 0, -10, 0, "wa") + label("A", -10, 0, uid="la")
         + wire(10, 0, 20, 0, "wb") + label("B", 20, 0, uid="lb"),
         [lib("DUP", [pin_text("passive", "1", x=0), pin_text("passive", "1", x=10)])],
         {"ERC-DUPLICATE-PIN"}, {"duplicate_pins"},
         note="duplicate pin number connected to two nets")

    child = write_schematic(directory, "synth_child", symbol("P", "R1", 0)
                            + label("X", 0, 0, kind="hierarchical_label", uid="h"), [passive])
    root = write_schematic(directory, "synth_hierarchical_mismatch",
                           '(sheet (at 0 0) (size 20 20) (uuid "s1")'
                           ' (property "Sheetname" "S1" (at 0 0 0))'
                           ' (property "Sheetfile" "synth_child.kicad_sch" (at 0 0 0))'
                           ' (pin "Y" input (at 0 0 0) (uuid "s1-Y")))', [])
    cases.append(Case("synth_hierarchical_mismatch", root,
                      {"ERC-SHEET-PORT"}, {"hier_label_mismatch"},
                      note="sheet pin Y does not match child hierarchical label X"))

    # Missing junction: a four-way crossing is one net with a junction and
    # two nets without one.
    crossing = (symbol("P", "R1", 0, 0) + symbol("P", "R2", 10, 0)
                + symbol("P", "R3", 5, -5) + symbol("P", "R4", 5, 5)
                + wire(0, 0, 10, 0, "wh") + wire(5, -5, 5, 5, "wv")
                + '(junction (at 5 0) (uuid "j"))')
    path = write_schematic(directory, "synth_missing_junction", crossing, [passive])
    text = path.read_text(encoding="utf-8")
    text, _ = remove_first(text, "junction")
    path.write_text(text, encoding="utf-8")
    cases.append(Case("synth_missing_junction", path, set(), set(),
                      expected_net_count=2, note="four-way crossing without its junction"))

    # Missing embedded definition.
    path = write_schematic(directory, "synth_missing_symbol", symbol("P", "R1"), [passive])
    text = path.read_text(encoding="utf-8")
    text, _ = remove_first(text, "symbol", lambda node: node.startswith('(symbol "P" '))
    path.write_text(text, encoding="utf-8")
    cases.append(Case("synth_missing_symbol", path, set(), {"pin_not_connected"},
                      expected_unsupported=True,
                      note="embedded symbol definition removed; KiCad sees unconnected pins"))

    return cases


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buck", type=Path, help="generated buck demo directory")
    parser.add_argument("--compact", type=Path, help="generated compact radio directory")
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results = []
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        results.extend((evaluate(case, args.native) for case in synthetic_cases(directory)))
        if args.buck:
            source = args.buck if args.buck.is_file() else args.buck / "buck.kicad_sch"
            case_dir = directory / "demo"
            case_dir.mkdir()
            results.extend(evaluate(case, args.native)
                           for case in demo_cases(case_dir, source))
        if args.compact:
            source = args.compact if args.compact.is_file() else args.compact / "radio.kicad_sch"
            case_dir = directory / "radio"
            case_dir.mkdir()
            results.extend(evaluate(case, args.native)
                           for case in demo_cases(case_dir, source, include_power_flag=False))
    payload = json.dumps(results, indent=2)
    print(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    failed = [result for result in results if not result["detected"]]
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
