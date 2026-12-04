"""Run the complete standalone workflow on an authored board.

The computational loop uses only kicad-scene. Native KiCad is invoked after the
loop as an independent interoperability check.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from kicad_scene import (
    constraint_bundle, drc, erc, native, netlist, parity, pcb_export, zone_fill,
)


def _run(name, function):
    started = time.perf_counter()
    result = function()
    return name, result, round(time.perf_counter() - started, 3)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--schematic", type=Path, required=True)
    parser.add_argument("--board", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--profile", default="fr4-4l-o1-i0.5-standard-color-routed")
    parser.add_argument("--manufacturer", default="jlcpcb")
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args()
    output = args.output
    output.mkdir(parents=True, exist_ok=True)
    steps = []
    reports = {}

    def step(name, function):
        label, result, seconds = _run(name, function)
        steps.append({"step": label, "seconds": seconds})
        reports[label] = result
        return result

    step("netlist", lambda: netlist.build(args.schematic))
    step("erc", lambda: erc.check(args.schematic))
    step("parity", lambda: parity.check(args.schematic, board_path=args.board))
    step("constraints", lambda: constraint_bundle.load_context(
        args.board, manufacturer_name=args.manufacturer, profile_id=args.profile
    )[1])
    step("drc", lambda: drc.check(
        args.board, manufacturer_name=args.manufacturer, profile_id=args.profile
    ))
    exported = output / "workflow.kicad_pcb"
    export_board, export_resolver = constraint_bundle.resolver_context(
        args.board, manufacturer_name=args.manufacturer, profile_id=args.profile
    )
    export_rules = {}
    for kind, key in (
        ("clearance", "min_clearance"), ("track_width", "min_track_width"),
        ("via_diameter", "min_via_diameter"), ("via_drill", "min_via_drill"),
        ("via_ring", "min_via_annular_width"),
        ("pth_drill", "min_through_hole_diameter"),
        ("pth_ring", "min_through_hole_annular_width"),
        ("hole_clearance", "min_hole_clearance"),
        ("hole_to_hole", "min_hole_to_hole"),
        ("edge_clearance", "min_copper_edge_clearance"),
    ):
        effective = export_resolver.minimum(kind)
        if effective is not None:
            export_rules[key] = effective.value
    step("export_native", lambda: pcb_export.write_native(
        args.board, export_board, exported,
        schematic=args.schematic, project=output / "workflow.kicad_pro",
        title="kicad-scene independent workflow",
        project_rules=export_rules,
    ))
    filled = output / "workflow-filled.kicad_pcb"
    def compute_fill():
        fill_board, resolver = constraint_bundle.resolver_context(
            exported, manufacturer_name=args.manufacturer, profile_id=args.profile
        )
        return zone_fill.fill(fill_board, resolver).to_dict()
    step("fill", compute_fill)
    # Serialize the fill with the standalone fill command so evidence is written.
    fill_run = subprocess.run(
        ["kicad-scene", "fill", str(exported), "-o", str(filled),
         "--manufacturer", args.manufacturer, "--profile", args.profile,
         "--force", "--format", "json"],
        capture_output=True, text=True, timeout=900,
    )
    steps.append({"step": "serialize_fill", "seconds": None})
    reports["serialize_fill"] = {"returncode": fill_run.returncode,
                                 "stdout": fill_run.stdout[-2000:],
                                 "stderr": fill_run.stderr[-2000:]}
    project_copy = output / "workflow-filled.kicad_pro"
    shutil.copyfile(output / "workflow.kicad_pro", project_copy)
    step("final_drc", lambda: drc.check(
        filled, board_path=filled, require_current_zones=True,
        manufacturer_name=args.manufacturer, profile_id=args.profile,
    ))
    cli = native.discover(args.native)
    if cli is not None:
        with tempfile.TemporaryDirectory() as temporary:
            native_report = Path(temporary) / "native.json"
            native_run = subprocess.run(
                [str(cli), "pcb", "drc", "--format", "json", "--severity-all",
                 "--all-track-errors", "-o", str(native_report), str(filled)],
                capture_output=True, text=True, timeout=900,
            )
            if native_report.is_file():
                payload = json.loads(native_report.read_text(encoding="utf-8"))
                reports["native_drc"] = {
                    "returncode": native_run.returncode,
                    "violations": len(payload.get("violations", [])),
                    "unconnected": len(payload.get("unconnected_items", [])),
                    "types": sorted({item.get("type", "") for item in payload.get("violations", [])}),
                }
            else:
                reports["native_drc"] = {
                    "returncode": native_run.returncode,
                    "error": (native_run.stderr or native_run.stdout).strip()[:2000],
                }
        steps.append({"step": "native_drc", "seconds": None})
    final = reports.get("final_drc", {})
    erc_report = reports.get("erc", {})
    parity_report = reports.get("parity", {})
    native_report = reports.get("native_drc", {})
    passed = (
        erc_report.get("status") == "clean"
        and parity_report.get("status") == "clean"
        and final.get("status") == "clean"
        and (not native_report or native_report.get("unconnected", 0) == 0)
        and fill_run.returncode == 0
    )
    payload = {
        "schema": "kicad-scene-independent-workflow/1",
        "schematic": str(args.schematic),
        "board": str(args.board),
        "output": str(output),
        "status": "pass" if passed else "fail",
        "steps": steps,
        "reports": reports,
        "native_required_during_loop": False,
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
