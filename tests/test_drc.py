"""Standalone DRC and constraint resolution regressions."""
import json

from kicad_scene import constraints, drc, manufacturer, pcb_model


RULES = {
    "clearance_mm": 0.2,
    "track_width_mm": 0.2,
    "hole_clearance_mm": 0.25,
    "edge_clearance_mm": 0.3,
    "min_via_diameter": 0.5,
    "min_via_drill": 0.25,
    "min_via_annular_width": 0.1,
    "min_hole_to_hole": 0.25,
    "min_through_hole_diameter": 0.25,
    "min_through_hole_annular_width": 0.1,
    "net_clearance_mm": {},
}


def board_data(**changes):
    pads = [
        {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [2, 2], "net": "A",
         "shape": {"kind": "rect", "bounds": [1.75, 1.75, 2.25, 2.25]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R2:1:0", "part": "R2", "pin": "1", "at": [10, 2], "net": "A",
         "shape": {"kind": "rect", "bounds": [9.75, 1.75, 10.25, 2.25]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R3:1:0", "part": "R3", "pin": "1", "at": [10, 10], "net": "B",
         "shape": {"kind": "rect", "bounds": [9.75, 9.75, 10.25, 10.25]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
    ]
    tracks = [
        {"id": "t1", "net": "A", "layer": "F.Cu", "a": [2, 2], "b": [10, 2], "width_mm": 0.3},
    ]
    vias = [
        {"id": "v1", "net": "A", "at": [5, 2], "diameter_mm": 0.6, "drill_mm": 0.3,
         "layers": ["F.Cu", "B.Cu"]},
    ]
    data = {
        "schema": "pcb-geometry/1",
        "units": "mm",
        "outline": {"kind": "rect", "bounds": [0, 0, 20, 20]},
        "layers": ["F.Cu", "B.Cu"],
        "nets": ["A", "B"],
        "rules": dict(RULES),
        "parts": [
            {"id": "R1", "reference": "R1", "footprint": "Device:R", "origin": [2, 2], "angle": 0,
             "envelope": {"kind": "rect", "bounds": [1, 1, 3, 3]}},
            {"id": "R2", "reference": "R2", "footprint": "Device:R", "origin": [10, 2], "angle": 0,
             "envelope": {"kind": "rect", "bounds": [9, 1, 11, 3]}},
            {"id": "R3", "reference": "R3", "footprint": "Device:R", "origin": [10, 10], "angle": 0,
             "envelope": {"kind": "rect", "bounds": [9, 9, 11, 11]}},
        ],
        "pads": pads,
        "tracks": tracks,
        "vias": vias,
        "regions": [],
        "keepouts": [],
    }
    for key, value in changes.items():
        data[key] = value
    return data


def write_board(tmp_path, **changes):
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board_data(**changes)), encoding="utf-8")
    return path


def rules(report):
    return {finding["rule"] for finding in report["findings"]}


def test_internal_board_is_clean_when_rules_cover_checks(tmp_path):
    report = drc.check(write_board(tmp_path), overrides={"clearance": 0.2})
    assert report["status"] == "clean", report
    assert report["summary"]["findings"] == 0
    assert report["summary"]["open_nets"] == 0
    assert report["summary"]["shorts"] == 0
    assert report["coverage"]["unsupported"] == []


def test_open_and_short_are_physical_not_assignment_based(tmp_path):
    report = drc.check(write_board(tmp_path, tracks=[]), overrides={"clearance": 0.2})
    assert "DRC-OPEN" in rules(report)
    data = board_data()
    data["tracks"] = [{"id": "t1", "net": "B", "layer": "F.Cu", "a": [2, 2], "b": [10, 2],
                       "width_mm": 0.3}]
    path = tmp_path / "short.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path, overrides={"clearance": 0.2})
    assert "DRC-SHORT" in rules(report)


def test_bounded_clearance_uncertainty_makes_verification_incomplete(tmp_path):
    data = board_data(
        pads=[{
            "id": "R1:1:0", "part": "R1", "pin": "1", "at": [5, 5], "net": "A",
            "shape": {"kind": "circle", "at": [5, 5], "diameter": 1.0},
            "drill_mm": 0, "plated": False, "layers": ["F.Cu"],
        }],
        parts=[{
            "id": "R1", "reference": "R1", "footprint": "Device:R",
            "origin": [5, 5], "angle": 0,
            "envelope": {"kind": "rect", "bounds": [4, 4, 6, 6]},
        }],
        vias=[],
        rules={**RULES, "clearance_mm": 0.15},
        tracks=[{
            "id": "t2", "net": "B", "layer": "F.Cu",
            "a": [2, 5.7495], "b": [8, 5.7495], "width_mm": 0.2,
        }],
    )
    path = tmp_path / "near.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path)
    assert report["status"] == "incomplete"
    assert report["summary"]["near_misses"] == 1
    assert report["findings"] == []
    assert any("uncertainty band" in item for item in report["coverage"]["unsupported"])


def test_exact_clearance_below_limit_is_a_finding(tmp_path):
    data = board_data(
        pads=[], vias=[],
        rules={**RULES, "clearance_mm": 0.15},
        tracks=[
            {"id": "t1", "net": "A", "layer": "F.Cu", "a": [2, 2], "b": [10, 2],
             "width_mm": 0.2},
            {"id": "t2", "net": "B", "layer": "F.Cu", "a": [2, 2.3495],
             "b": [10, 2.3495], "width_mm": 0.2},
        ],
    )
    path = tmp_path / "exact-near.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path)
    assert report["status"] == "violations"
    assert any(item["rule"] == "DRC-CLEARANCE" for item in report["findings"])


def test_track_width_and_via_thresholds(tmp_path):
    data = board_data()
    data["tracks"][0]["width_mm"] = 0.1
    data["vias"][0]["diameter_mm"] = 0.4
    data["vias"][0]["drill_mm"] = 0.3
    path = tmp_path / "thresholds.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path, overrides={"clearance": 0.2})
    found = rules(report)
    assert "DRC-TRACK-WIDTH" in found
    assert "DRC-VIA-DIAMETER" in found
    assert "DRC-VIA-ANNULAR" in found

    data["vias"][0]["drill_mm"] = 0.2
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path, overrides={"clearance": 0.2})
    assert "DRC-VIA-DRILL" in rules(report)


def test_holes_edge_clearance_and_keepout(tmp_path):
    data = board_data()
    data["tracks"][0]["a"] = [0.1, 2]
    data["vias"].append({"id": "v2", "net": "A", "at": [5.4, 2], "diameter_mm": 0.6,
                         "drill_mm": 0.3, "layers": ["F.Cu", "B.Cu"]})
    data["keepouts"] = [{"id": "ko", "layers": ["F.Cu"],
                         "shape": {"kind": "rect", "bounds": [8, 1, 9, 3]}}]
    path = tmp_path / "geometry.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path, overrides={"clearance": 0.2})
    found = rules(report)
    assert "DRC-COPPER-EDGE" in found
    assert "DRC-HOLE-HOLE" in found
    assert "DRC-KEEPOUT" in found
    hole = next(item for item in report["findings"] if item["rule"] == "DRC-HOLE-HOLE")
    assert hole["severity"] == "warning"
    assert len({item["id"] for item in report["findings"]}) == len(report["findings"])


def test_clearance_finds_close_pads_and_reports_provenance(tmp_path):
    data = board_data()
    data["pads"][2]["at"] = [10, 2.45]
    data["pads"][2]["shape"] = {"kind": "rect", "bounds": [9.8, 2.25, 10.2, 2.65]}
    path = tmp_path / "clearance.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path, overrides={"clearance": 0.2})
    finding = next(item for item in report["findings"] if item["rule"] == "DRC-CLEARANCE")
    assert finding["measured"] < finding["required"]
    assert finding["constraint"]["provenance"]
    assert finding["constraint"]["value"] == 0.2


def test_project_severity_and_rule_floor_are_respected(tmp_path):
    project = {
        "board": {"design_settings": {
            "rules": {"min_clearance": 0.1, "min_track_width": 0.1},
            "rule_severities": {"clearance": "warning", "hole_to_hole": "ignore"},
        }},
        "net_settings": {"classes": [{"name": "Default", "clearance": 0.2, "track_width": 0.5}]},
    }
    project_path = tmp_path / "board.kicad_pro"
    project_path.write_text(json.dumps(project), encoding="utf-8")
    data = board_data()
    data["tracks"][0]["width_mm"] = 0.2
    data["pads"][2]["at"] = [10, 2.45]
    data["pads"][2]["shape"] = {"kind": "rect", "bounds": [9.8, 2.25, 10.2, 2.65]}
    path = tmp_path / "board.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path)
    # Netclass track width is a routing default, not a minimum-width rule.
    assert "DRC-TRACK-WIDTH" not in rules(report)
    clearance = next(item for item in report["findings"] if item["rule"] == "DRC-CLEARANCE")
    assert clearance["severity"] == "warning"


def test_manufacturer_floor_wins_over_weaker_project_values(tmp_path):
    catalog = manufacturer.builtin_catalog()
    profile, _stackup = manufacturer.select_profile(
        catalog, "fr4-4l-o1-i0.5-standard-color-routed"
    )
    directory = tmp_path / "project"
    directory.mkdir()
    project = {
        "board": {"design_settings": {"rules": {"min_clearance": 0.05, "min_track_width": 0.05}}},
        "net_settings": {"classes": [{"name": "Default", "clearance": 0.05, "track_width": 0.05}]},
    }
    (directory / "board.kicad_pro").write_text(json.dumps(project), encoding="utf-8")
    resolver = constraints.ConstraintResolver(
        directory / "board.kicad_pro", catalog=catalog, profile=profile
    )
    track = resolver.minimum("track_width", layer="F.Cu")
    clearance = resolver.clearance("A", "B", "F.Cu")
    assert track.value == 0.09
    assert track.source == "manufacturer profile"
    assert clearance.value == 0.09
    assert any(item["source"] == "manufacturer profile" for item in clearance.provenance)


def test_builtin_manufacturer_catalog_is_structurally_valid():
    catalog = manufacturer.builtin_catalog()
    result = manufacturer.validate_catalog(catalog)
    assert result["status"] == "pass"
    assert result["profiles"] == 4
    profile, stackup = manufacturer.select_profile(catalog, None)
    assert stackup is None
    assert profile["layers"] in (2, 4, 6)


def test_drc_cli_exit_codes_and_json(tmp_path, capsys):
    from kicad_scene.cli import main

    path = write_board(tmp_path)
    assert main(["drc", str(path), "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["schema"] == "kicad-scene-drc/1"
    assert payload["status"] == "clean"

    data = board_data()
    data["tracks"][0]["width_mm"] = 0.1
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["drc", str(path), "--strict"]) == 1
    captured = capsys.readouterr().out
    assert "DRC-TRACK-WIDTH" in captured

    data["rules"] = {}
    path.write_text(json.dumps(data), encoding="utf-8")
    assert main(["drc", str(path), "--strict"]) == 3


def test_project_severity_cannot_hide_fabrication_violation(tmp_path):
    project = {
        "board": {"design_settings": {
            "rules": {"min_clearance": 0.05, "min_track_width": 0.05,
                      "min_via_diameter": 0.5, "min_via_drill": 0.25,
                      "min_via_annular_width": 0.1, "min_hole_to_hole": 0.25,
                      "min_through_hole_diameter": 0.25,
                      "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.25},
            "rule_severities": {"clearance": "ignore"},
        }},
        "net_settings": {"classes": [{"name": "Default", "clearance": 0.05}]},
    }
    (tmp_path / "board.kicad_pro").write_text(json.dumps(project), encoding="utf-8")
    data = board_data()
    data["pads"][2]["at"] = [10, 2.39]
    data["pads"][2]["shape"] = {"kind": "rect", "bounds": [9.8, 2.19, 10.2, 2.59]}
    path = tmp_path / "board.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    catalog = manufacturer.builtin_catalog()
    profile, _ = manufacturer.select_profile(catalog, "fr4-4l-o1-i0.5-standard-color-routed")
    report = drc.check(path, manufacturer_name="jlcpcb", profile_id=profile["id"])
    fabrication = [item for item in report["findings"] if item["category"] == "fabrication"]
    assert fabrication
    assert any(item.get("suppressed_by_project_severity") for item in fabrication)
    assert any(item["rule"] == "DRC-CLEARANCE" for item in fabrication)


def test_manufacturer_disallow_rule_reports_microvias(tmp_path):
    data = board_data()
    data["layers"] = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    data["vias"][0]["layers"] = ["F.Cu", "In1.Cu"]
    path = tmp_path / "board.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    project = {"board": {"design_settings": {"rules": {
        "min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.5,
        "min_via_drill": 0.25, "min_via_annular_width": 0.1,
        "min_hole_to_hole": 0.25, "min_through_hole_diameter": 0.25,
        "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.25,
    }}}}
    (tmp_path / "board.kicad_pro").write_text(json.dumps(project), encoding="utf-8")
    (tmp_path / "board.kicad_dru").write_text(
        '(rule "no microvia" (constraint disallow micro_via))\n', encoding="utf-8"
    )
    report = drc.check(path)
    assert "DRC-DISALLOW" in rules(report)
    assert "custom disallow" not in " ".join(report["coverage"]["unsupported"])

    through_path = tmp_path / "through.json"
    through_path.write_text(json.dumps(board_data()), encoding="utf-8")
    (tmp_path / "through.kicad_pro").write_text(json.dumps(project), encoding="utf-8")
    (tmp_path / "through.kicad_dru").write_text(
        '(version 1)\n(rule "no microvia" (constraint disallow micro_via))\n', encoding="utf-8"
    )
    assert "DRC-DISALLOW" not in rules(drc.check(through_path))


def test_conditional_via_rule_receives_via_context(tmp_path):
    path = write_board(tmp_path)
    project = {"board": {"design_settings": {"rules": {
        "min_clearance": 0.2, "min_track_width": 0.2, "min_via_diameter": 0.5,
        "min_via_drill": 0.25, "min_via_annular_width": 0.1,
        "min_hole_to_hole": 0.25, "min_through_hole_diameter": 0.25,
        "min_copper_edge_clearance": 0.3, "min_hole_clearance": 0.25,
    }}}}
    (tmp_path / "board.kicad_pro").write_text(json.dumps(project), encoding="utf-8")
    (tmp_path / "board.kicad_dru").write_text(
        '(version 1)\n(rule "large via" (condition "A.Type == \'Via\'") '
        "(constraint via_diameter (min 0.9mm)))\n",
        encoding="utf-8",
    )
    report = drc.check(path)
    assert "DRC-VIA-DIAMETER" in rules(report)


def test_internal_model_parses_pad_size_and_keepouts(tmp_path):
    data = board_data()
    data["keepouts"] = [{"id": "ko", "layers": ["F.Cu"],
                         "shape": {"kind": "rect", "bounds": [4, 4, 6, 6]}}]
    path = tmp_path / "model.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    board = pcb_model.load(path)
    assert board.pads[0].size == (0.5, 0.5)
    keepout = next(zone for zone in board.zones if zone.is_keepout)
    assert keepout.layers == ("F.Cu",)
    assert keepout.keepout["tracks"] == "not_allowed"


def test_keepout_copper_boundary_touch_is_not_intrusion(tmp_path):
    data = board_data(tracks=[], vias=[])
    data['keepouts'] = [{'id':'ko','layers':['F.Cu'],
                         'shape':{'kind':'rect','bounds':[2.25,1.75,3,2.25]}}]
    path=write_board(tmp_path,**data)
    assert 'DRC-KEEPOUT' not in rules(drc.check(path))
    data['keepouts'][0]['shape']['bounds'][0]=2.249
    path=write_board(tmp_path,**data)
    assert 'DRC-KEEPOUT' in rules(drc.check(path))
