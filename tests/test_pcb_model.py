"""Canonical PCB model regressions."""
from pathlib import Path

from kicad_scene import pcb_model

ROOT = Path(__file__).resolve().parents[1]


def test_native_board_model_has_expected_copper_and_rules():
    board = pcb_model.load(ROOT / "demo/brd4270b/brd4270b.kicad_pcb")
    assert board.schema == "kicad-pcb"
    assert board.copper_layers == ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")
    assert len(board.pads) == 212
    assert len(board.tracks) == 463
    assert len(board.vias) == 80
    assert len(board.silk) == 140
    assert board.outline is not None and board.outline_closed
    assert board.rules["pad_to_mask_clearance"] == 0.0
    assert board.rules["allow_soldermask_bridges_in_footprints"] is False
    assert board.unsupported == []
    assert board.copper_objects()


def test_zone_fills_keep_their_declared_layer():
    board = pcb_model.load(ROOT / "demo/brd4270b/brd4270b.kicad_pcb")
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
    board = pcb_model.load(ROOT / "demo/brd4270b/brd4270b.kicad_pcb")
    assert all(len(via.layers) == 4 for via in board.vias)
    assert all(via.drill_geometry is not None for via in board.vias)
    assert all(via.status == "exact" for via in board.vias)
