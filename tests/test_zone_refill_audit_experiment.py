"""Conservative geometry checks for native refill evidence."""
from pathlib import Path
import sys

import pytest

from kicad_scene.pcb_model import load

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/external-autorouter"))
from zone_refill_audit import audit  # noqa: E402


def _board(path, *, fill="(xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19)", extra="", offset=False):
    smd = """(footprint "Test:Land" (layer "F.Cu") (at 4 4)
        (property "Reference" "U1")
        (pad "1" smd rect (at 0 0) (size 1 1) (drill (offset 0.4 0))
          (layers "F.Cu" "F.Mask") (net 1 "SIG")
          (uuid "bbbbbbbb-bbbb-4bbb-8bbb-bbbbbbbbbbbb")))""" if offset else ""
    path.write_text("""(kicad_pcb (version 20240108) (generator pcbnew)
      (general (thickness 1.6)) (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
      (setup (pad_to_mask_clearance 0)) (net 1 "SIG") (net 2 "GND")
      (gr_rect (start 0 0) (end 20 20) (stroke (width 0.05) (type solid)) (fill none) (layer "Edge.Cuts"))
      (zone (net 2) (net_name "GND") (layer "F.Cu")
        (uuid "bbbbbbbb-bbbb-4bbb-8bbb-aaaaaaaaaaaa")
        (hatch edge 0.5) (connect_pads yes (clearance 0.2))
        (min_thickness 0.2) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
        (polygon (pts (xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19)))
        (filled_polygon (layer "F.Cu") (pts """ + fill + ")))" + smd + extra + ")")
    return path


TRACK = """(segment (start 4 3) (end 6 3) (width 0.2) (layer "F.Cu") (net 1)
                 (uuid "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaaa"))"""
LOCAL = "(xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19) (xy 1 3.15) (xy 4 3.15) (xy 6 3.15) (xy 6 2.85) (xy 4 2.85) (xy 1 2.85)"
NOTCH = "(xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19) (xy 1 18) (xy 4 18) (xy 4 17) (xy 1 17)"
INSIDE = "(xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19) (xy 1 3.03) (xy 3.95 3.03) (xy 3.95 3.15) (xy 6 3.15) (xy 6 2.85) (xy 3.95 2.85) (xy 3.95 2.97) (xy 1 2.97)"


def test_unchanged_fill_only_adds_scoped_route(tmp_path):
    a = _board(tmp_path / "a.kicad_pcb")
    c = _board(tmp_path / "c.kicad_pcb", extra=TRACK)
    result = audit(a, c, allowed_nets={"SIG"})
    assert result["status"] == "passed"
    assert result["zones"][0]["verdict"] == "unchanged"
    assert result["added_tracks"] == 1


@pytest.mark.parametrize(("fill", "layers", "expected"), [
    (NOTCH, set(), "unapproved-layer"),
    (NOTCH, {"F.Cu"}, "nonlocal-change"),
    (LOCAL, {"F.Cu"}, "nonlocal-change"),
    (INSIDE, {"F.Cu"}, "nonlocal-change"),
])
def test_nonlocal_or_unapproved_changes_require_review(tmp_path, fill, layers, expected):
    a = _board(tmp_path / "a.kicad_pcb")
    c = _board(tmp_path / "c.kicad_pcb", extra=TRACK, fill=fill)
    result = audit(a, c, allowed_nets={"SIG"}, refill_layers=layers)
    assert result["status"] == "review"
    assert result["zones"][0]["verdict"] == expected
    assert result["zones"][0]["outside_mm2"] > 0


def test_small_local_sidewall_change_passes_inside_explicit_envelope(tmp_path):
    a = _board(tmp_path / "a.kicad_pcb")
    c = _board(tmp_path / "c.kicad_pcb", extra=TRACK,
               fill="(xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19) (xy 1 3.01) (xy 1.2 3.01) (xy 1.2 2.99) (xy 1 2.99)")
    near_edge_track = TRACK.replace("(start 4 3)", "(start 1 3)")
    c.write_text(c.read_text().replace(TRACK, near_edge_track))
    result = audit(a, c, allowed_nets={"SIG"}, refill_layers={"F.Cu"})
    assert result["status"] == "passed"
    assert result["zones"][0]["verdict"] == "local-change"


def test_rejects_moved_existing_track_and_out_of_scope_net(tmp_path):
    a = _board(tmp_path / "a.kicad_pcb", extra=TRACK)
    c = _board(tmp_path / "c.kicad_pcb", extra=TRACK.replace("(end 6 3)", "(end 6 4)"))
    with pytest.raises(ValueError, match="existing routing changed"):
        audit(a, c, allowed_nets={"SIG"})
    a = _board(tmp_path / "a.kicad_pcb")
    with pytest.raises(ValueError, match="unauthorized net"):
        audit(a, c, allowed_nets={"GND"})


def test_offset_only_smd_land_has_shifted_copper_without_a_hole(tmp_path):
    a = _board(tmp_path / "a.kicad_pcb", offset=True)
    b = load(a)
    assert not b.unsupported
    pad, = b.pads
    assert pad.geometry.centroid.x == pytest.approx(4.4)
    assert pad.drill_mm == 0 and pad.drill_geometry is None
