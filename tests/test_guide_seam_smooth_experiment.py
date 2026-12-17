"""Focused bounded guide-seam discovery/planning tests."""
import importlib.util
from pathlib import Path

import pytest

from kicad_scene import sexpr
from kicad_scene.pcb_model import load

PATH = (Path(__file__).resolve().parents[1] / "experiments" / "external-autorouter"
        / "guide_seam_smooth.py")
SPEC = importlib.util.spec_from_file_location("guide_seam_smooth", PATH)
planner = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(planner)


@pytest.fixture
def fixture(tmp_path):
    p = tmp_path / "before.kicad_pcb"
    p.write_text('(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal) (31 "B.Cu" signal))\n'
                 '\t(gr_rect (start 0 0) (end 40 40) (stroke (width 0.05) (type solid)) (fill none) (layer "Edge.Cuts"))\n' +
                 "".join(
                     f'\t(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width 0.2) '
                     f'(layer "F.Cu") (net "{net}") (uuid "12345678-9abc-4def-8000-{ident:012d}"))\n'
                     for net, n, x in (("/A", 0, 10), ("/B", 5, 10.5))
                     for ident, (a,b) in enumerate(zip(
                         [(x-1, 2), (x+.10, 3.10), (x+.10, 9.7), (x, 9.8), (x, 10)],
                         [(x+.10, 3.10), (x+.10, 9.7), (x, 9.8), (x, 10), (x, 13)]), n+1)
                 ) + ')\n')
    return p


def test_planner_discovers_seams_and_preserves_exact_nonselected_native_text(fixture, tmp_path):
    before = fixture.read_text()
    board = load(fixture)
    lanes = planner.discover(sexpr.parse_file(fixture), board, ["/A", "/B"], "F.Cu", 10, .15)
    tracks, tested, shift = planner.search(board, lanes, "F.Cu", .15, .025, .5, 1.)
    assert tested and abs(shift) > 0
    assert len(tracks) == 8
    for l in lanes:
        scoped = [t for t in tracks if t["net"] == l["net"]]
        assert scoped[0]["a"] == l["start"] and scoped[-1]["b"] == l["g"]
        assert all(t["width_mm"] == .2 for t in scoped)
        assert abs(scoped[2]["a"][0] - scoped[2]["b"][0]) >= .35 - planner.TOL
    after = planner.apply_native(before, {i for l in lanes for i in l["removed"]}, tracks, "fixture")
    for line in before.splitlines():
        if "(gr_rect" in line or any(l["guide"] in line for l in lanes):
            assert line in after.splitlines()
    assert fixture.read_text() == before


def test_discovery_and_insufficient_shift_fail_closed(fixture):
    board = load(fixture)
    tree = sexpr.parse_file(fixture)
    with pytest.raises(ValueError, match="one supported short jog"):
        planner.discover(tree, board, ["/A", "/B"], "F.Cu", 10.2, .15)
    lanes = planner.discover(tree, board, ["/A", "/B"], "F.Cu", 10, .15)
    with pytest.raises(ValueError, match="no legal parallel guide-seam candidate"):
        planner.search(board, lanes, "F.Cu", .15, .025, .05, 1.)
