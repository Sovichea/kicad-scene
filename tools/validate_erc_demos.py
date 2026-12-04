"""Independent demo acceptance and native differential comparison.

The primary check is the normalized partition of physical pin identities
(reference plus pin number).  Net names are intentionally not used to identify
topology because KiCad and the standalone resolver may choose different names
for the same electrical network.

``--native`` additionally exports a KiCad netlist and runs KiCad ERC, comparing
connected partitions, singleton pin coverage, supported ERC rule categories and
severity.  Native library, footprint, simulation and geometry checks are kept
in the report but excluded from the electrical comparison.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from kicad_scene import erc, sexpr

ROOT = Path(__file__).resolve().parents[1]
# Native checks that are outside the documented standalone scope.
OUT_OF_SCOPE = {
    "endpoint_off_grid", "four_way_junction", "footprint_filter",
    "footprint_link_issues", "lib_symbol_issues", "lib_symbol_mismatch",
    "label_multiple_wires", "missing_bidi_pin", "missing_input_pin",
    "missing_power_pin", "missing_unit", "simulation_model_issue",
    "stacked_pin_name", "unit_value_mismatch", "extra_units",
    "same_local_global_label", "same_local_global_power", "similar_labels",
    "similar_power", "similar_label_and_power", "single_global_label",
    "ground_pin_not_ground", "duplicate_sheet_names", "undefined_netclass",
    "bus_entry_needed", "multiple_net_names", "isolated_pin_label",
}
# Native names that map to one standalone category.
NORMALIZED = {
    "pin_not_connected": "pin_not_connected",
    "pin_not_driven": "pin_not_driven",
    "power_pin_not_driven": "power_pin_not_driven",
    "pin_to_pin": "pin_to_pin",
    "no_connect_connected": "no_connect_connected",
    "no_connect_dangling": "no_connect_dangling",
    "label_dangling": "label_dangling",
    "wire_dangling": "wire_dangling",
    "unconnected_wire_endpoint": "unconnected_wire_endpoint",
    "unresolved_variable": "unresolved_variable",
    "duplicate_pins": "duplicate_pins",
    "different_unit_net": "different_unit_net",
    "duplicate_reference": "duplicate_reference",
    "unannotated": "unannotated",
    "hier_label_mismatch": "hier_label_mismatch",
    "bus_definition_conflict": "bus_definition_conflict",
    "net_not_bus_member": "net_not_bus_member",
    "bus_to_bus_conflict": "bus_to_bus_conflict",
    "bus_to_net_conflict": "bus_to_net_conflict",
}


def original_intent():
    path = ROOT / "demo" / "brd4270b" / "parts.py"
    spec = importlib.util.spec_from_file_location("brd4270b_parts", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return [{"ref": part.ref, "pins": part.nets} for part in module.PARTS]


def physical(ref):
    return bool(ref) and not ref.startswith("#")


def expected_partition(parts):
    groups = defaultdict(set)
    for part in parts:
        for pin, name in part["pins"].items():
            key = (part["ref"], str(pin))
            groups[("net", name) if name is not None else ("nc", key)].add(key)
    return {frozenset(pins) for pins in groups.values()}


def actual_partition(report):
    groups = []
    seen = set()
    for net in report["nets"]:
        pins = frozenset((p["reference"], p["number"]) for p in net["pins"]
                         if physical(p["reference"]) and p.get("on_board", True))
        if pins:
            if pins & seen:
                raise ValueError("physical pin occurs in multiple nets")
            seen.update(pins)
            groups.append(pins)
    return set(groups)


def describe(groups):
    return sorted(sorted(group) for group in groups)


def validate(path, parts):
    report = erc.check(path)
    expected = expected_partition(parts)
    actual = actual_partition(report)
    result = {
        "file": str(path),
        "profile": report["profile"],
        "status": report["status"],
        "physical_pins": sum(map(len, actual)),
        "physical_nets": len(actual),
        "missing_partitions": describe(expected - actual),
        "unexpected_partitions": describe(actual - expected),
        "findings": report["findings"],
        "unsupported": report["unsupported"],
        "config": report.get("config", {}),
    }
    return result, actual


def normalized_violations(violations):
    categories = Counter()
    details = []
    for violation in violations:
        kind = violation.get("type", "")
        if kind in OUT_OF_SCOPE or kind not in NORMALIZED:
            continue
        categories[(NORMALIZED[kind], violation.get("severity", ""))] += 1
        details.append({
            "type": kind,
            "severity": violation.get("severity", ""),
            "description": violation.get("description", ""),
            "items": violation.get("items", []),
        })
    return categories, details


def standalone_categories(report):
    categories = Counter()
    for finding in report["findings"]:
        kind = finding.get("native_type", "")
        if kind in NORMALIZED:
            categories[(NORMALIZED[kind], finding.get("severity", ""))] += 1
    return categories


def native_reference(path, cli, actual, report):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "native.net"
        net_run = subprocess.run(
            [cli, "sch", "export", "netlist", "-o", str(output), str(path)],
            capture_output=True, text=True, timeout=120,
        )
        if net_run.returncode != 0:
            return {
                "available": False,
                "error": (net_run.stderr or net_run.stdout).strip()[:2000],
            }
        tree = sexpr.parse_file(output)
        native_groups = set()
        native_pins = set()
        native_names = []
        for net in sexpr.child_all(sexpr.child(tree, "nets"), "net"):
            pins = frozenset((sexpr.value(p, "ref"), sexpr.value(p, "pin"))
                             for p in sexpr.child_all(net, "node")
                             if physical(sexpr.value(p, "ref", "")))
            if pins:
                native_groups.add(pins)
                native_pins.update(pins)
                native_names.append({"name": sexpr.value(net, "name"), "pins": sorted(pins)})
        standalone_pins = {(pin["reference"], pin["number"])
                           for net in report["nets"] for pin in net["pins"]
                           if physical(pin["reference"]) and pin.get("on_board", True)}
        erc_report = Path(directory) / "erc.json"
        erc_run = subprocess.run(
            [cli, "sch", "erc", "--format", "json", "--severity-all",
             "-o", str(erc_report), str(path)],
            capture_output=True, text=True, timeout=120,
        )
        violations = []
        erc_error = ""
        if erc_run.returncode == 0 and erc_report.is_file():
            data = json.loads(erc_report.read_text(encoding="utf-8"))
            violations = [v for sheet in data.get("sheets", [])
                          for v in sheet.get("violations", [])]
        else:
            erc_error = (erc_run.stderr or erc_run.stdout).strip()[:2000]
        native_categories, native_details = normalized_violations(violations)
        ours = standalone_categories(report)
        return {
            "available": True,
            "netlist_pins": len(native_pins),
            "standalone_pins": len(standalone_pins),
            "missing_pins": sorted(standalone_pins - native_pins),
            "unexpected_pins": sorted(native_pins - standalone_pins),
            "missing_partitions": describe(native_groups - actual),
            "unexpected_partitions": describe(actual - native_groups),
            "native_nets": sorted(native_names, key=lambda item: (len(item["pins"]), item["pins"])),
            "native_violation_count": len(violations),
            "native_violations": native_details,
            "native_out_of_scope": sorted(kind for kind in
                                          {v.get("type", "") for v in violations}
                                          if kind in OUT_OF_SCOPE),
            "native_categories": {f"{key[0]}:{key[1]}": count
                                  for key, count in sorted(native_categories.items())},
            "standalone_categories": {f"{key[0]}:{key[1]}": count
                                      for key, count in sorted(ours.items())},
            "category_delta": {
                "missing": [f"{key[0]}:{key[1]}" for key in (native_categories - ours)],
                "extra": [f"{key[0]}:{key[1]}" for key in (ours - native_categories)],
            },
            "erc_error": erc_error,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buck", type=Path)
    parser.add_argument("--compact", type=Path)
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--native-required", action="store_true",
                        help="fail when native comparison is unavailable")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = [(ROOT / "demo/brd4270b/brd4270b.kicad_sch", original_intent())]
    for directory, name in ((args.buck, "buck"), (args.compact, "radio")):
        if directory is not None:
            intent = json.loads((directory / "intent.json").read_text(encoding="utf-8"))
            cases.append((directory / f"{name}.kicad_sch",
                          intent["parts"] if isinstance(intent, dict) else intent))
    results = []
    failed = False
    for path, parts in cases:
        result, actual = validate(path, parts)
        if result["status"] != "clean" or result["missing_partitions"] or result["unexpected_partitions"]:
            failed = True
        if args.native:
            native = native_reference(path, args.native, actual, erc.check(path))
            result["native"] = native
            if not native.get("available"):
                failed = failed or args.native_required
            else:
                if (native["missing_pins"] or native["unexpected_pins"]
                        or native["missing_partitions"] or native["unexpected_partitions"]
                        or native["category_delta"]["missing"]
                        or native["category_delta"]["extra"]):
                    failed = True
        results.append(result)
    payload = json.dumps(results, indent=2)
    print(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
