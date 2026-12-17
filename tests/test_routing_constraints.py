"""Routing constraint integration and freshness."""
from __future__ import annotations

import pytest
from test_routing_transaction import fixture, intent

from kicad_scene.routing import (
    StaleRoutingConstraints,
    apply,
    from_bundle,
    normalize_branch_intent,
)
from kicad_scene.routing.constraints import validate


def bundle(fingerprint="routing-test"):
    return {
        "schema": "kicad-scene-constraint-bundle/1",
        "fingerprint": fingerprint,
        "profile": "test-profile",
        "dataset_version": "test",
        "stackup": None,
        "routing": {
            "schema": "kicad-scene-routing-constraints/1",
            "fingerprint": fingerprint,
            "layers": {
                "upper": {
                    "min_track_width": 0.15,
                    "clearance": 0.15,
                    "min_edge_clearance": 0.2,
                },
                "lower": {
                    "min_track_width": 0.15,
                    "clearance": 0.15,
                    "min_edge_clearance": 0.2,
                },
            },
            "nets": {"data": {"clearance": 0.15}},
            "via": {"min_diameter": 0.5, "min_drill": 0.25, "min_ring": 0.1},
            "track_width_mm": 0.15,
            "clearance_mm": 0.15,
            "edge_clearance_mm": 0.2,
            "hole_clearance_mm": 0.25,
            "hole_to_hole_mm": 0.2,
            "conditional": True,
            "unsupported": ["conditional clearance uses conservative maximum"],
        },
    }


def test_bundle_applies_fingerprint_and_values():
    board = apply(fixture(), bundle())
    constraints = from_bundle(bundle())
    assert board["constraints_fingerprint"] == "routing-test"
    assert constraints["layers"]["upper"]["min_track_width"] == 0.15
    assert constraints["via_diameter_mm"] == 0.5
    assert constraints["conditional"] is True
    assert constraints["unsupported"]


def test_stale_bundle_is_rejected():
    board = apply(fixture(), bundle())
    with pytest.raises(StaleRoutingConstraints):
        validate(board, bundle("different"))


def test_branch_intent_uses_effective_width_and_via():
    board = apply(fixture(), bundle())
    request = intent(board)
    request["constraints_fingerprint"] = "routing-test"
    normalized = normalize_branch_intent(board, request, bundle(), board["constraints"])
    assert normalized["width_mm"] == 0.2
    assert normalized["constraints_fingerprint"] == "routing-test"


def test_narrower_than_effective_minimum_is_rejected():
    board = apply(fixture(), bundle())
    request = intent(board)
    request["width_mm"] = 0.1
    request["constraints_fingerprint"] = "routing-test"
    with pytest.raises(ValueError, match="below"):
        normalize_branch_intent(board, request, bundle(), board["constraints"])


def test_mismatched_intent_fingerprint_is_rejected():
    board = apply(fixture(), bundle())
    request = intent(board)
    request["constraints_fingerprint"] = "other"
    with pytest.raises(ValueError, match="stale"):
        normalize_branch_intent(board, request, bundle(), board["constraints"])


def test_constraint_bundle_build_exposes_routing_section(tmp_path):
    from test_drc import write_board

    from kicad_scene import constraint_bundle

    path = write_board(tmp_path)
    _board, value = constraint_bundle.load_context(path)
    assert value["routing"]["fingerprint"] == value["fingerprint"]
    assert value["routing"]["layers"]
    assert value["routing"]["schema"] == "kicad-scene-routing-constraints/1"


def test_context_free_manufacturer_projection_keeps_conservative_minima(tmp_path):
    from kicad_scene import constraint_bundle, constraints, manufacturer, pcb_model
    from test_drc import write_board

    path = write_board(tmp_path)
    board = pcb_model.load(path)
    profile = {'id': 'condition-test', 'rules': [
        {'kind': 'clearance', 'min': .15, 'name': 'general'},
        {'kind': 'clearance', 'min': .3, 'name': 'pad-pair', 'layer': 'outer',
         'condition': "A.Type == 'Pad' && B.Type == 'Pad'"},
        {'kind': 'clearance', 'min': .1, 'name': 'track-pair', 'layer': 'outer',
         'condition': "A.Type == 'Track' && B.Type == 'Track'"},
    ]}
    resolver = constraints.ConstraintResolver(profile=profile, board_rules=board.rules)
    value = constraint_bundle.build(board, resolver)
    assert value['routing']['conditional']
    assert not value['unsupported']
    assert value['routing']['layers']['F.Cu']['clearance'] == .3
    assert resolver.minimum('clearance', layer='F.Cu', context={'A.Type':'Pad','B.Type':'Pad'}).value == .3
    assert resolver.minimum('clearance', layer='F.Cu', context={'A.Type':'Track','B.Type':'Track'}).value < .3
    profile['rules'].append({'kind':'clearance','min':.4,'condition':"A.Unknown == 'X'"})
    resolver = constraints.ConstraintResolver(profile=profile, board_rules=board.rules)
    value = constraint_bundle.build(board, resolver)
    assert any('A.Unknown' in problem for problem in value['unsupported'])
    assert manufacturer.Condition("A.Type == 'Pad' @").fields() is None
    assert manufacturer.Condition("A.Type == 'Pad' &&").fields() is None


def test_branch_cost_defaults_use_the_actual_active_layer_count():
    from kicad_scene.routing.transaction import prepare

    board = apply(fixture(), bundle())
    for active in (["upper"], ["upper", "lower"]):
        request = {**intent(board), "active_layers": active, "costs": {"bend": 12}}
        normalized = normalize_branch_intent(board, request, bundle(), board["constraints"])
        assert normalized["costs"]["layer_weights"] == [1.0] * len(active)
        assert normalized["costs"]["bend"] == 12
        prepare(board, normalized)


def test_explicit_invalid_branch_layer_weights_are_not_silently_trimmed():
    from kicad_scene.routing.transaction import prepare

    board = apply(fixture(), bundle())
    request = {**intent(board), "active_layers": ["upper", "lower"],
               "costs": {"layer_weights": [1.0, 1.0, 1.65]}}
    normalized = normalize_branch_intent(board, request, bundle(), board["constraints"])
    assert normalized["costs"]["layer_weights"] == request["costs"]["layer_weights"]
    with pytest.raises(ValueError, match="kernel requires"):
        prepare(board, normalized)
