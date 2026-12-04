"""Run standalone DRC over a selected board corpus.

The corpus is a list of projects, boards or pcb-geometry JSON files. KiCad is
optional. Each entry records standalone status, coverage, findings by rule,
native findings where requested, and time.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile
import time

from kicad_scene import drc, native, project


def _board_and_project(path: Path):
    if path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(path)
        return resolution.board, resolution.project
    if path.suffix.lower() == ".kicad_pcb":
        candidate = path.with_suffix(".kicad_pro")
        return path, candidate if candidate.is_file() else None
    return path, None


def _native(cli: str, board: Path, directory: Path) -> dict:
    output = directory / (board.stem + "-native.json")
    run = subprocess.run(
        [cli, "pcb", "drc", "--format", "json", "--severity-all",
         "--all-track-errors", "-o", str(output), str(board)],
        capture_output=True, text=True, timeout=900,
    )
    if not output.is_file():
        return {"available": False, "error": (run.stderr or run.stdout).strip()[:2000]}
    payload = json.loads(output.read_text(encoding="utf-8"))
    counts = Counter(item.get("type", "") for item in payload.get("violations", []))
    return {
        "available": True,
        "violations": len(payload.get("violations", [])),
        "unconnected": len(payload.get("unconnected_items", [])),
        "counts": dict(sorted(counts.items())),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--manufacturer")
    parser.add_argument("--profile")
    parser.add_argument("--stackup")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--refill-zones", action="store_true")
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--no-fail", action="store_true",
                        help="record results without failing on non-clean boards")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    cli = native.discover(args.native) if args.native else None
    rows = []
    failed = False
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        for path in args.inputs:
            board_path, project_path = _board_and_project(path)
            started = time.perf_counter()
            report = drc.check(
                path,
                board_path=board_path,
                manufacturer_name=args.manufacturer,
                profile_id=args.profile,
                stackup_id=args.stackup,
                dataset_path=args.dataset,
                refill_zones=args.refill_zones,
            )
            elapsed = time.perf_counter() - started
            counts = Counter(finding["rule"] for finding in report["findings"])
            row = {
                "input": str(path),
                "board": str(board_path),
                "project": str(project_path) if project_path is not None else None,
                "status": report["status"],
                "findings": report["summary"]["findings"],
                "errors": report["summary"]["errors"],
                "warnings": report["summary"]["warnings"],
                "rules": dict(sorted(counts.items())),
                "pads": report["summary"]["pads"],
                "tracks": report["summary"]["tracks"],
                "vias": report["summary"]["vias"],
                "open_nets": report["summary"]["open_nets"],
                "shorts": report["summary"]["shorts"],
                "zone_freshness": report.get("zone_freshness"),
                "manufacturer_compatibility": report.get("manufacturer_compatibility"),
                "unsupported": report["coverage"]["unsupported"],
                "seconds": round(elapsed, 3),
            }
            if cli is not None and board_path is not None:
                row["native"] = _native(str(cli), Path(board_path), directory)
            if report["status"] != "clean":
                failed = True
            rows.append(row)
    payload = {
        "schema": "kicad-scene-drc-corpus/1",
        "status": "pass" if not failed else "fail",
        "boards": len(rows),
        "findings": sum(row["findings"] for row in rows),
        "native": bool(cli),
        "seconds": round(sum(row["seconds"] for row in rows), 3),
        "results": rows,
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return 0 if args.no_fail else int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
