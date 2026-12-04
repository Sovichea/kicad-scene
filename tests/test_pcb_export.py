"""Native export round-trip for the internal PCB model."""
import json

import pytest

from kicad_scene import pcb_export, pcb_model
from test_drc import board_data

NATIVE_RESISTOR = """(footprint "R_0402_1005Metric" (version 20240108) (generator "test")
  (layer "F.Cu")
  (property "Reference" "REF**" (at 0 -1 0) (layer "F.SilkS"))
  (property "Value" "R" (at 0 1 0) (layer "F.Fab"))
  (fp_line (start -1 -0.5) (end 1 -0.5) (stroke (width 0.1) (type solid)) (layer "F.SilkS"))
  (pad "1" smd roundrect (at -0.5 0 0) (size 0.5 1) (layers "F.Cu" "F.Paste" "F.Mask") (net 1 "A"))
  (pad "2" smd roundrect (at 0.5 0 0) (size 0.5 1) (layers "F.Cu" "F.Paste" "F.Mask") (net 2 "B"))
  (model "${KICAD10_3DMODEL_DIR}/Resistor_SMD.3dshapes/R_0402_1005Metric.step")
)"""


def test_native_export_reloads_with_pads_tracks_vias_and_zone(tmp_path):
    data = board_data()
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
    }]
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "board.kicad_pcb"
    project = tmp_path / "board.kicad_pro"
    report = pcb_export.write_native(
        source, pcb_model.load(source), output, project=project,
        project_rules={"min_hole_clearance": 0.25, "min_via_diameter": 0.5},
        allow_missing_footprints=True,
    )
    assert output.is_file() and project.is_file()
    assert report["pads"] == 3
    assert report["tracks"] == 1
    assert report["vias"] == 1
    assert report["missing_footprints"] == ["R1", "R2", "R3"]
    board = pcb_model.load(output)
    assert len(board.pads) == 3
    assert len(board.tracks) == 1
    assert len(board.vias) == 1
    assert board.outline is not None
    assert any(zone.fills for zone in board.zones if not zone.is_keepout)
    assert board.pads[0].net == "A"
    assert board.unsupported == []


def test_native_export_preserves_complete_library_footprints(tmp_path):
    data = board_data()
    data["parts"] = [{
        "id": "R1", "footprint": "Resistor_SMD:R_0402_1005Metric",
        "origin": [2, 2], "angle": 90,
        "envelope": {"kind": "rect", "bounds": [1, 1, 3, 3]},
        "footprint_native": NATIVE_RESISTOR,
        "footprint_sha256": pcb_export.sha256(NATIVE_RESISTOR.encode()).hexdigest(),
        "footprint_source": {"path": "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod"},
        "catalog_id": "catalog",
    }]
    data["pads"] = [
        {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [2, 1.5], "net": "A",
         "shape": {"kind": "rect", "bounds": [1.75, 1.25, 2.25, 1.75]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R1:2:1", "part": "R1", "pin": "2", "at": [2, 2.5], "net": "B",
         "shape": {"kind": "rect", "bounds": [1.75, 2.25, 2.25, 2.75]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
    ]
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "board.kicad_pcb"
    project = tmp_path / "board.kicad_pro"
    report = pcb_export.write_native(
        source, pcb_model.load(source), output, project=project,
    )
    assert report["missing_footprints"] == []
    assert report["footprint_inventory"][0]["sha256"] == data["parts"][0]["footprint_sha256"]
    assert report["footprint_inventory"][0]["library_id"] == "Resistor_SMD:R_0402_1005Metric"
    assert '(footprint "Resistor_SMD:R_0402_1005Metric"' in output.read_text(encoding="utf-8")
    assert (tmp_path / "board-Resistor_SMD.pretty" / "R_0402_1005Metric.kicad_mod").is_file()
    table = (tmp_path / "fp-lib-table").read_text(encoding="utf-8")
    assert '${KIPRJMOD}/board-Resistor_SMD.pretty' in table
    board = pcb_model.load(output)
    assert len(board.pads) == 2
    assert {pad.net for pad in board.pads} == {"A", "B"}
    # The footprint is rotated 90 degrees clockwise in authoring terms, so
    # the board pad angle is absolute and the tall pads become horizontal.
    for pad in board.pads:
        assert pad.angle == 270
        x0, y0, x1, y1 = pad.geometry.bounds
        assert x1 - x0 == pytest.approx(1.0)
        assert y1 - y0 == pytest.approx(0.5)
    assert board.unsupported == []


def test_native_export_writes_project_symbol_libraries(tmp_path):
    schematic = tmp_path / "design.kicad_sch"
    schematic.write_text(
        '(kicad_sch (version 20240108) (generator test)\n'
        '  (lib_symbols\n'
        '    (symbol "Resistor_SMD:R_0402_1005Metric"\n'
        '      (property "Reference" "R" (at 0 0 0) (effects (font (size 1 1))))))\n'
        ')\n',
        encoding="utf-8",
    )
    data = board_data()
    data["parts"] = []
    data["pads"] = []
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    report = pcb_export.write_native(
        source, pcb_model.load(source), tmp_path / "board.kicad_pcb",
        schematic=schematic, project=tmp_path / "board.kicad_pro",
    )
    symbol = tmp_path / "board-Resistor_SMD.kicad_sym"
    table = tmp_path / "sym-lib-table"
    assert symbol.is_file() and table.is_file()
    assert report["symbol_libraries"] == {"Resistor_SMD": str(symbol)}
    assert "(symbol \"R_0402_1005Metric\"" in symbol.read_text(encoding="utf-8")
    assert '${KIPRJMOD}/board-Resistor_SMD.kicad_sym' in table.read_text(encoding="utf-8")


def test_native_export_rejects_missing_footprints_by_default(tmp_path):
    data = board_data()
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="missing native footprint"):
        pcb_export.write_native(
            source, pcb_model.load(source), tmp_path / "board.kicad_pcb",
        )


def test_native_export_rejects_changed_footprint_text(tmp_path):
    data = board_data()
    data["parts"] = [{
        "id": "R1", "footprint": "Resistor_SMD:R_0402_1005Metric",
        "origin": [2, 2], "angle": 0,
        "envelope": {"kind": "rect", "bounds": [1, 1, 3, 3]},
        "footprint_native": NATIVE_RESISTOR,
        "footprint_sha256": "0" * 64,
    }]
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        pcb_export.write_native(
            source, pcb_model.load(source), tmp_path / "board.kicad_pcb",
        )
