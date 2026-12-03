"""Compare resolved schematic connectivity with independent design intent.

The original radio fixture uses its checked-in Python part definitions.
The newer demos provide their explicit pin maps in generated intent.json.
Net names are deliberately not used to identify topology: compare the
complete pin partitions, including singleton explicit no-connects.
Optionally compare connected physical pin partitions and ERC with KiCad CLI.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from kicad_scene import erc, sexpr

ROOT = Path(__file__).resolve().parents[1]


def original_intent():
    path = ROOT / "demo" / "brd4270b" / "parts.py"
    spec = importlib.util.spec_from_file_location("brd4270b_parts", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return [{"ref": part.ref, "pins": part.nets} for part in module.PARTS]


def physical(ref):
    return not ref.startswith("#")


def expected_partition(parts):
    groups = defaultdict(set)
    for part in parts:
        for pin, name in part["pins"].items():
            key = (part["ref"], str(pin))
            # Each no-connect is its own physical group, not a shared net.
            groups[("net", name) if name is not None else ("nc", key)].add(key)
    return {frozenset(pins) for pins in groups.values()}


def actual_partition(report):
    groups = []
    seen = set()
    for net in report["nets"]:
        pins = frozenset((p["reference"], p["number"]) for p in net["pins"]
                         if physical(p["reference"]))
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
        "file": str(path), "status": report["status"],
        "physical_pins": sum(map(len, actual)), "physical_nets": len(actual),
        "missing_partitions": describe(expected - actual),
        "unexpected_partitions": describe(actual - expected),
        "findings": report["findings"], "unsupported": report["unsupported"],
    }
    return result, actual


def native_reference(path, cli, actual):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "native.net"
        subprocess.run([cli, "sch", "export", "netlist", "-o", str(output),
                        str(path)], check=True, timeout=120)
        tree = sexpr.parse_file(output)
        native_groups = set()
        for net in sexpr.child_all(sexpr.child(tree, "nets"), "net"):
            pins = frozenset((sexpr.value(p, "ref"), sexpr.value(p, "pin"))
                             for p in sexpr.child_all(net, "node")
                             if physical(sexpr.value(p, "ref", "")))
            # Native exports may omit NC singleton nets.
            if len(pins) > 1:
                native_groups.add(pins)
        connected = {group for group in actual if len(group) > 1}
        report = Path(directory) / "erc.json"
        subprocess.run([cli, "sch", "erc", "--format", "json", "-o", str(report),
                        str(path)], check=True, timeout=120)
        data = json.loads(report.read_text(encoding="utf-8"))
        violations = [v for sheet in data.get("sheets", [])
                      for v in sheet.get("violations", [])]
        return {"missing_partitions": describe(native_groups - connected),
                "unexpected_partitions": describe(connected - native_groups),
                "violations": violations}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--buck", type=Path)
    parser.add_argument("--compact", type=Path)
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cases = [(ROOT / "demo/brd4270b/brd4270b.kicad_sch", original_intent())]
    for directory, name in ((args.buck, "buck"), (args.compact, "radio")):
        if directory is not None:
            intent = json.loads((directory / "intent.json").read_text())
            cases.append((directory / f"{name}.kicad_sch",
                          intent["parts"] if isinstance(intent, dict) else intent))
    results = []
    for path, parts in cases:
        result, actual = validate(path, parts)
        if args.native:
            result["native"] = native_reference(path, args.native, actual)
        results.append(result)
    print(json.dumps(results, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2) + "\n")
    return int(any(r["status"] != "clean" or r["missing_partitions"]
                   or r["unexpected_partitions"]
                   or (r.get("native") and (r["native"]["missing_partitions"]
                       or r["native"]["unexpected_partitions"]
                       or r["native"]["violations"])) for r in results))


if __name__ == "__main__":
    raise SystemExit(main())
