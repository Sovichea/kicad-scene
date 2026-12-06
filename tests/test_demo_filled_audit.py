"""Completed demo audits must inspect conducting copper, not zone outlines."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest

from kicad_scene.routing import audit
from test_routing_transaction import fixture, rect

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from build_demo import filled_audit_model


def filled_board():
    board = fixture()
    board["keepouts"] = []
    board["tracks"] = [{
        "id": "other-track", "net": "other", "layer": "upper",
        "a": [205, 301], "b": [205, 305], "width_mm": 0.2,
    }]
    board["regions"] = [{
        "id": "zone", "net": "data", "layer": "upper",
        "shape": rect([200.5, 301, 209.5, 305]),
        "fill_status": "generated", "fills": [
            {"layer": "upper", "shape": rect([200.5, 301, 204.5, 305])},
            {"layer": "upper", "shape": rect([205.5, 301, 209.5, 305])},
        ],
    }]
    return board


def test_filled_audit_distinguishes_islands_from_outline():
    board = filled_board()
    original = deepcopy(board)
    direct = audit(board)
    assert direct["findings"] == []
    assert direct["joined_links"] == 0
    provisional = deepcopy(board)
    provisional["regions"][0]["fill_status"] = "provisional"
    provisional["regions"][0].pop("fills")
    assert any(row[0] == "short" for row in audit(provisional)["findings"])
    filled = filled_audit_model(board)
    report = audit(filled)
    assert report["findings"] == []
    assert report["joined_links"] == 0
    assert report["required_links"] == 1
    assert board == original
    assert [r["id"] for r in filled["regions"]] == ["zone:0", "zone:1"]


@pytest.mark.parametrize("failure", ["provisional", "empty", "layer"])
def test_filled_audit_rejects_missing_or_invalid_fills(failure):
    board = filled_board()
    zone = board["regions"][0]
    if failure == "provisional":
        zone["fill_status"] = "provisional"
    elif failure == "empty":
        zone["fills"] = []
    else:
        zone["fills"][0]["layer"] = "lower"
    with pytest.raises(ValueError, match="fill"):
        filled_audit_model(board)
