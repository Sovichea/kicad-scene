"""Validate standalone ERC against a representative KiCad schematic corpus.

The corpus is read from an installed KiCad demo tree or any directory of
projects.  Nothing is copied into the repository.  For each project the tool
records physical pin coverage, normalized connectivity partitions, supported
ERC categories, unsupported constructs and elapsed time.  With ``--native`` it
also compares partitions against a KiCad netlist export.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile
import time

from kicad_scene import erc, project, sexpr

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


def partitions(report):
    groups = set()
    pins = set()
    for net in report["nets"]:
        group = frozenset((pin["reference"], pin["number"]) for pin in net["pins"]
                          if pin["reference"] and not pin["reference"].startswith("#")
                          and pin.get("on_board", True))
        if group:
            groups.add(group)
            pins.update(group)
    return groups, pins


def native_netlist(path, cli):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "native.net"
        run = subprocess.run(
            [cli, "sch", "export", "netlist", "-o", str(output), str(path)],
            capture_output=True, text=True, timeout=180,
        )
        if run.returncode != 0 or not output.is_file():
            return None, (run.stderr or run.stdout).strip()[:1500]
        tree = sexpr.parse_file(output)
        groups = set()
        pins = set()
        for net in sexpr.child_all(sexpr.child(tree, "nets"), "net"):
            group = frozenset((sexpr.value(pin, "ref"), sexpr.value(pin, "pin"))
                              for pin in sexpr.child_all(net, "node")
                              if sexpr.value(pin, "ref", "") and not sexpr.value(pin, "ref", "").startswith("#"))
            if group:
                groups.add(group)
                pins.update(group)
        return (groups, pins), ""


def native_erc(path, cli):
    with tempfile.TemporaryDirectory() as directory:
        output = Path(directory) / "erc.json"
        run = subprocess.run(
            [cli, "sch", "erc", "--format", "json", "--severity-all",
             "-o", str(output), str(path)],
            capture_output=True, text=True, timeout=180,
        )
        if run.returncode != 0 or not output.is_file():
            return None, (run.stderr or run.stdout).strip()[:1500]
        data = json.loads(output.read_text(encoding="utf-8"))
        violations = [violation for sheet in data.get("sheets", [])
                      for violation in sheet.get("violations", [])]
        return violations, ""


def choose_projects(root: Path):
    projects = []
    for path in sorted(root.rglob("*.kicad_pro")):
        try:
            resolution = project.resolve(path)
        except Exception:
            continue
        if resolution.schematic is not None:
            projects.append((path, resolution.schematic))
    return projects


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, help="corpus root or KiCad demo directory")
    parser.add_argument("--project", action="append", default=[], type=Path,
                        help="explicit .kicad_pro file; may be repeated")
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--limit", type=int)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    projects = []
    if args.root:
        projects.extend(choose_projects(args.root))
    for path in args.project:
        resolution = project.resolve(path)
        if resolution.schematic is not None:
            projects.append((path, resolution.schematic))
    if args.limit:
        projects = projects[:args.limit]
    results = []
    for project_path, schematic in projects:
        started = time.perf_counter()
        try:
            report = erc.check(project_path)
        except Exception as exc:  # noqa: BLE001 - corpus diagnostics are the point
            results.append({
                "project": str(project_path),
                "schematic": str(schematic),
                "status": "error",
                "error": f"{type(exc).__name__}: {exc}",
            })
            continue
        elapsed = time.perf_counter() - started
        ours, our_pins = partitions(report)
        record = {
            "project": str(project_path),
            "schematic": str(schematic),
            "status": report["status"],
            "sheets": report["sheets"],
            "physical_pins": len(our_pins),
            "physical_nets": len(ours),
            "findings": Counter(finding["native_type"] for finding in report["findings"]),
            "findings_total": len(report["findings"]),
            "unsupported": report["unsupported"],
            "elapsed_s": round(elapsed, 3),
        }
        record["findings"] = dict(sorted(record["findings"].items()))
        if args.native:
            native, error = native_netlist(schematic, args.native)
            if native is None:
                record["native"] = {"error": error}
            else:
                native_groups, native_pins = native
                record["native"] = {
                    "physical_pins": len(native_pins),
                    "physical_nets": len(native_groups),
                    "missing_pins": sorted(our_pins - native_pins),
                    "unexpected_pins": sorted(native_pins - our_pins),
                    "missing_partitions": sorted(sorted(group) for group in native_groups - ours),
                    "unexpected_partitions": sorted(sorted(group) for group in ours - native_groups),
                }
            violations, error = native_erc(schematic, args.native)
            if violations is None:
                record["native_erc"] = {"error": error}
            else:
                record["native_erc"] = {
                    "violations": len(violations),
                    "types": dict(sorted(Counter(v.get("type", "") for v in violations).items())),
                    "out_of_scope": sorted(
                        kind for kind in {v.get("type", "") for v in violations}
                        if kind in OUT_OF_SCOPE
                    ),
                }
        results.append(record)
    print(json.dumps(results, indent=2))
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    failed = [r for r in results if r["status"] == "error"
              or (r.get("native") and (
                  r["native"].get("missing_pins") or r["native"].get("unexpected_pins")
                  or r["native"].get("missing_partitions") or r["native"].get("unexpected_partitions")))]
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
