"""Normalize explicit routing policy without embedding design-specific rules."""
from __future__ import annotations

from .geometry import digest
from .lookahead import options as lookahead_options

DEFAULT_COSTS = {
    "layer_weights": [1.0, 1.0, 1.65],
    "via": 28.0,
    "secondary_via_extra": 12.0,
    "bend": 5.0,
    "extra_turn": 3.0,
}


def _constraint_defaults(constraints: dict) -> dict:
    width = constraints.get("track_width_mm") or constraints.get("clearance_mm") or 0.2
    via_diameter = constraints.get("via_diameter_mm") or 0.6
    via_drill = constraints.get("via_drill_mm") or 0.3
    ring = constraints.get("via_ring_mm") or 0.0
    if (via_diameter - via_drill) / 2 < ring - 1e-9:
        via_diameter = via_drill + 2 * ring
    return {
        "active_layers": None,
        "width_mm": width,
        "grid_mm": 0.1,
        "max_length_mm": 100.0,
        "via_diameter_mm": via_diameter,
        "via_drill_mm": via_drill,
        "max_vias": 4,
        "max_cells": 500000,
        "margins_mm": [3.0, 9.0, 100.0],
        "protected_nets": [],
        "protected_layers": [],
        "costs": dict(DEFAULT_COSTS),
    }


def _net_defaults(defaults: dict, net: str, constraints: dict) -> dict:
    result = dict(defaults)
    nominal = (constraints.get("net_nominal") or {}).get(net, {})
    for source, target in (("track_width", "width_mm"), ("via_diameter", "via_diameter_mm"),
                           ("via_drill", "via_drill_mm")):
        if nominal.get(source) is not None:
            result[target] = nominal[source]
    return result


def _validate_layer_width(net: str, settings: dict, constraints: dict) -> None:
    layers = constraints.get("layers") or {}
    for layer in settings["active_layers"]:
        minimum = (layers.get(layer) or {}).get("min_track_width")
        if minimum is not None and settings["width_mm"] < minimum - 1e-9:
            raise ValueError(
                f"routing width {settings['width_mm']} mm for {net} is below "
                f"the effective {layer} minimum {minimum} mm"
            )
    if settings["via_drill_mm"] >= settings["via_diameter_mm"]:
        raise ValueError(f"routing via drill for {net} must be smaller than its diameter")
    via_min = constraints.get("via_diameter_mm")
    drill_min = constraints.get("via_drill_mm")
    ring_min = constraints.get("via_ring_mm")
    if via_min is not None and settings["via_diameter_mm"] < via_min - 1e-9:
        raise ValueError(f"routing via diameter for {net} is below the effective minimum")
    if drill_min is not None and settings["via_drill_mm"] < drill_min - 1e-9:
        raise ValueError(f"routing via drill for {net} is below the effective minimum")
    if ring_min is not None and (
        (settings["via_diameter_mm"] - settings["via_drill_mm"]) / 2 < ring_min - 1e-9
    ):
        raise ValueError(f"routing via annular ring for {net} is below the effective minimum")


def plane_layers(planes):
    """Normalize one or more dedicated plane layers per net."""
    result = {}
    used = set()
    for net, value in planes.items():
        if isinstance(value, dict):
            value = value.get("layers", value.get("layer"))
        if isinstance(value, str):
            value = [value]
        if not isinstance(value,(list,tuple)) or not value or not all(isinstance(x,str) for x in value):
            raise ValueError("invalid independent plane layer selection")
        if len(set(value))!=len(value) or used & set(value):
            raise ValueError("plane layers must be uniquely assigned")
        result[net] = tuple(value)
        used.update(value)
    return result


def normalize_board_intent(board: dict, intent: dict, bundle: dict,
                           constraints: dict) -> dict:
    if intent.get("schema") == "pcb-route-board/1":
        policy = {
            "schema": "pcb-route-policy/1",
            "source": "pcb-route-board/1",
            "baseline_digest": intent.get("baseline_digest"),
            "constraints_fingerprint": intent.get("constraints_fingerprint"),
            "planes": dict(intent.get("planes") or {}),
            "defaults": dict(intent.get("defaults") or {}),
            "nets": dict(intent.get("nets") or {}),
            "priority": list(intent.get("priority") or []),
            "rf_nets": list(intent.get("rf_nets") or intent.get("rfNets") or []),
            "protected_nets": list(intent.get("protected_nets") or []),
            "protected_layers": list(intent.get("protected_layers") or []),
            "max_passes": int(intent.get("max_passes", 4)),
            "plane_escape": dict(intent.get("plane_escape") or {}),
            "groups": list(intent.get("groups") or []),
            "fanout": list(intent.get("fanout") or []),
            "repair_budget": intent.get("repair_budget", 8),
            "lookahead": lookahead_options(intent.get("lookahead")),
        }
    else:
        raise ValueError(
            "unsupported routing intent schema; use pcb-route-board/1 "
            "(regenerate routing-intent.json for the compact radio)"
        )
    if policy["baseline_digest"] is not None and policy["baseline_digest"] != digest(board):
        raise ValueError("routing intent baseline digest is stale")
    policy["baseline_digest"] = digest(board)
    recorded = board.get("constraints_fingerprint")
    expected = bundle.get("fingerprint")
    intent_fingerprint = policy["constraints_fingerprint"]
    if recorded is not None and recorded != expected:
        raise ValueError("board constraints fingerprint is stale")
    if intent_fingerprint is not None and intent_fingerprint != expected:
        raise ValueError("routing intent constraints fingerprint is stale")
    policy["constraints_fingerprint"] = expected
    physical_planes = plane_layers(policy["planes"])
    occupied_layers = {layer for layers in physical_planes.values() for layer in layers}
    defaults = _merge_defaults(_constraint_defaults(constraints), policy["defaults"] or {})
    if defaults["active_layers"] is None:
        defaults["active_layers"] = [
            layer for layer in board["layers"]
            if layer not in occupied_layers
        ] or [board["layers"][0], board["layers"][-1]]
    policy["defaults"] = defaults
    nets = {}
    for net in board["nets"]:
        settings = _merge_defaults(_net_defaults(defaults, net, constraints), (policy["nets"] or {}).get(net, {}))
        _validate_layer_width(net, settings, constraints)
        nets[net] = settings
    policy["nets"] = nets
    if not set(policy["priority"]) <= set(board["nets"]):
        raise ValueError("routing priority contains an unknown net")
    if not set(policy["planes"]) <= set(board["nets"]):
        raise ValueError("routing planes contain an unknown net")
    if not occupied_layers <= set(board["layers"]):
        raise ValueError("routing plane layer is unknown")
    if not set(policy["protected_nets"]) <= set(board["nets"]):
        raise ValueError("protected net is unknown")
    if not set(policy["protected_layers"]) <= set(board["layers"]):
        raise ValueError("protected layer is unknown")
    if "reserve_power_regions" in intent:
        from .power_reservation import region_ids
        policy["reserve_power_regions"] = region_ids(intent["reserve_power_regions"])

    return policy


def _merge_defaults(defaults: dict, values: dict) -> dict:
    result = dict(defaults)
    result.update(values or {})
    if "costs" in values:
        costs = dict(DEFAULT_COSTS)
        costs.update(values["costs"] or {})
        result["costs"] = costs
    result["active_layers"] = list(result.get("active_layers") or [])
    return result


def normalize_branch_intent(board: dict, intent: dict, bundle: dict,
                            constraints: dict) -> dict:
    result = dict(intent)
    if result.get("schema") not in ("pcb-route-intent/1", "pcb-route-branch/1"):
        raise ValueError("unsupported branch intent schema")
    if not result.get("active_layers"):
        result["active_layers"] = [
            layer for layer in board["layers"]
            if layer not in set(result.get("protected_layers") or [])
        ] or [board["layers"][0], board["layers"][-1]]
    result["baseline_digest"] = result.get("baseline_digest") or digest(board)
    recorded = board.get("constraints_fingerprint")
    expected = bundle.get("fingerprint")
    if recorded is not None and recorded != expected:
        raise ValueError("board constraints fingerprint is stale")
    if result.get("constraints_fingerprint") not in (None, expected):
        raise ValueError("branch intent constraints fingerprint is stale")
    result["constraints_fingerprint"] = expected
    defaults = _constraint_defaults(constraints)
    defaults["active_layers"] = result["active_layers"]
    settings = _merge_defaults(_net_defaults(defaults, result.get("net", ""), constraints), result)
    if "layer_weights" not in (result.get("costs") or {}):
        # Default routing costs describe the actual active slots, not a fixed
        # three-slot board. An explicitly supplied vector remains strict and
        # is validated by the transaction rather than truncated here.
        settings["costs"] = {
            **settings["costs"],
            "layer_weights": DEFAULT_COSTS["layer_weights"][:len(settings["active_layers"])],
        }
    _validate_layer_width(result.get("net", ""), settings, constraints)
    result.update({key: settings[key] for key in (
        "width_mm", "grid_mm", "max_length_mm", "via_diameter_mm",
        "via_drill_mm", "max_vias", "max_cells", "costs",
        "protected_nets", "protected_layers",
    )})
    return result
