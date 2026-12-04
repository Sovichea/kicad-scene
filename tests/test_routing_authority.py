"""Routing search results must agree with the production PCB model and DRC."""
from __future__ import annotations

import json

from test_routing_transaction import fixture, intent

from kicad_scene import drc, pcb_connectivity, pcb_model
from kicad_scene.routing import audit, load_kernel, route_two_terminal


def test_accepted_candidate_matches_production_connectivity(tmp_path):
    board = fixture()
    candidate, report = route_two_terminal(
        board, intent(board), load_kernel(prefer="python")
    )
    assert report["status"] == "accepted"
    path = tmp_path / "candidate.json"
    path.write_text(json.dumps(candidate), encoding="utf-8")
    model = pcb_model.load(path)
    connectivity = pcb_connectivity.analyze(model)
    assert connectivity.shorts == []
    assert all(not result.missing for result in connectivity.nets.values())
    routed_audit = audit(candidate)
    assert routed_audit["joined_links"] == routed_audit["required_links"]
    assert routed_audit["findings"] == []


def test_authoritative_drc_accepts_the_routed_fixture(tmp_path):
    board = fixture()
    candidate, report = route_two_terminal(
        board, intent(board), load_kernel(prefer="python")
    )
    assert report["status"] == "accepted"
    path = tmp_path / "candidate.json"
    path.write_text(json.dumps(candidate), encoding="utf-8")
    result = drc.check(path)
    assert result["summary"]["open_nets"] == 0
    assert result["summary"]["shorts"] == 0
    assert result["findings"] == []
