"""Zone filling and refill comparison regressions."""
import json

from kicad_scene import constraints, pcb_model, zone_fill
from test_drc import RULES, board_data


def zone_board(tmp_path, *, keepout=False):
    data = board_data()
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
    }]
    if keepout:
        data["keepouts"] = [{
            "id": "ko", "layers": ["F.Cu"],
            "shape": {"kind": "rect", "bounds": [8, 0.5, 8.5, 15]},
        }]
    path = tmp_path / "zone.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def resolver_for(path, board):
    return constraints.ConstraintResolver(path, board_rules=board.rules)


def test_zone_fill_clears_foreign_copper_and_joins_same_net(tmp_path):
    path = zone_board(tmp_path)
    board = pcb_model.load(path)
    resolver = resolver_for(path, board)
    report = zone_fill.fill(board, resolver)
    assert report.status == "complete", report.unsupported
    fill = report.fills["z1"]["F.Cu"]
    foreign = next(pad for pad in board.pads if pad.net == "B")
    same = next(pad for pad in board.pads if pad.net == "A")
    assert fill.distance(foreign.geometry) >= 0.2 - 1e-3
    assert fill.intersects(same.geometry)
    rows = zone_fill.compare(board, report)
    assert rows[0]["iou"] > 0.95
    zone_fill.apply(board, report)
    assert board.zones[0].status == "generated"
    assert any(item.kind == "zone" for item in board.copper)


def test_zone_fill_without_obstacles_keeps_the_region(tmp_path):
    data = board_data()
    data["pads"] = data["pads"][:2]
    data["vias"] = []
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
    }]
    path = tmp_path / "empty-zone.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    assert report.fills["z1"]["F.Cu"].area > 200


def test_zone_fill_removes_islands_without_same_net_copper(tmp_path):
    data = board_data()
    data["pads"][1]["net"] = "B"
    data["tracks"][0]["b"] = [7, 2]
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
    }]
    data["keepouts"] = [{
        "id": "ko", "layers": ["F.Cu"],
        "shape": {"kind": "rect", "bounds": [8, 0.5, 8.5, 15]},
    }]
    path = tmp_path / "zone.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    resolver = resolver_for(path, board)
    report = zone_fill.fill(board, resolver)
    fill = report.fills["z1"]["F.Cu"]
    polygons = zone_fill._polygons(fill)
    assert len(polygons) == 1
    same = next(pad for pad in board.pads if pad.net == "A")
    assert fill.intersects(same.geometry)
