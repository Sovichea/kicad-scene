"""Regression checks for the opt-in filled power trunk guard."""
import sys
from pathlib import Path
import pytest
from shapely.geometry import box

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/external-autorouter"))
from power_path_guard import measure, verify


def test_width_gate_detects_a_connected_notch():
    plain = box(0, 0, 10, 3)
    notched = plain.difference(box(4.9, 2.3, 5.1, 3.1))
    assert measure(plain, (2, 1.5), (8, 1.5), 2.5)["width_path"]
    result = measure(notched, (2, 1.5), (8, 1.5), 2.5)
    assert result["connected"] and not result["width_path"]


def test_two_wide_islands_are_not_a_path():
    clipped = box(0, 0, 10, 3).difference(box(4.9, -0.1, 5.1, 3.1))
    result = measure(clipped, (2, 1.5), (8, 1.5), 2.5)
    assert not result["connected"] and not result["width_path"]


@pytest.mark.parametrize("width", [0, -1, float("nan"), float("inf")])
def test_invalid_width(width):
    with pytest.raises(ValueError):
        measure(box(0, 0, 10, 3), (2, 1), (8, 1), width)


def test_rejects_nonfinite_and_coincident_witnesses():
    geometry = box(0, 0, 10, 3)
    for a, b in [((2, 1), (2, 1)), ((float("inf"), 0), (8, 1))]:
        with pytest.raises(ValueError):
            measure(geometry, a, b, 1)


ZONE = "2f439cc1-5f49-4638-97bd-8d03c5de5551"
FULL = "(xy 0 0) (xy 10 0) (xy 10 3) (xy 0 3)"
NOTCHED = "(xy 0 0) (xy 4.8 0) (xy 4.8 0.7) (xy 5.2 0.7) (xy 5.2 0) (xy 10 0) (xy 10 3) (xy 0 3)"


def write_board(path, fill, *, net="+3V3", outline=FULL):
    path.write_text(f'''(kicad_pcb (version 20240108) (generator test)
      (general (thickness 1.6))
      (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
      (net 0 "") (net 1 "{net}")
      (gr_rect (start -1 -1) (end 11 4) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))
      (zone (net 1) (net_name "{net}") (layer "B.Cu") (uuid {ZONE})
        (hatch edge 0.5) (connect_pads yes (clearance 0.25)) (min_thickness 0.2)
        (fill yes (thermal_gap 0.25) (thermal_bridge_width 0.3))
        (polygon (pts {outline}))
        {f'(filled_polygon (layer "B.Cu") (pts {fill}))' if fill else ""})
    )''', encoding="utf-8")
    return path


def test_named_zone_gate_against_saved_board_files(tmp_path):
    baseline = write_board(tmp_path / "base.kicad_pcb", FULL)
    changed = write_board(tmp_path / "cut.kicad_pcb", NOTCHED)
    missing = write_board(tmp_path / "missing.kicad_pcb", None)
    wrong_net = write_board(tmp_path / "wrong.kicad_pcb", FULL, net="GPIO")
    altered = write_board(tmp_path / "altered.kicad_pcb", NOTCHED, outline=NOTCHED)
    args = dict(zone_id=ZONE, net="+3V3", layer="B.Cu",
                source=(2, 1.5), load_point=(8, 1.5), width_mm=2.5)
    assert verify(baseline, baseline, **args)["status"] == "passed"
    assert verify(baseline, changed, **args)["status"] == "rejected"
    assert verify(changed, baseline, **args)["status"] == "baseline-failed"
    assert verify(baseline, missing, **args)["status"] == "rejected"
    with pytest.raises(ValueError, match="zone ID, net and layer"):
        verify(baseline, wrong_net, **args)
    with pytest.raises(ValueError, match="outline changed"):
        verify(baseline, altered, **args)
