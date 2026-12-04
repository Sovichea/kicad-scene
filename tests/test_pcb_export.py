"""Native export round-trip for the internal PCB model."""
import json

from kicad_scene import pcb_export, pcb_model
from test_drc import board_data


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
    )
    assert output.is_file() and project.is_file()
    assert report["pads"] == 3
    assert report["tracks"] == 1
    assert report["vias"] == 1
    board = pcb_model.load(output)
    assert len(board.pads) == 3
    assert len(board.tracks) == 1
    assert len(board.vias) == 1
    assert board.outline is not None
    assert any(zone.fills for zone in board.zones if not zone.is_keepout)
    assert board.pads[0].net == "A"
    assert board.unsupported == []
