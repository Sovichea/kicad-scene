"""Standalone parity and physical copper connectivity regressions."""
import json
from pathlib import Path

from kicad_scene import parity, pcb_connectivity, pcb_model
from test_erc_connectivity import lib, label, make, symbol


def board_model(tmp_path, *, tracks=(), pads=None, nets=("A", "B")):
    pads = pads or [
        {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [0, 0], "net": "A",
         "shape": {"kind": "rect", "bounds": [-0.5, -0.5, 0.5, 0.5]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R2:1:0", "part": "R2", "pin": "1", "at": [5, 0], "net": "A",
         "shape": {"kind": "rect", "bounds": [4.5, -0.5, 5.5, 0.5]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
    ]
    data = {
        "schema": "pcb-geometry/1",
        "units": "mm",
        "outline": {"kind": "rect", "bounds": [-5, -5, 10, 5]},
        "layers": ["F.Cu", "B.Cu"],
        "nets": list(nets),
        "rules": {},
        "parts": [
            {"id": "R1", "reference": "R1", "footprint": "Device:R", "origin": [0, 0], "angle": 0, "envelope": {"kind": "rect", "bounds": [-1, -1, 1, 1]}},
            {"id": "R2", "reference": "R2", "footprint": "Device:R", "origin": [5, 0], "angle": 0, "envelope": {"kind": "rect", "bounds": [4, -1, 6, 1]}},
        ],
        "pads": pads,
        "tracks": list(tracks),
        "vias": [],
        "regions": [],
        "keepouts": [],
    }
    path = tmp_path / "board.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_physical_connectivity_open_and_short(tmp_path):
    connected = board_model(tmp_path, tracks=[
        {"id": "t1", "net": "A", "layer": "F.Cu", "a": [0, 0], "b": [5, 0], "width_mm": 0.2}
    ])
    report = pcb_connectivity.analyze(pcb_model.load(connected)).to_dict()
    assert report["summary"]["open_nets"] == 0
    assert report["summary"]["shorts"] == 0
    open_board = board_model(tmp_path)
    report = pcb_connectivity.analyze(pcb_model.load(open_board)).to_dict()
    assert report["summary"]["open_nets"] == 1
    short_board = board_model(tmp_path, tracks=[
        {"id": "t1", "net": "B", "layer": "F.Cu", "a": [0, 0], "b": [5, 0], "width_mm": 0.2}
    ])
    report = pcb_connectivity.analyze(pcb_model.load(short_board)).to_dict()
    assert report["summary"]["shorts"] == 1


def test_parity_clean_and_mutations(tmp_path):
    libs = [lib("P", ['(pin passive line (at 0 0 0) (length 0) (name "P") (number "1"))'])]
    connected = make(tmp_path, symbol("P", "R1", 0) + label("A", 0, 0, uid="l1")
                     + symbol("P", "R2", 5) + label("A", 5, 0, uid="l2"), libs, name="connected")
    board = board_model(tmp_path)
    report = parity.check(connected, board)
    assert report["status"] == "clean", report
    separate = make(tmp_path, symbol("P", "R1", 0) + label("A", 0, 0, uid="l1")
                    + symbol("P", "R2", 5) + label("B", 5, 0, uid="l2"), libs, name="separate")
    report = parity.check(separate, board)
    assert "PARITY-MERGED-CONNECTION" in {finding["rule"] for finding in report["findings"]}
    data = json.loads(board.read_text(encoding="utf-8"))
    data["pads"][1]["net"] = "B"
    board.write_text(json.dumps(data), encoding="utf-8")
    report = parity.check(connected, board)
    assert "PARITY-MISSING-CONNECTION" in {finding["rule"] for finding in report["findings"]}


def test_native_fixture_parity_is_clean():
    root = Path(__file__).resolve().parents[1]
    report = parity.check(root / "tests" / "fixtures" / "native" / "minimal.kicad_pro")
    assert report["status"] == "clean", report
    assert report["summary"]["partition_expected"] == report["summary"]["partition_actual"]
