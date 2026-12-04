"""Authoring candidates must use the same effective constraints as DRC."""
import json

from kicad_scene import (
    authoring_constraints, constraint_bundle, constraints, drc, manufacturer,
    pcb_model,
)
from test_drc import board_data, write_board


def resolver(tmp_path, *, profile_id="fr4-4l-o1-i0.5-standard-color-routed", rules=None):
    catalog = manufacturer.builtin_catalog()
    profile, stackup = manufacturer.select_profile(catalog, profile_id)
    path = tmp_path / "board.json"
    path.write_text(json.dumps(board_data()), encoding="utf-8")
    return constraints.ConstraintResolver(
        path, catalog=catalog, profile=profile, stackup=stackup,
        board_rules=rules or {},
    )


def test_profile_changes_authoring_track_width(tmp_path):
    loose = resolver(tmp_path)
    strict = resolver(tmp_path, profile_id="fr4-2l-o2-standard-any-routed")
    accepted = authoring_constraints.check_track(
        pcb_model.load(tmp_path / "board.json"), loose,
        net="A", layer="F.Cu", width=0.12, start=(2, 2), end=(10, 2),
    )
    rejected = authoring_constraints.check_track(
        pcb_model.load(tmp_path / "board.json"), strict,
        net="A", layer="F.Cu", width=0.12, start=(2, 2), end=(10, 2),
    )
    assert accepted["status"] == "accepted", accepted
    assert rejected["status"] == "rejected", rejected
    assert any(reason["rule"] == "track-width" for reason in rejected["reasons"])


def test_project_stronger_rule_cannot_be_weakened(tmp_path):
    project = {
        "board": {"design_settings": {"rules": {
            "min_track_width": 0.3, "min_clearance": 0.2,
            "min_through_hole_diameter": 0.25,
        }}},
        "net_settings": {"classes": [{"name": "Default", "clearance": 0.2}]},
    }
    path = tmp_path / "board.kicad_pro"
    path.write_text(json.dumps(project), encoding="utf-8")
    catalog = manufacturer.builtin_catalog()
    profile, _ = manufacturer.select_profile(catalog, "fr4-4l-o1-i0.5-standard-color-routed")
    board = pcb_model.load(write_board(tmp_path))
    res = constraints.ConstraintResolver(
        path, catalog=catalog, profile=profile, board_rules=board.rules
    )
    result = authoring_constraints.check_track(
        board, res, net="A", layer="F.Cu", width=0.2, start=(2, 2), end=(10, 2)
    )
    assert result["status"] == "rejected"
    required = next(reason for reason in result["reasons"] if reason["rule"] == "track-width")
    assert required["required"] == 0.3
    assert required["constraint"]["source"] == "project board rules"


def test_candidate_and_drc_reject_the_same_short(tmp_path):
    path = write_board(tmp_path)
    board = pcb_model.load(path)
    res = constraints.ConstraintResolver(path, board_rules=board.rules)
    result = authoring_constraints.check_track(
        board, res, net="A", layer="F.Cu", width=0.2, start=(9, 10), end=(11, 10)
    )
    assert result["status"] == "rejected"
    data = board_data()
    data["tracks"].append({"id": "bad", "net": "A", "layer": "F.Cu",
                           "a": [9, 10], "b": [11, 10], "width_mm": 0.2})
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path, overrides={"clearance": 0.2})
    assert report["findings"]
    assert {"DRC-SHORT", "DRC-CLEARANCE"} & {item["rule"] for item in report["findings"]}


def test_via_candidate_obeys_profile_and_hole_spacing(tmp_path):
    board = pcb_model.load(write_board(tmp_path))
    res = resolver(tmp_path)
    good = authoring_constraints.check_via(
        board, res, net="A", at=(15, 15), diameter=0.6, drill=0.3
    )
    bad = authoring_constraints.check_via(
        board, res, net="A", at=(15, 15), diameter=0.4, drill=0.3
    )
    assert good["status"] == "accepted", good
    assert bad["status"] == "rejected"
    assert any(reason["rule"] == "via_diameter" for reason in bad["reasons"])


def test_constraint_bundle_fingerprint_detects_profile_change(tmp_path):
    board = pcb_model.load(write_board(tmp_path))
    loose = resolver(tmp_path)
    strict = resolver(tmp_path, profile_id="fr4-2l-o2-standard-any-routed")
    first = constraint_bundle.build(board, loose)
    second = constraint_bundle.build(board, loose)
    changed = constraint_bundle.build(board, strict)
    assert first["fingerprint"] == second["fingerprint"]
    assert first["fingerprint"] != changed["fingerprint"]
    assert constraint_bundle.freshness(first, board, loose)["status"] == "fresh"
    assert constraint_bundle.freshness(first, board, strict)["status"] == "stale"


def test_stale_authoring_fingerprint_makes_drc_incomplete(tmp_path):
    data = board_data(constraints_fingerprint="0" * 64)
    path = tmp_path / "stale.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    report = drc.check(path)
    assert report["status"] == "incomplete"
    assert report["constraints_freshness"]["status"] == "stale"
    assert any("fingerprint is stale" in item for item in report["coverage"]["unsupported"])


def test_incompatible_profile_layer_count_is_explicit(tmp_path):
    board = pcb_model.load(write_board(tmp_path))
    catalog = manufacturer.builtin_catalog()
    profile, _ = manufacturer.select_profile(catalog, "fr4-6l-o1-i0.5-standard-color-routed")
    result = manufacturer.board_compatibility(profile, None, board, {})
    assert result["status"] == "fail"
    assert result["errors"]
