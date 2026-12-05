"""Canonical PCB model regressions."""
from pathlib import Path

import pytest
from shapely.geometry import Point

from kicad_scene import pcb_model

ROOT = Path(__file__).resolve().parents[1]


def test_native_board_model_has_expected_copper_and_rules():
    board = pcb_model.load(ROOT / "tests/fixtures/native/minimal.kicad_pcb")
    assert board.schema == "kicad-pcb"
    assert board.copper_layers == ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
    assert len(board.pads) == 2
    assert len(board.tracks) == 1
    assert len(board.vias) == 1
    assert len(board.silk) == 2
    assert board.outline is not None and board.outline_closed
    assert board.rules["pad_to_mask_clearance"] == 0.0
    assert board.rules["allow_soldermask_bridges_in_footprints"] is False
    assert board.unsupported == []
    assert board.copper_objects()


def test_zone_fills_keep_their_declared_layer():
    board = pcb_model.load(ROOT / "tests/fixtures/native/minimal.kicad_pcb")
    assert board.zones
    for zone in board.zones:
        if zone.is_keepout:
            continue
        assert zone.fills
        assert len(zone.fill_layers) == len(zone.fills)
        assert set(zone.fill_layers) <= set(zone.layers)
    for obj in board.copper:
        if obj.kind == "zone":
            assert len(obj.layers) == 1
            assert obj.layers[0].endswith(".Cu")


def test_outer_layer_pair_expands_only_outer_layers():
    layers = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
    assert pcb_model._copper_layers(["F&B.Cu"], layers) == ("F.Cu", "B.Cu")
    assert pcb_model._copper_layers(["*.Cu"], layers) == layers
    assert pcb_model._copper_layers(["In1.Cu"], layers) == ("In1.Cu",)


def test_silkscreen_text_is_parsed_with_rotated_footprint_origin(tmp_path):
    path = tmp_path / "text.kicad_pcb"
    path.write_text("""
(kicad_pcb (version 20240108) (generator pcbnew)
  (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (37 "F.SilkS" user))
  (net 0 "") (net 1 "A")
  (footprint "Test" (layer "F.Cu") (at 10 20 90)
    (fp_text reference "U1" (at 1 0 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1 "A"))
  )
  (gr_text "board" (at 5 5 0) (layer "F.SilkS") (effects (font (size 1.2 1.2) (thickness 0.15))))
)
""", encoding="utf-8")
    board = pcb_model.load(path)
    texts = [item for item in board.silk if item.kind == "text"]
    assert len(texts) == 2
    assert {item.text for item in texts} == {"U1", "board"}
    assert [item for item in board.unsupported if "outline" not in item] == []


def test_board_pad_angle_is_absolute_not_relative_to_footprint(tmp_path):
    path = tmp_path / "rotated.kicad_pcb"
    path.write_text(
        "(kicad_pcb (version 20240108) (generator test)\n"
        '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal))\n'
        '  (net 0 "") (net 1 "A")\n'
        "  (gr_rect (start 0 0) (end 20 20) "
        '(stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))\n'
        '  (footprint "device:R" (layer "F.Cu") (at 10 10 270)\n'
        '    (property "Reference" "R1" (at 0 0 0) (layer "F.SilkS"))\n'
        '    (pad "1" smd rect (at -1 0 270) (size 2 1) '
        '(layers "F.Cu") (net 1 "A")))\n'
        ")\n",
        encoding="utf-8",
    )
    board = pcb_model.load(path)
    pad = board.pads[0]
    assert pad.at == (10.0, 9.0)
    assert pad.angle == 270
    x0, y0, x1, y1 = pad.geometry.bounds
    assert x1 - x0 == pytest.approx(1.0)
    assert y1 - y0 == pytest.approx(2.0)
    assert board.unsupported == []


def test_drill_offset_moves_copper_but_not_hole_anchor(tmp_path):
    path = tmp_path / "offset.kicad_pcb"
    path.write_text(
        "(kicad_pcb (version 20240108) (generator test)\n"
        '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal))\n'
        '  (net 0 "") (net 1 "A")\n'
        "  (gr_rect (start 0 0) (end 20 20) "
        '(stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))\n'
        '  (footprint "device:TO92" (layer "F.Cu") (at 10 10 0)\n'
        '    (property "Reference" "Q1" (at 0 0 0) (layer "F.SilkS"))\n'
        '    (pad "1" thru_hole rect (at 0 0) (size 1.1 1.8) '
        '(drill 0.75 (offset 0 0.4)) (layers "*.Cu" "*.Mask") (net 1 "A")))\n'
        ")\n",
        encoding="utf-8",
    )
    board = pcb_model.load(path)
    pad = board.pads[0]
    assert pad.at == (10.0, 10.0)
    assert pad.drill_offset == (0.0, 0.4)
    x0, y0, x1, y1 = pad.geometry.bounds
    assert (x0, y0, x1, y1) == pytest.approx((9.45, 9.5, 10.55, 11.3))
    hole = board.holes[0]
    assert hole.geometry.centroid.x == pytest.approx(10.0)
    assert hole.geometry.centroid.y == pytest.approx(10.0)
    assert board.unsupported == []


def test_roundrect_pad_rotation_matches_kicad_screen_convention(tmp_path):
    path = tmp_path / "roundrect.kicad_pcb"
    path.write_text(
        "(kicad_pcb (version 20240108) (generator test)\n"
        '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal))\n'
        '  (net 0 "") (net 1 "A")\n'
        "  (gr_rect (start 0 0) (end 20 20) "
        '(stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))\n'
        '  (footprint "device:Q" (layer "F.Cu") (at 10 10 0)\n'
        '    (property "Reference" "Q1" (at 0 0 0) (layer "F.SilkS"))\n'
        '    (pad "1" smd roundrect (at 0 0 45) (size 0.3 1.5) '
        '(roundrect_rratio 0.25) (layers "F.Cu") (net 1 "A")))\n'
        ")\n",
        encoding="utf-8",
    )
    board = pcb_model.load(path)
    geometry = board.pads[0].geometry
    # Positive board-pad angles run counter-clockwise on screen, so the long
    # axis runs from upper-left to lower-right.
    assert geometry.contains(Point(10.4, 10.4))
    assert not geometry.contains(Point(10.4, 9.6))
    assert board.unsupported == []


def test_connect_pads_are_not_unconnected_terminals(tmp_path):
    path = tmp_path / "jumper.kicad_pcb"
    path.write_text(
        "(kicad_pcb (version 20240108) (generator test)\n"
        '  (layers (0 "F.Cu" signal) (31 "B.Cu" signal))\n'
        '  (net 0 "") (net 1 "A")\n'
        "  (gr_rect (start 0 0) (end 20 20) "
        '(stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))\n'
        '  (footprint "device:JP" (layer "F.Cu") (at 10 10 0)\n'
        '    (property "Reference" "JP1" (at 0 0 0) (layer "F.SilkS"))\n'
        '    (pad "1" connect custom (at 0 0) (size 1 1) '
        '(layers "F.Cu") (net 1 "A") '
        '(options (clearance outline) (anchor rect)) '
        '(primitives (gr_poly (pts (xy -0.4 -0.4) (xy 0.4 -0.4) (xy 0.4 0.4)) '
        '(width 0) (fill yes)))))\n'
        ")\n",
        encoding="utf-8",
    )
    board = pcb_model.load(path)
    assert board.pads[0].pad_type == "connect"
    assert board.pads[0].terminal is False
    assert board.pads[0].geometry is not None


def test_oval_pads_do_not_collapse(tmp_path):
    path = tmp_path / "oval.kicad_pcb"
    path.write_text("""
(kicad_pcb (version 20240108) (generator pcbnew)
  (layers (0 "F.Cu" signal) (31 "B.Cu" signal))
  (net 0 "") (net 1 "A")
  (footprint "Test" (layer "F.Cu") (at 5 5)
    (property "Reference" "U1" (at 0 0 0))
    (pad "1" thru_hole oval (at 0 0 0) (size 1.905 2) (drill 1.1) (layers "*.Cu" "*.Mask") (net 1 "A")))
)
""", encoding="utf-8")
    board = pcb_model.load(path)
    pad = next(pad for pad in board.pads if pad.number == "1")
    assert pad.geometry is not None
    assert pad.geometry.area > 1.0
    assert pad.status == "bounded"
    assert board.approximations


def test_vias_are_layer_aware_and_have_hole_geometry():
    board = pcb_model.load(ROOT / "tests/fixtures/native/minimal.kicad_pcb")
    assert board.vias
    assert all(len(via.layers) == 4 for via in board.vias)
    assert all(via.drill_geometry is not None for via in board.vias)
    assert all(via.status == "exact" for via in board.vias)
