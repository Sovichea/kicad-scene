"""Deterministic standalone DRC threshold and defect validation.

Each case builds an internal ``pcb-geometry/1`` board, changes one supported
constraint or injects one defect, and records whether the expected rule fired.
No checked-in fixture is modified.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import tempfile

from kicad_scene import drc

RULES = {
    "clearance_mm": 0.2,
    "track_width_mm": 0.2,
    "hole_clearance_mm": 0.25,
    "edge_clearance_mm": 0.3,
    "min_via_diameter": 0.5,
    "min_via_drill": 0.25,
    "min_via_annular_width": 0.1,
    "min_hole_to_hole": 0.25,
    "min_through_hole_diameter": 0.25,
    "min_through_hole_annular_width": 0.1,
    "net_clearance_mm": {},
}


def base_board():
    return {
        "schema": "pcb-geometry/1",
        "units": "mm",
        "outline": {"kind": "rect", "bounds": [0, 0, 20, 20]},
        "layers": ["F.Cu", "B.Cu"],
        "nets": ["A", "B"],
        "rules": dict(RULES),
        "parts": [
            {"id": "R1", "reference": "R1", "footprint": "Device:R", "origin": [2, 2], "angle": 0,
             "envelope": {"kind": "rect", "bounds": [1, 1, 3, 3]}},
            {"id": "R2", "reference": "R2", "footprint": "Device:R", "origin": [10, 2], "angle": 0,
             "envelope": {"kind": "rect", "bounds": [9, 1, 11, 3]}},
            {"id": "R3", "reference": "R3", "footprint": "Device:R", "origin": [10, 10], "angle": 0,
             "envelope": {"kind": "rect", "bounds": [9, 9, 11, 11]}},
        ],
        "pads": [
            {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [2, 2], "net": "A",
             "shape": {"kind": "rect", "bounds": [1.75, 1.75, 2.25, 2.25]},
             "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
            {"id": "R2:1:0", "part": "R2", "pin": "1", "at": [10, 2], "net": "A",
             "shape": {"kind": "rect", "bounds": [9.75, 1.75, 10.25, 2.25]},
             "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
            {"id": "R3:1:0", "part": "R3", "pin": "1", "at": [10, 10], "net": "B",
             "shape": {"kind": "rect", "bounds": [9.75, 9.75, 10.25, 10.25]},
             "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        ],
        "tracks": [
            {"id": "t1", "net": "A", "layer": "F.Cu", "a": [2, 2], "b": [10, 2], "width_mm": 0.3},
        ],
        "vias": [
            {"id": "v1", "net": "A", "at": [5, 2], "diameter_mm": 0.6, "drill_mm": 0.3,
             "layers": ["F.Cu", "B.Cu"]},
        ],
        "regions": [],
        "keepouts": [],
    }


def track_width(board, width):
    board["tracks"][0]["width_mm"] = width


def clearance(board, gap):
    board["tracks"].append({
        "id": "t2", "net": "A", "layer": "F.Cu", "a": [2, 15], "b": [8, 15],
        "width_mm": 0.3,
    })
    board["tracks"].append({
        "id": "t3", "net": "B", "layer": "F.Cu", "a": [2, 15.3 + gap],
        "b": [8, 15.3 + gap], "width_mm": 0.3,
    })


def via_diameter(board, diameter):
    board["vias"][0]["diameter_mm"] = diameter
    board["vias"][0]["drill_mm"] = 0.26


def via_drill(board, drill):
    board["vias"][0]["drill_mm"] = drill


def via_ring(board, ring):
    board["vias"][0]["drill_mm"] = 0.6 - 2 * ring


def hole_size(board, drill):
    board["pads"].append({
        "id": "P1:1:0", "part": "P1", "pin": "1", "at": [15, 10], "net": "B",
        "shape": {"kind": "circle", "at": [15, 10], "diameter": 0.8},
        "drill_mm": drill, "plated": True, "layers": ["F.Cu", "B.Cu"],
    })


def hole_spacing(board, gap):
    board["vias"].append({
        "id": "v2", "net": "A", "at": [5 + 0.3 + gap, 2], "diameter_mm": 0.6,
        "drill_mm": 0.3, "layers": ["F.Cu", "B.Cu"],
    })


def edge_clearance(board, gap):
    board["tracks"].append({
        "id": "t2", "net": "B", "layer": "F.Cu",
        "a": [gap + 0.15, 15], "b": [10, 15], "width_mm": 0.3,
    })


def keepout(board, intersects):
    board["tracks"].append({
        "id": "t2", "net": "B", "layer": "F.Cu", "a": [2, 15], "b": [10, 15],
        "width_mm": 0.3,
    })
    bounds = [5, 14, 7, 16] if intersects else [5, 17, 7, 19]
    board["keepouts"] = [{"id": "ko", "layers": ["F.Cu"],
                          "shape": {"kind": "rect", "bounds": bounds}}]


def open_net(board):
    board["tracks"] = []


def short_net(board):
    board["tracks"][0]["net"] = "B"


def cases():
    result = []
    for value, expected in ((0.19, True), (0.20, False), (0.21, False)):
        result.append((f"track_width_{value}", track_width, value, "DRC-TRACK-WIDTH", expected))
    for value, expected in ((0.15, True), (0.20, False), (0.25, False)):
        result.append((f"clearance_{value}", clearance, value, "DRC-CLEARANCE", expected))
    for value, expected in ((0.49, True), (0.50, False), (0.51, False)):
        result.append((f"via_diameter_{value}", via_diameter, value, "DRC-VIA-DIAMETER", expected))
    for value, expected in ((0.24, True), (0.25, False), (0.26, False)):
        result.append((f"via_drill_{value}", via_drill, value, "DRC-VIA-DRILL", expected))
    for value, expected in ((0.09, True), (0.10, False), (0.11, False)):
        result.append((f"via_ring_{value}", via_ring, value, "DRC-VIA-ANNULAR", expected))
    for value, expected in ((0.24, True), (0.25, False), (0.26, False)):
        result.append((f"hole_size_{value}", hole_size, value, "DRC-HOLE-SIZE", expected))
    for value, expected in ((0.24, True), (0.25, False), (0.26, False)):
        result.append((f"hole_spacing_{value}", hole_spacing, value, "DRC-HOLE-HOLE", expected))
    for value, expected in ((0.29, True), (0.30, False), (0.31, False)):
        result.append((f"edge_clearance_{value}", edge_clearance, value, "DRC-COPPER-EDGE", expected))
    result.append(("keepout_intersects", keepout, True, "DRC-KEEPOUT", True))
    result.append(("keepout_clear", keepout, False, "DRC-KEEPOUT", False))
    result.append(("open_net", open_net, None, "DRC-OPEN", True))
    result.append(("short_net", short_net, None, "DRC-SHORT", True))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    results = []
    failed = False
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        for name, mutate, value, rule, expected in cases():
            board = base_board()
            if value is None:
                mutate(board)
            else:
                mutate(board, value)
            path = directory / f"{name}.json"
            path.write_text(json.dumps(board), encoding="utf-8")
            report = drc.check(path, overrides={"clearance": 0.2})
            found = {finding["rule"] for finding in report["findings"]}
            detected = rule in found
            results.append({
                "case": name,
                "rule": rule,
                "expected": expected,
                "detected": detected,
                "passed": detected == expected,
                "status": report["status"],
                "findings": sorted(found),
                "unsupported": report["coverage"]["unsupported"],
            })
            failed = failed or detected != expected
    payload = json.dumps(results, indent=2)
    print(payload)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(payload + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
