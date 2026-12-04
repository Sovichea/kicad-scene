"""Board-level bounded routing orchestration."""
from __future__ import annotations

import pytest
from test_routing_transaction import fixture

from kicad_scene.routing import load_kernel, route_board
from kicad_scene.routing.geometry import digest


def policy(board, *, planes=None):
    return {
        "schema": "pcb-route-policy/1",
        "baseline_digest": digest(board),
        "constraints_fingerprint": None,
        "planes": planes or {},
        "defaults": {
            "active_layers": ["upper", "lower"],
            "width_mm": 0.2,
            "grid_mm": 0.1,
            "max_length_mm": 20,
            "via_diameter_mm": 0.5,
            "via_drill_mm": 0.25,
            "max_vias": 2,
            "max_cells": 10000,
            "margins_mm": [3.0, 9.0],
            "costs": {
                "layer_weights": [1, 1], "via": 30,
                "secondary_via_extra": 12, "bend": 5, "extra_turn": 3,
            },
        },
        "nets": {
            "data": {"active_layers": ["upper", "lower"]},
            "other": {"active_layers": ["upper", "lower"]},
        },
        "priority": ["data"],
        "protected_nets": [],
        "protected_layers": [],
        "max_passes": 2,
    }


def test_board_route_accepts_clean_candidate():
    board = fixture()
    request = policy(board)
    _routed, report = route_board(board, request, load_kernel(prefer="python"))
    assert report["status"] == "accepted"
    assert report["audit"]["joined_links"] == 1
    assert report["tracks"] >= 1
    assert report["provisional_planes"] == []
    assert report["candidate_digest"]


def test_board_route_builds_provisional_plane():
    board = fixture()
    board["keepouts"] = []
    board["pads"].append({
        "id": "P1:pad", "part": "P1", "pin": "1", "at": [206, 303],
        "net": "other", "shape": {"kind": "rect", "bounds": [205.8, 302.8, 206.2, 303.2]},
        "drill_mm": 0, "plated": False, "layers": ["upper"],
    })
    board["parts"].append({
        "id": "P1", "origin": [206, 303], "fixed": True,
        "sheet_instance": "/example",
        "envelope": {"kind": "rect", "bounds": [205.5, 302.5, 206.5, 303.5]},
    })
    request = policy(board, planes={"other": "lower"})
    routed, report = route_board(board, request, load_kernel(prefer="python"))
    assert report["status"] == "accepted", report
    assert report["provisional_planes"]
    region = next(item for item in routed["regions"] if item["net"] == "other")
    assert region["fill_status"] == "provisional"


def test_invalid_pass_budget():
    board = fixture()
    request = policy(board)
    request["max_passes"] = 9
    with pytest.raises(ValueError):
        route_board(board, request, load_kernel(prefer="python"))
