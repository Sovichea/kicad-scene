"""Differential validation against KiCad's native PCB DRC.

The standalone engine is always the primary result.  Native KiCad is optional
and used only as an oracle.  Numeric defects are injected into temporary copies
so checked-in boards and projects are never modified.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from kicad_scene import drc, native, project

NATIVE_KEY = {
    "DRC-TRACK-WIDTH": "track_width",
    "DRC-VIA-DIAMETER": "via_diameter",
    "DRC-VIA-DRILL": "drill_out_of_range",
    "DRC-VIA-ANNULAR": "annular_width",
    "DRC-HOLE-SIZE": "drill_out_of_range",
    "DRC-PTH-ANNULAR": "annular_width",
    "DRC-HOLE-HOLE": "hole_to_hole",
    "DRC-HOLE-COPPER": "hole_clearance",
    "DRC-CLEARANCE": "clearance",
    "DRC-COPPER-EDGE": "copper_edge_clearance",
    "DRC-SHORT": "shorting_items",
    "DRC-OPEN": "unconnected_items",
}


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


def replace_first(text, tag, pattern, replacement):
    for start, end, node in iter_nodes(text, tag):
        changed, count = re.subn(pattern, replacement, node, count=1)
        if count:
            return text[:start] + changed + text[end:]
    return text


def narrow_track(text):
    return replace_first(text, "segment", r"\(width [\d.]+\)", "(width 0.05)")


def via_drill(text):
    return replace_first(text, "via", r"\(drill [\d.]+\)", "(drill 0.10)")


def via_ring(text):
    text = replace_first(text, "via", r"\(size [\d.]+\)", "(size 0.40)")
    return replace_first(text, "via", r"\(drill [\d.]+\)", "(drill 0.30)")


def native_drc(cli, board, output):
    run = subprocess.run(
        [cli, "pcb", "drc", "--format", "json", "--severity-all",
         "--all-track-errors", "-o", output, board],
        capture_output=True, text=True, timeout=600,
    )
    if not output.is_file():
        return {"error": (run.stderr or run.stdout).strip()[:2000], "counts": {}}
    payload = json.loads(output.read_text(encoding="utf-8"))
    counts = Counter(item.get("type", "") for item in payload.get("violations", []))
    counts["unconnected"] += len(payload.get("unconnected_items", []))
    return {"counts": {key: value for key, value in sorted(counts.items()) if value}}


def stand_counts(report):
    counts = Counter()
    for finding in report.get("findings", []):
        counts[NATIVE_KEY.get(finding["rule"], finding["rule"])] += 1
    counts["unconnected"] += report.get("summary", {}).get("open_nets", 0)
    return {key: value for key, value in sorted(counts.items()) if value}


def run_case(board, project_path, cli, directory, name, mutate=None):
    case = directory / name
    case.mkdir()
    text = board.read_text(encoding="utf-8")
    if mutate is not None:
        text = mutate(text)
    target = case / board.name
    target.write_text(text, encoding="utf-8")
    if project_path is not None:
        shutil.copyfile(project_path, case / project_path.name)
    report = drc.check(target)
    native_result = native_drc(cli, target, case / "native.json")
    return {
        "case": name,
        "standalone_status": report["status"],
        "standalone_counts": stand_counts(report),
        "native_counts": native_result.get("counts", {}),
        "native_error": native_result.get("error"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help=".kicad_pcb or .kicad_pro")
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    input_path = args.input
    if input_path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(input_path)
        if resolution.board is None:
            parser.error("project has no board")
        board = resolution.board
        project_path = resolution.project
    else:
        board = input_path
        candidate = board.with_suffix(".kicad_pro")
        project_path = candidate if candidate.is_file() else None
    cli = native.discover(args.native)
    if cli is None:
        parser.error("kicad-cli was not found; pass --native")
    cases = []
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        cases.append(run_case(board, project_path, cli, directory, "baseline"))
        for name, mutate, expected in (
            ("narrow_track", narrow_track, "track_width"),
            ("via_drill", via_drill, "drill_out_of_range"),
            ("via_ring", via_ring, "annular_width"),
        ):
            case = run_case(board, project_path, cli, directory, name, mutate)
            case["expected"] = expected
            case["standalone_detected"] = case["standalone_counts"].get(expected, 0) > 0
            case["native_detected"] = case["native_counts"].get(expected, 0) > 0
            case["passed"] = case["standalone_detected"] and case["native_detected"]
            cases.append(case)
    baseline = cases[0]
    baseline_ok = not baseline["standalone_counts"] and not baseline["native_counts"]
    failed = not baseline_ok or not all(case.get("passed", True) for case in cases)
    payload = {
        "schema": "kicad-scene-drc-native-validation/1",
        "board": str(board),
        "project": str(project_path) if project_path is not None else None,
        "native": str(cli),
        "baseline_ok": baseline_ok,
        "cases": cases,
        "status": "pass" if not failed else "fail",
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
