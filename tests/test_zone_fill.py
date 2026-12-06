"""Zone filling and refill comparison regressions."""
import json
from pathlib import Path

from test_drc import board_data

from kicad_scene import constraints, drc, fill_io, pcb_model, zone_fill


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


def test_thermal_spokes_connect_pad_and_leave_a_gap(tmp_path):
    data = board_data()
    data["pads"][0]["zone_connect"] = 1
    data["pads"][0]["thermal_gap"] = 0.3
    data["pads"][0]["thermal_bridge_width"] = 0.3
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
        "connect_clearance": 0.2, "thermal_gap": 0.3,
        "thermal_bridge_width": 0.3, "min_thickness": 0.2,
    }]
    path = tmp_path / "thermal.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    connection = next(item for item in report.connections if item.pad_id == "R1:1:0")
    assert connection.mode == "thermal"
    assert connection.spokes >= 2
    fill = report.fills["z1"]["F.Cu"]
    pad = next(pad for pad in board.pads if pad.id == "R1:1:0")
    ring = pad.geometry.buffer(0.12).difference(pad.geometry)
    assert fill.intersects(pad.geometry)
    assert ring.intersection(fill).area / ring.area < 0.7


def test_solid_and_disconnected_pad_overrides(tmp_path):
    data = board_data()
    data["pads"][0]["zone_connect"] = 2
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
        "connect_clearance": 0.2,
    }]
    path = tmp_path / "solid.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    pad = next(pad for pad in board.pads if pad.id == "R1:1:0")
    ring = pad.geometry.buffer(0.12).difference(pad.geometry)
    assert ring.intersection(report.fills["z1"]["F.Cu"]).area / ring.area > 0.5
    assert next(item for item in report.connections if item.pad_id == pad.id).mode == "solid"

    data["pads"][0]["zone_connect"] = 0
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    pad = next(pad for pad in board.pads if pad.id == "R1:1:0")
    fill = report.fills["z1"]["F.Cu"]
    assert fill.distance(pad.geometry) >= 0.2 - 1e-3
    assert next(item for item in report.connections if item.pad_id == pad.id).mode == "none"


def test_zone_priority_keeps_lower_zone_clear(tmp_path):
    data = board_data()
    data["regions"] = [
        {"id": "high", "net": "A", "layer": "F.Cu", "priority": 2,
         "shape": {"kind": "rect", "bounds": [0.5, 0.5, 8, 8]},
         "connect_clearance": 0.2},
        {"id": "low", "net": "B", "layer": "F.Cu", "priority": 0,
         "shape": {"kind": "rect", "bounds": [7, 7, 15, 15]},
         "connect_clearance": 0.2},
    ]
    path = tmp_path / "priority.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    resolver = resolver_for(path, board)
    report = zone_fill.fill(board, resolver)
    high = report.fills["high"]["F.Cu"]
    low = report.fills["low"]["F.Cu"]
    required = resolver.clearance("B", "A", "F.Cu").value
    assert high.intersects(low) is False
    assert low.distance(high) >= required - 1e-3
    assert [item["zone"] for item in report.priority_order][:2] == ["high", "low"]


def test_island_mode_never_retains_unconnected_copper(tmp_path):
    data = board_data()
    data["pads"][1]["net"] = "B"
    data["tracks"][0]["b"] = [7, 2]
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
        "island_removal_mode": 1,
    }]
    data["keepouts"] = [{
        "id": "ko", "layers": ["F.Cu"],
        "shape": {"kind": "rect", "bounds": [8, 0.5, 8.5, 15]},
    }]
    path = tmp_path / "islands.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    assert len(zone_fill._polygons(report.fills["z1"]["F.Cu"])) == 2


def test_internal_serialization_and_freshness(tmp_path):
    source = tmp_path / "source.json"
    source.write_text(json.dumps(board_data(regions=[{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
    }])), encoding="utf-8")
    board = pcb_model.load(source)
    resolver = resolver_for(source, board)
    report = zone_fill.fill(board, resolver)
    output = tmp_path / "filled.json"
    result = fill_io.serialize_internal(source, board, report, output)
    assert Path(result["evidence"]).is_file()
    reloaded = pcb_model.load(output)
    assert reloaded.zones[0].status == "generated"
    assert reloaded.zones[0].fills
    expected = report.fills["z1"]["F.Cu"]
    actual = zone_fill._union(reloaded.zones[0].fills)
    assert actual.symmetric_difference(expected).area <= expected.length * 1e-6
    stored = json.loads(output.read_text(encoding="utf-8"))["regions"][0]["fills"]
    assert sum(len(f["shape"]["holes"]) for f in stored) == sum(
        len(p.interiors) for p in zone_fill._polygons(expected))
    resolver2 = resolver_for(output, reloaded)
    assert fill_io.freshness(reloaded, resolver2, output)["status"] == "fresh"
    check = drc.check(output, board_path=output, require_current_zones=True)
    assert check["status"] == "clean", check
    data = json.loads(output.read_text(encoding="utf-8"))
    data["tracks"].append({"id": "extra", "net": "A", "layer": "F.Cu",
                           "a": [2, 2], "b": [2, 3], "width_mm": 0.3})
    output.write_text(json.dumps(data), encoding="utf-8")
    stale = pcb_model.load(output)
    assert fill_io.freshness(stale, resolver_for(output, stale), output)["status"] == "stale"
    check = drc.check(output, board_path=output, require_current_zones=True)
    assert check["status"] == "incomplete"


def test_minimum_width_removes_narrow_neck(tmp_path):
    data = board_data()
    data["pads"][1]["net"] = "B"
    data["tracks"] = []
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu", "min_thickness": 0.5,
        "shape": {"kind": "polygon", "outer": [
            [0.5, 0.5], [5, 0.5], [5, 2.95], [7, 2.95], [7, 0.5], [12, 0.5],
            [12, 5.5], [7, 5.5], [7, 3.05], [5, 3.05], [5, 5.5], [0.5, 5.5],
        ]},
    }]
    path = tmp_path / "neck.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    fill = report.fills["z1"]["F.Cu"]
    polygons = zone_fill._polygons(fill)
    assert len(polygons) == 1
    assert fill.bounds[2] < 6
    assert fill.is_valid


def test_minimum_width_reports_neck_that_cannot_be_removed(tmp_path):
    data = board_data()
    data["pads"][1]["net"] = "A"
    data["tracks"] = []
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu", "min_thickness": 0.5,
        "shape": {"kind": "polygon", "outer": [
            [0.5, 0.5], [5, 0.5], [5, 2.9], [9, 2.9], [9, 0.5], [14, 0.5],
            [14, 5.5], [9, 5.5], [9, 3.1], [5, 3.1], [5, 5.5], [0.5, 5.5],
        ]},
    }]
    path = tmp_path / "required-neck.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    assert any(item.rule == "ZONE-MIN-WIDTH" for item in report.findings)
    fill = report.fills["z1"]["F.Cu"]
    for pad in board.pads:
        if pad.net == "A":
            assert fill.buffer(1e-6).intersects(pad.geometry)


def test_undersized_thermal_spoke_is_widened_to_minimum_width(tmp_path):
    data = board_data()
    data["pads"][0]["zone_connect"] = 1
    data["pads"][0]["thermal_gap"] = 0.3
    data["pads"][0]["thermal_bridge_width"] = 0.2
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
        "connect_clearance": 0.2, "thermal_gap": 0.3,
        "thermal_bridge_width": 0.2, "min_thickness": 0.5,
    }]
    path = tmp_path / "thin-spoke.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    connection = next(item for item in report.connections if item.pad_id == "R1:1:0")
    assert connection.spoke_width >= 0.5
    assert connection.spokes >= 2
    assert not any(item.rule == "ZONE-MIN-WIDTH" for item in report.findings)
    pad = next(pad for pad in board.pads if pad.id == "R1:1:0")
    assert report.fills["z1"]["F.Cu"].buffer(1e-6).intersects(pad.geometry)


def test_native_serialization_roundtrip(tmp_path):
    path = tmp_path / "zone.kicad_pcb"
    path.write_text("""
(kicad_pcb (version 20240108) (generator pcbnew)
  (general (thickness 1.6))
  (layers (0 "F.Cu" signal) (31 "B.Cu" signal))
  (net 0 "") (net 1 "A")
  (setup (pad_to_mask_clearance 0))
  (gr_rect (start 0 0) (end 20 20) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))
  (footprint "Test" (layer "F.Cu") (at 5 5)
    (property "Reference" "R1" (at 0 0 0))
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net 1 "A")))
  (zone (net 1) (layer "F.Cu") (uuid "zone-a") (hatch edge 0.5)
    (connect_pads yes (clearance 0.2))
    (min_thickness 0.2)
    (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
    (polygon (pts (xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19))))
  (zone (net 0) (layer "F.Cu") (uuid "keep-a") (hatch edge 0.5)
    (keepout (copperpour not_allowed) (tracks not_allowed) (vias not_allowed) (pads not_allowed))
    (polygon (pts (xy 9 9) (xy 11 9) (xy 11 11) (xy 9 11))))
)
""", encoding="utf-8")
    board = pcb_model.load(path)
    resolver = constraints.ConstraintResolver(path, board_rules=board.rules)
    report = zone_fill.fill(board, resolver)
    output = tmp_path / "filled.kicad_pcb"
    result = fill_io.serialize_native(path, board, report, output)
    assert Path(result["evidence"]).is_file()
    reloaded = pcb_model.load(output)
    generated = next(zone for zone in reloaded.zones if not zone.is_keepout)
    assert generated.fills
    expected = report.fills[generated.id]["F.Cu"]
    restored = zone_fill._union(generated.fills)
    assert len(restored.interiors) == 1
    assert expected.symmetric_difference(restored).area < 1e-6
    assert fill_io.freshness(
        reloaded, constraints.ConstraintResolver(output, board_rules=reloaded.rules), output
    )["status"] == "fresh"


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


def test_same_net_disjoint_zones_stay_in_their_own_outlines(tmp_path):
    data = board_data(tracks=[], vias=[])
    data["regions"] = [
        {"id": "high", "net": "A", "layer": "F.Cu", "priority": 1,
         "shape": {"kind": "rect", "bounds": [0.5, 0.5, 4, 4]}, "min_thickness": 0.2},
        {"id": "low", "net": "A", "layer": "F.Cu",
         "shape": {"kind": "rect", "bounds": [8, 0.5, 12, 4]}, "min_thickness": 0.2},
    ]
    path = tmp_path / "disjoint.json"
    path.write_text(json.dumps(data))
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    assert report.status == "complete", report.to_dict()
    for zone in board.zones:
        fill = report.fills[zone.id]["F.Cu"]
        assert fill.area > 0
        assert zone.outline.buffer(1e-8).covers(fill)
    assert not report.fills["high"]["F.Cu"].intersects(report.fills["low"]["F.Cu"])


def test_same_net_zone_can_reach_pad_through_later_zone(tmp_path):
    data = board_data(tracks=[], vias=[])
    data["regions"] = [
        {"id": "high", "net": "A", "layer": "F.Cu", "priority": 1,
         "shape": {"kind": "rect", "bounds": [3, 1, 6, 3]}, "min_thickness": 0.2},
        {"id": "low", "net": "A", "layer": "F.Cu",
         "shape": {"kind": "rect", "bounds": [1, 1, 4, 3]}, "min_thickness": 0.2},
    ]
    path = tmp_path / "shared.json"
    path.write_text(json.dumps(data))
    board = pcb_model.load(path)
    report = zone_fill.fill(board, resolver_for(path, board))
    assert report.status == "complete", report.to_dict()
    assert report.fills["high"]["F.Cu"].area > 5
    for zone in board.zones:
        assert zone.outline.buffer(1e-8).covers(report.fills[zone.id]["F.Cu"])


def test_minimum_width_never_expands_legal_polygon(tmp_path):
    from shapely.geometry import Polygon
    from types import SimpleNamespace
    legal = Polygon([(0, 0), (5, 0), (5, 3), (2, 1), (0, 3)])
    report = zone_fill.FillReport()
    result = zone_fill._apply_minimum_width(legal, 0.25, report,
                                             SimpleNamespace(name="test", id="test"), "F.Cu")
    assert legal.buffer(1e-8).covers(result)
    assert result.area > 0
