"""Production routing transaction regressions."""
from __future__ import annotations

import pytest

from kicad_scene.routing import (
    audit,
    digest,
    load_kernel,
    route_two_terminal,
    validate_geometry,
)


def rect(bounds):
    return {"kind": "rect", "bounds": bounds}


def fixture():
    layers = ["upper", "lower"]
    parts = []
    pads = []
    for index, (x, y) in enumerate([(201, 303), (209, 303)]):
        ref = f"X{index}"
        parts.append({
            "id": ref, "origin": [x, y], "fixed": True,
            "sheet_instance": "/example",
            "envelope": rect([x - 0.4, y - 0.4, x + 0.4, y + 0.4]),
        })
        pads.append({
            "id": ref + ":pad", "part": ref, "pin": "A", "at": [x, y],
            "net": "data", "shape": rect([x - 0.3, y - 0.3, x + 0.3, y + 0.3]),
            "drill_mm": 0, "plated": False, "layers": ["upper"],
        })
    return {
        "schema": "pcb-geometry/1",
        "units": "mm",
        "source_revision": "constructed-test-fixture",
        "outline": rect([200, 300, 210, 306]),
        "layers": layers,
        "nets": ["data", "other"],
        "rules": {
            "clearance_mm": 0.15,
            "hole_clearance_mm": 0.25,
            "edge_clearance_mm": 0.2,
            "net_clearance_mm": {},
        },
        "keepouts": [{
            "id": "barrier", "layers": ["upper"],
            "shape": rect([204.8, 300, 205.2, 306]),
        }],
        "parts": parts,
        "pads": pads,
        "tracks": [],
        "vias": [],
        "regions": [],
    }


def intent(board):
    return {
        "schema": "pcb-route-intent/1",
        "baseline_digest": digest(board),
        "net": "data",
        "terminals": ["X0:pad", "X1:pad"],
        "active_layers": ["upper", "lower"],
        "protected_layers": [],
        "protected_nets": ["other"],
        "width_mm": 0.2,
        "grid_mm": 0.1,
        "max_length_mm": 20,
        "via_diameter_mm": 0.5,
        "via_drill_mm": 0.25,
        "max_vias": 2,
        "max_cells": 10000,
        "region_mm": [200, 300, 210, 306],
        "costs": {
            "layer_weights": [1, 1], "via": 30,
            "secondary_via_extra": 12, "bend": 5, "extra_turn": 3,
        },
    }


@pytest.fixture(scope="module")
def kernel():
    return load_kernel(prefer="python")


def test_generic_route(kernel):
    board = fixture()
    before = digest(board)
    candidate, report = route_two_terminal(board, intent(board), kernel)
    assert report["status"] == "accepted"
    assert len(candidate["vias"]) == 2
    assert audit(candidate)["joined_links"] == 1
    assert audit(candidate)["findings"] == []
    assert digest(board) == before
    assert candidate["parts"] == board["parts"]
    assert candidate["regions"] == board["regions"]


def test_budget_rollback(kernel):
    board = fixture()
    request = intent(board)
    request["max_vias"] = 0
    candidate, report = route_two_terminal(board, request, kernel)
    assert report["status"] == "blocked"
    assert candidate == board


def test_stale_intent(kernel):
    board = fixture()
    request = intent(board)
    board["rules"]["clearance_mm"] = 0.16
    with pytest.raises(ValueError):
        route_two_terminal(board, request, kernel)


def test_protected_net(kernel):
    board = fixture()
    request = intent(board)
    request["protected_nets"] = ["data"]
    with pytest.raises(ValueError):
        route_two_terminal(board, request, kernel)


def test_invalid_terminal(kernel):
    board = fixture()
    request = intent(board)
    request["terminals"] = ["X0:pad", "X0:pad"]
    with pytest.raises(ValueError):
        route_two_terminal(board, request, kernel)


def test_existing_region_blocks_route(kernel):
    board = fixture()
    board["regions"] = [{
        "id": "fixed-plane", "net": "other", "layer": "lower",
        "shape": rect([200, 300, 210, 306]),
    }]
    candidate, report = route_two_terminal(board, intent(board), kernel)
    assert report["status"] == "blocked"
    assert candidate == board


def test_arbitrary_layer_count_audit():
    board = fixture()
    board["layers"] = ["upper", "innerA", "innerB", "lower"]
    assert audit(board)["required_links"] == 1


def test_cross_net_short():
    board = fixture()
    board["tracks"] = [{
        "id": "bad", "net": "other", "layer": "upper",
        "a": [201, 303], "b": [202, 303], "width_mm": 0.2,
    }]
    assert any(item[0] == "short" for item in audit(board)["findings"])


def test_invalid_identity_and_number():
    board = fixture()
    board["pads"][1]["id"] = board["pads"][0]["id"]
    with pytest.raises(ValueError):
        validate_geometry(board)
    board = fixture()
    board["pads"][0]["drill_mm"] = float("nan")
    with pytest.raises(ValueError):
        validate_geometry(board)


def test_resolved_constraints_gate_route(kernel):
    board = fixture()
    board["constraints"] = {
        "layers": {
            "upper": {"min_track_width": 0.3},
            "lower": {"min_track_width": 0.3},
        },
        "via_diameter_mm": 0.6,
        "via_drill_mm": 0.25,
        "via_ring_mm": 0.1,
    }
    with pytest.raises(ValueError):
        route_two_terminal(board, intent(board), kernel)


def test_layer_specific_keepout():
    board = fixture()
    board["tracks"] = [{
        "id": "t", "net": "data", "layer": "lower",
        "a": [204, 303], "b": [206, 303], "width_mm": 0.2,
    }]
    assert audit(board)["findings"] == []
    board["tracks"][0]["layer"] = "upper"
    assert audit(board)["findings"]


def test_preserve_prior_branch(kernel):
    board = fixture()
    board["keepouts"] = []
    board["parts"].append({
        "id": "X2", "origin": [209, 305], "fixed": True,
        "sheet_instance": "/example", "envelope": rect([208.6, 304.6, 209.4, 305.4]),
    })
    board["pads"].append({
        "id": "X2:pad", "part": "X2", "pin": "A", "at": [209, 305],
        "net": "data", "shape": rect([208.7, 304.7, 209.3, 305.3]),
        "drill_mm": 0, "plated": False, "layers": ["upper"],
    })
    request = intent(board)
    request["schema"] = "pcb-route-branch/1"
    first, report = route_two_terminal(board, request, kernel)
    assert report["status"] == "accepted"
    assert audit(first)["joined_links"] == 1
    second_request = {
        **request,
        "baseline_digest": digest(first),
        "terminals": ["X1:pad", "X2:pad"],
    }
    second, report = route_two_terminal(first, second_request, kernel)
    assert report["status"] == "accepted"
    assert audit(second)["joined_links"] == 2
    assert second["tracks"][:len(first["tracks"])] == first["tracks"]


def test_strict_pad_edge():
    board = fixture()
    board["rules"]["strict_pad_checks"] = True
    board["pads"][0]["shape"] = rect([199.9, 302.7, 201.3, 303.3])
    assert any(item[0] == "edge_or_keepout" for item in audit(board)["findings"])


def test_plane_cutouts():
    from shapely.geometry import Point

    from kicad_scene.routing import build_plane
    from kicad_scene.routing.geometry import shape

    board = fixture()
    board["rules"]["strict_pad_checks"] = True
    board["pads"][0].update(net=None, drill_mm=0.4, plated=False)
    build_plane(board, "other", "upper")
    assert board["regions"]
    for region in board["regions"]:
        assert not shape(region["shape"]).intersects(shape(board["keepouts"][0]["shape"]))
        assert shape(region["shape"]).distance(Point(201, 303).buffer(0.2)) >= 0.25
    assert audit(board)["findings"] == []


def test_nonplated_hole_clearance():
    board = fixture()
    board["keepouts"] = []
    board["rules"]["strict_pad_checks"] = True
    board["pads"][0].update(net=None, drill_mm=0.4, plated=False)
    board["tracks"] = [{
        "id": "near", "net": "other", "layer": "lower",
        "a": [201.3, 303], "b": [202, 303], "width_mm": 0.1,
    }]
    assert any(item[0] == "hole_copper" for item in audit(board)["findings"])


def test_same_net_via_drill_land_policy(kernel):
    board = fixture()
    board["rules"]["smd_drill_clearance_mm"] = 0.08
    board["vias"] = [{"id": "bad-via", "net": "data", "at": [201,303],
                      "diameter_mm": 0.5, "drill_mm": 0.25,
                      "layers": board["layers"]}]
    assert ["via_smd_drill_clearance", "bad-via", "X0:pad"] in audit(board)["findings"]
    board["vias"] = []
    routed, report = route_two_terminal(board, intent(board), kernel)
    assert report["status"] == "accepted"
    assert not audit(routed)["findings"]


def test_audit_preserves_constraints_after_cross_net_comparison():
    board = fixture()
    # STRtree returns the adjacent different-net land; its clearance must
    # not overwrite the constraint dictionary used by the hole checks.
    board["pads"][1]["net"] = "other"
    board["pads"][1]["at"] = [201.75, 303]
    board["pads"][1]["shape"] = rect([201.45, 302.7, 202.05, 303.3])
    board["parts"][1]["origin"] = [201.75, 303]
    board["parts"][1]["envelope"] = rect([201.45, 302.7, 202.05, 303.3])
    board["parts"][0]["envelope"] = rect([200.7, 302.7, 201.3, 303.3])
    board["constraints"] = {"clearance_mm": 0.15, "hole_to_hole_mm": 0.45}
    result = audit(board)
    assert result["findings"] == []
    assert result["baseline_pad_findings"] == []


def test_branch_explicit_connected_via_access(kernel):
    board=fixture()
    board['tracks']=[dict(id='escape',net='data',layer='upper',a=[201,303],b=[201.8,303],width_mm=.2)]
    board['vias']=[dict(id='escape-via',net='data',at=[201.8,303],diameter_mm=.5,drill_mm=.25,layers=board['layers'])]
    request=intent(board)
    request.update(schema='pcb-route-branch/1',access_vias={'X0:pad':'escape-via'},max_vias=1)
    candidate,report=route_two_terminal(board,request,kernel)
    assert report['status']=='accepted',report
    assert len(candidate['vias'])==2
    assert audit(candidate)['joined_links']==1
    request['access_vias']={'X1:pad':'escape-via'}
    with pytest.raises(ValueError,match='not physically attached'):
        route_two_terminal(board,request,kernel)
