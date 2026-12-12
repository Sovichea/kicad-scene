"""Adapter from the single authoritative constraint bundle to routing search."""
from __future__ import annotations

import copy


class StaleRoutingConstraints(ValueError):
    pass


def from_bundle(bundle: dict) -> dict:
    routing = bundle.get("routing")
    if not isinstance(routing, dict):
        raise ValueError("constraint bundle has no routing section")
    if routing.get("fingerprint") != bundle.get("fingerprint"):
        raise StaleRoutingConstraints("routing constraints do not match the bundle fingerprint")
    layers = {}
    for layer, values in (routing.get("layers") or {}).items():
        layers[layer] = {
            "min_track_width": values.get("min_track_width"),
            "clearance": values.get("clearance"),
            "min_edge_clearance": values.get("min_edge_clearance"),
        }
    nets = {
        net: values.get("clearance")
        for net, values in (routing.get("nets") or {}).items()
        if values.get("clearance") is not None
    }
    return {
        "schema": "kicad-scene-routing-constraints/1",
        "fingerprint": bundle["fingerprint"],
        "layers": layers,
        "net_clearance_mm": nets,
        "net_min_track_width_mm": {net: values["track_width"]
                                   for net, values in (routing.get("nets") or {}).items()
                                   if values.get("track_width") is not None},
        "net_nominal": {net: copy.deepcopy(values.get("nominal", {}))
                        for net, values in (routing.get("nets") or {}).items()},
        "clearance_mm": routing.get("clearance_mm") or 0.0,
        "track_width_mm": routing.get("track_width_mm"),
        "edge_clearance_mm": routing.get("edge_clearance_mm") or 0.0,
        "hole_clearance_mm": routing.get("hole_clearance_mm") or 0.0,
        "hole_to_hole_mm": routing.get("hole_to_hole_mm"),
        "via_diameter_mm": (routing.get("via") or {}).get("min_diameter"),
        "via_drill_mm": (routing.get("via") or {}).get("min_drill"),
        "via_ring_mm": (routing.get("via") or {}).get("min_ring"),
        "mask_to_copper_mm": (bundle.get("rules", {}).get("mask_to_copper") or {}).get("value"),
        "conditional": bool(routing.get("conditional")),
        "unsupported": list(routing.get("unsupported") or []),
        "profile": bundle.get("profile"),
        "dataset_version": bundle.get("dataset_version"),
        "stackup": bundle.get("stackup"),
    }


def apply(board: dict, bundle: dict) -> dict:
    target = copy.deepcopy(board)
    constraints = from_bundle(bundle)
    target["constraints"] = constraints
    target["constraints_fingerprint"] = bundle["fingerprint"]
    return target


def validate(board: dict, bundle: dict) -> dict:
    recorded = board.get("constraints_fingerprint")
    if recorded is not None and recorded != bundle.get("fingerprint"):
        raise StaleRoutingConstraints(
            "board was authored with a different constraint fingerprint"
        )
    current = board.get("constraints") or {}
    if recorded is not None and current.get("fingerprint") not in (None, recorded):
        raise StaleRoutingConstraints("board constraint payload does not match its fingerprint")
    return from_bundle(bundle)
