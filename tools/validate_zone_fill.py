"""Compare generated zone fills with the stored native fills.

The stored fill is the oracle. The tool never writes a native board; it fills
copies in memory and reports area, island count and intersection-over-union for
each zone and layer.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from kicad_scene import constraints, pcb_model, project, zone_fill


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help=".kicad_pcb or .kicad_pro")
    parser.add_argument("--threshold", type=float, default=0.95)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    path = args.input
    if path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(path)
        if resolution.board is None:
            parser.error("project has no board")
        board_path = resolution.board
        project_path = resolution.project
    else:
        board_path = path
        candidate = path.with_suffix(".kicad_pro")
        project_path = candidate if candidate.is_file() else None
    board = pcb_model.load(board_path)
    resolver = constraints.ConstraintResolver(
        project_path or board_path, board_rules=board.rules
    )
    report = zone_fill.fill(board, resolver)
    rows = zone_fill.compare(board, report)
    failed = report.status != "complete" or any(
        row.get("iou") is not None and row["iou"] < args.threshold for row in rows
    )
    payload = {
        "schema": "kicad-scene-zone-fill-validation/1",
        "board": str(board_path),
        "threshold": args.threshold,
        "status": "pass" if not failed else "fail",
        "fill": report.to_dict(),
        "zones": rows,
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
