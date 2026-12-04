"""Measure standalone DRC phases and zone-fill cost."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile
import time
import tracemalloc

from kicad_scene import drc, fill_io, pcb_connectivity, pcb_model, zone_fill


def timed(function):
    started = time.perf_counter()
    result = function()
    return result, round(time.perf_counter() - started, 4)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--manufacturer")
    parser.add_argument("--profile")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    tracemalloc.start()
    board_path, project_path = drc._resolve(args.input, None)
    board, parse = timed(lambda: pcb_model.load(board_path))
    catalog, profile, stackup, _selection = drc._manufacturer(
        args.input, project_path, args.manufacturer, args.profile, None, None
    )
    resolver, rules = timed(lambda: __import__(
        "kicad_scene.constraints", fromlist=["ConstraintResolver"]
    ).ConstraintResolver(
        project_path or args.input, catalog=catalog, profile=profile, stackup=stackup,
        board_rules=board.rules,
    ))
    constraint_time = rules
    connectivity, connectivity_time = timed(lambda: pcb_connectivity.analyze(board))
    report, drc_time = timed(lambda: drc.check(
        args.input, manufacturer_name=args.manufacturer, profile_id=args.profile
    ))
    fill_report, fill_time = timed(lambda: zone_fill.fill(board, resolver))
    zone_fill.compare(board, fill_report)
    with tempfile.TemporaryDirectory() as temporary:
        output = Path(temporary) / (board_path.stem + "-filled.kicad_pcb")
        serialization, serialize_time = timed(lambda: fill_io.serialize_native(
            board_path, board, fill_report, output, force=True
        ))
    current, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    payload = {
        "schema": "kicad-scene-drc-benchmark/1",
        "input": str(args.input),
        "board": str(board_path),
        "manufacturer": profile.get("id") if profile else None,
        "counts": {
            "pads": len(board.pads),
            "tracks": len(board.tracks),
            "vias": len(board.vias),
            "zones": len([zone for zone in board.zones if not zone.is_keepout]),
            "copper_objects": len(board.copper_objects()),
            "physical_components": len(connectivity.components),
            "findings": report["summary"]["findings"],
        },
        "seconds": {
            "parse_and_model": parse,
            "constraint_resolution": constraint_time,
            "connectivity": connectivity_time,
            "drc_total": drc_time,
            "zone_fill": fill_time,
            "serialization": serialize_time,
        },
        "peak_bytes": peak,
        "current_bytes": current,
        "fill": fill_report.to_dict(),
        "serialization": serialization,
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
