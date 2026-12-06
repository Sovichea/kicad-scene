"""Run the complete standalone design workflow and native acceptance gate.

The computational loop uses only kicad-scene and the JavaScript authoring
packages. Native KiCad is invoked only after the loop as an independent
interoperability check. A native execution failure is a failure, not a pass.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from kicad_scene import (
    constraint_bundle,
    drc,
    erc,
    fill_io,
    native,
    netlist,
    parity,
    pcb_export,
    zone_fill,
)

ADVISORY_NATIVE = {
    "copper_sliver",
    "silk_over_copper",
    "silk_overlap",
    "silk_edge_clearance",
}
ADVISORY_ERC: set[str] = set()


def _require_collection(payload, key):
    if not isinstance(payload, dict):
        raise ValueError("report root is not an object")
    if key not in payload:
        raise ValueError(f"report collection {key!r} is missing")
    value = payload[key]
    if not isinstance(value, list):
        raise ValueError(f"report collection {key!r} is not a list")
    return value


def _report_items(items, label):
    cleaned = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"{label} item {index} is not an object")
        kind = item.get("type")
        severity = item.get("severity")
        if not isinstance(kind, str) or not kind:
            raise ValueError(f"{label} item {index} has no type")
        if severity not in ("error", "warning", "info"):
            raise ValueError(f"{label} item {index} has invalid severity {severity!r}")
        cleaned.append(item)
    return cleaned


def _run(name, function):
    started = time.perf_counter()
    result = function()
    return name, result, round(time.perf_counter() - started, 3)


def _generate(catalog: str, destination: Path) -> dict:
    if destination.exists():
        shutil.rmtree(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    run = subprocess.run(
        ["node", "demo/buck-converter/source/generate-project.mjs", catalog, str(destination)],
        capture_output=True, text=True, timeout=900, check=False,
    )
    if run.returncode != 0:
        raise RuntimeError(
            "buck generator failed: " + (run.stderr or run.stdout).strip()[:4000]
        )
    return {
        "returncode": run.returncode,
        "schematic": str(destination / "buck.kicad_sch"),
        "board": str(destination / "board.json"),
        "stdout": run.stdout[-2000:],
    }


def _native_erc_result(payload: dict, returncode: int = 0) -> dict:
    if returncode != 0:
        return {
            "status": "failed",
            "reason": "native ERC execution returned a nonzero status",
            "returncode": returncode,
        }
    try:
        if not isinstance(payload, dict):
            raise ValueError("report root is not an object")
        sheets = _require_collection(payload, "sheets")
        if not sheets:
            raise ValueError("report has no sheets")
        violations = []
        for sheet in sheets:
            if not isinstance(sheet, dict):
                raise ValueError("sheet entry is not an object")
            violations.extend(_report_items(
                _require_collection(sheet, "violations"), "native ERC violation"
            ))
    except ValueError as error:
        return {
            "status": "failed",
            "reason": f"invalid native ERC report: {error}",
            "returncode": returncode,
        }
    unexpected = [
        item for item in violations if item["type"] not in ADVISORY_ERC
    ]
    return {
        "status": "pass" if not unexpected else "failed",
        "returncode": returncode,
        "violations": len(violations),
        "errors": sum(item["severity"] == "error" for item in unexpected),
        "types": sorted({item["type"] for item in violations}),
        "reason": None if not unexpected else "native ERC violations remain",
    }


def _native_erc(cli, schematic: Path) -> dict:
    with tempfile.TemporaryDirectory() as temporary:
        report_path = Path(temporary) / "erc.json"
        try:
            run = subprocess.run(
                [str(cli), "sch", "erc", "--format", "json",
                 "-o", str(report_path), str(schematic)],
                capture_output=True, text=True, timeout=900, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return {"status": "failed", "reason": f"native ERC failed: {error}"}
        if run.returncode != 0:
            return {
                "status": "failed",
                "reason": "native ERC execution returned a nonzero status",
                "returncode": run.returncode,
                "stderr": (run.stderr or run.stdout).strip()[:2000],
            }
        if not report_path.is_file():
            return {
                "status": "failed",
                "reason": "native ERC report missing",
                "returncode": run.returncode,
            }
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            return {"status": "failed", "reason": f"native ERC report malformed: {error}"}
        return _native_erc_result(payload, run.returncode)


def _native_result(payload: dict, returncode: int = 0) -> dict:
    try:
        violations = _report_items(
            _require_collection(payload, "violations"), "native DRC violation"
        )
        unconnected = _require_collection(payload, "unconnected_items")
        if any(not isinstance(item, dict) for item in unconnected):
            raise ValueError("native unconnected collection contains a non-object")
    except ValueError as error:
        return {
            "status": "failed",
            "reason": f"invalid native DRC report: {error}",
            "returncode": returncode,
        }
    unexpected = [
        item for item in violations
        if item["type"] not in ADVISORY_NATIVE or item["severity"] == "error"
    ]
    records = {
        "returncode": returncode,
        "violations": len(violations),
        "unconnected": len(unconnected),
        "types": sorted({item["type"] for item in violations}),
        "advisory_types": sorted(ADVISORY_NATIVE),
        "unexpected": unexpected,
    }
    if returncode != 0:
        records.update(status="failed", reason="native execution returned a nonzero status")
    elif unconnected:
        records.update(status="failed", reason="native unconnected items remain")
    elif unexpected:
        records.update(status="failed", reason="unexpected native violations")
    else:
        records.update(status="pass")
    return records


def _native_acceptance(cli, board: Path) -> dict:
    with tempfile.TemporaryDirectory() as temporary:
        report_path = Path(temporary) / "native.json"
        try:
            run = subprocess.run(
                [str(cli), "pcb", "drc", "--format", "json", "--severity-all",
                 "--all-track-errors", "-o", str(report_path), str(board)],
                capture_output=True, text=True, timeout=900, check=False,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            return {
                "status": "failed",
                "reason": f"native execution failed: {error}",
            }
        if not report_path.is_file():
            return {
                "status": "failed",
                "reason": "native report missing",
                "returncode": run.returncode,
                "stderr": (run.stderr or run.stdout).strip()[:2000],
            }
        try:
            payload = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            return {
                "status": "failed",
                "reason": f"native report malformed: {error}",
                "returncode": run.returncode,
            }
        records = _native_result(payload, run.returncode)
        if records["status"] != "pass":
            records["stderr"] = (run.stderr or run.stdout).strip()[:2000]
        return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--author", action="store_true",
                        help="run the pinned buck generator before verification")
    parser.add_argument("--catalog", help="catalog URL or local package directory")
    parser.add_argument("--schematic", type=Path)
    parser.add_argument("--board", type=Path)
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

    if args.author:
        if not args.catalog:
            parser.error("--author requires --catalog")
        design = output / "design"
        generated = step("author", lambda: _generate(args.catalog, design))
        if generated is None:
            raise SystemExit(2)
        args.schematic = Path(generated["schematic"])
        args.board = Path(generated["board"])
    if not args.schematic or not args.board:
        parser.error("provide --schematic and --board, or use --author with --catalog")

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
    exported_result = step("export_native", lambda: pcb_export.write_native(
        args.board, export_board, exported,
        schematic=args.schematic, project=output / "workflow.kicad_pro",
        title="kicad-scene independent workflow",
        project_rules=pcb_export.project_rules(export_resolver),
    ))
    if exported_result["missing_footprints"]:
        raise RuntimeError(
            "native export is missing footprint definitions: "
            + ", ".join(exported_result["missing_footprints"])
        )
    filled = output / "workflow-filled.kicad_pcb"
    def compute_fill():
        fill_board, resolver = constraint_bundle.resolver_context(
            exported, manufacturer_name=args.manufacturer, profile_id=args.profile
        )
        report = zone_fill.fill(fill_board, resolver)
        serialization = fill_io.serialize_native(
            exported, fill_board, report, filled, force=True,
        )
        return {"fill": report.to_dict(), "serialization": serialization}
    step("fill", compute_fill)
    project_copy = output / "workflow-filled.kicad_pro"
    shutil.copyfile(output / "workflow.kicad_pro", project_copy)
    step("final_parity", lambda: parity.check(args.schematic, board_path=filled))
    step("final_drc", lambda: drc.check(
        filled, board_path=filled, require_current_zones=True,
        manufacturer_name=args.manufacturer, profile_id=args.profile,
    ))
    cli = native.discover(args.native)
    if args.native and cli is None:
        reports["native_erc"] = {"status": "failed", "reason": "requested native tool unavailable"}
        reports["native_drc"] = {"status": "failed", "reason": "requested native tool unavailable"}
    elif cli is not None:
        native_schematic = output / "workflow.kicad_sch"
        reports["native_erc"] = step(
            "native_erc", lambda: _native_erc(cli, native_schematic)
        )
        reports["native_drc"] = step("native_drc", lambda: _native_acceptance(cli, filled))
    else:
        reports["native_erc"] = {"status": "not_run", "reason": "native tool not requested"}
        reports["native_drc"] = {"status": "not_run", "reason": "native tool not requested"}
    final = reports.get("final_drc", {})
    final_parity = reports.get("final_parity", {})
    erc_report = reports.get("erc", {})
    parity_report = reports.get("parity", {})
    native_erc = reports.get("native_erc", {})
    native_report = reports.get("native_drc", {})
    native_ok = (
        native_erc.get("status") in ("pass", "not_run")
        and native_report.get("status") in (None, "pass", "not_run")
    )
    passed = (
        erc_report.get("status") == "clean"
        and parity_report.get("status") == "clean"
        and final_parity.get("status") == "clean"
        and final.get("status") == "clean"
        and native_ok
    ) and reports.get("fill", {}).get("fill", {}).get("status") in (None, "complete")
    payload = {
        "schema": "kicad-scene-independent-workflow/1",
        "schematic": str(args.schematic),
        "board": str(args.board),
        "output": str(output),
        "status": "pass" if passed else "fail",
        "steps": steps,
        "reports": reports,
        "native_required_during_loop": False,
        "native_advisory_types": sorted(ADVISORY_NATIVE),
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(text + "\n", encoding="utf-8")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
