"""Adapter from kicad-scene constraint bundles to routing fixtures."""
from __future__ import annotations


def for_geometry(bundle: dict, layer_map: dict | None = None) -> dict:
    authoring = bundle.get("authoring", {})
    layers = {}
    for name, values in authoring.get("layers", {}).items():
        target = (layer_map or {}).get(name, name)
        layers[target] = {
            "min_track_width": values.get("min_track_width"),
            "clearance": values.get("clearance"),
            "min_edge_clearance": values.get("min_edge_clearance"),
        }
    nets = {
        net: values.get("clearance")
        for net, values in authoring.get("nets", {}).items()
        if values.get("clearance") is not None
    }
    clearances = [value["clearance"] for value in layers.values()
                  if value.get("clearance") is not None]
    edges = [value["min_edge_clearance"] for value in layers.values()
             if value.get("min_edge_clearance") is not None]
    via = authoring.get("via", {})
    return {
        "schema": "kicad-scene-routing-constraints/1",
        "layers": layers,
        "net_clearance_mm": nets,
        "clearance_mm": max(clearances, default=0.0),
        "track_width_mm": max((value["min_track_width"] for value in layers.values()
                                if value.get("min_track_width") is not None), default=0.0),
        "edge_clearance_mm": max(edges, default=0.0),
        "hole_clearance_mm": authoring.get("min_hole_clearance") or 0.0,
        "via_diameter_mm": via.get("min_diameter"),
        "via_drill_mm": via.get("min_drill"),
        "via_ring_mm": via.get("min_ring"),
        "compatibility": bundle.get("compatibility"),
    }


def apply(board: dict, bundle: dict, layer_map: dict | None = None) -> dict:
    target = dict(board)
    target["constraints"] = for_geometry(bundle, layer_map)
    return target
