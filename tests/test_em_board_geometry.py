from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))

from board_geometry import (  # noqa: E402
    parse_board,
    shortest_path,
    trace_resistance,
    microstrip_inductance_per_mm,
    microstrip_z0,
    via_inductance,
)

P01 = ROOT / "electromechanical" / "patterns" / "pcb" / "P01-decoupling" / "design" / "local" / "p01_local.kicad_pcb"
P03 = ROOT / "electromechanical" / "patterns" / "pcb" / "P03-reference-plane" / "design" / "slot" / "p03_slot.kicad_pcb"


def test_p01_geometry_and_stackup():
    board = parse_board(P01)
    assert board.outline == [(0.0, 0.0), (30.0, 0.0), (30.0, 20.0), (0.0, 20.0)]
    assert board.dielectric_height("F.Cu", "In1.Cu") == 0.2
    assert board.footprints["C1"].pads["1"].net == "+5V"
    path = shortest_path(board, "+5V", board.footprints["J1"].pads["1"].at, board.footprints["C1"].pads["1"].at)
    assert path
    assert sum(track.length for track in path) > 10.0


def test_p03_slot_is_parsed_from_native_zone():
    board = parse_board(P03)
    gnd = [zone for zone in board.zones if zone.net == "GND" and zone.layer == "B.Cu"][0]
    assert len(gnd.holes) == 1
    assert gnd.holes[0] == [(14.0, 2.0), (14.0, 10.0), (16.0, 10.0), (16.0, 2.0)]


def test_analytic_helpers_are_physical():
    assert 30 < microstrip_z0(0.5, 0.2)[0] < 60
    assert microstrip_inductance_per_mm(0.5, 0.2) > 0
    assert via_inductance(1.6, 0.6) > 0
    assert trace_resistance(10, 0.5, 0.035) > 0
    hot = trace_resistance(10, 0.5, 0.035, temperature_c=45)
    cold = trace_resistance(10, 0.5, 0.035, temperature_c=20)
    assert hot > cold
