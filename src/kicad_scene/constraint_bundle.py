"""Resolved constraint bundle shared by authoring, routing and DRC.

The bundle is a compact, versioned projection of :class:`ConstraintResolver`.
It is intentionally smaller than full board geometry so JavaScript authoring
and routing candidates can consume the same values as final verification.
"""
from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path

from . import constraints, manufacturer, pcb_model

SCHEMA = "kicad-scene-constraint-bundle/1"


def fingerprint(board: pcb_model.Board, resolver: constraints.ConstraintResolver) -> str:
    """Stable identity of the inputs that produced the resolved rules."""
    payload = {
        "manufacturer": resolver.catalog.get("manufacturer") if resolver.catalog else None,
        "profile": resolver.profile.get("id") if resolver.profile else None,
        "dataset_version": (
            resolver.profile.get("dataset_version") if resolver.profile else None
        ),
        "stackup": resolver.stackup.get("id") if resolver.stackup else None,
        "layers": list(board.copper_layers),
        "nets": list(board.nets),
        "rules": board.rules,
        "constraints": [
            [
                str(rule.get("kind", "")), str(rule.get("name", "")),
                rule.get("min"), rule.get("max"), str(rule.get("layer", "")),
                str(rule.get("condition", "")), str(rule.get("source", "")),
                str(rule.get("origin", "")), str(rule.get("dataset_version", "")),
            ]
            for rule in sorted(
                resolver.rules,
                key=lambda item: (
                    str(item.get("kind", "")), str(item.get("name", "")),
                    str(item.get("layer", "")), str(item.get("condition", "")),
                    str(item.get("min")), str(item.get("max")),
                ),
            )
        ],
        "netclasses": {
            net: list(resolver.netclass_for(net)) for net in board.nets
        },
    }
    memberships = {net: list(resolver.netclass_members(net)) for net in board.nets}
    if any(memberships.values()):
        payload["class_memberships"] = memberships
    # Native setup rules alone omit the .kicad_pro board minima. Include
    # them when distinct, while retaining existing JSON-only fingerprints.
    if resolver.board_rules != board.rules:
        payload["resolved_board_rules"] = resolver.board_rules
    assertions = [(rule.get("name", ""), rule["assertion"]) for rule in resolver.rules
                  if rule.get("assertion")]
    if assertions:
        payload["assertions"] = sorted(assertions)
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def _effective(resolver, kind: str, **kwargs):
    value = resolver.minimum(kind, conservative=True, **kwargs)
    return value.to_dict() if value is not None else None


def build(board: pcb_model.Board, resolver: constraints.ConstraintResolver) -> dict:
    layers = {}
    for layer in board.copper_layers:
        layers[layer] = {
            "track_width": _effective(resolver, "track_width", layer=layer),
            "clearance": _effective(resolver, "clearance", layer=layer),
            "edge_clearance": _effective(resolver, "edge_clearance", layer=layer),
        }
    nets = {}
    for net in board.nets:
        name, _cls = resolver.netclass_for(net)
        nets[net] = {
            "netclass": name,
            "memberships": list(resolver.netclass_members(net)),
            "nominal": resolver.nominal_routing(net),
            "clearance": _effective(resolver, "clearance", net=net, layer=None),
            "track_width": _effective(resolver, "track_width", net=net),
        }
    via = {
        "diameter": _effective(resolver, "via_diameter"),
        "drill": _effective(resolver, "via_drill"),
        "ring": _effective(resolver, "via_ring"),
    }
    rules = {
        "hole_clearance": _effective(resolver, "hole_clearance"),
        "hole_to_hole": _effective(resolver, "hole_to_hole"),
        "edge_clearance": _effective(resolver, "edge_clearance"),
        "mask_bridge": _effective(resolver, "mask_bridge"),
        "mask_to_copper": _effective(resolver, "mask_to_copper"),
    }
    compact_layers = {}
    for layer, values in layers.items():
        track = values["track_width"]
        clearance = values["clearance"]
        compact_layers[layer] = {
            "min_track_width": track["value"] if track else None,
            "clearance": clearance["value"] if clearance else None,
            "min_edge_clearance": (
                values["edge_clearance"]["value"] if values["edge_clearance"] else None
            ),
        }
    compact_nets = {}
    for net, values in nets.items():
        compact_nets[net] = {
            "netclass": values["netclass"],
            "memberships": values["memberships"],
            "nominal": values["nominal"],
            "clearance": values["clearance"]["value"] if values["clearance"] else None,
            "track_width": values["track_width"]["value"] if values["track_width"] else None,
        }
    disallow = [
        {
            "name": rule.get("name", ""),
            "assertion": rule.get("assertion", ""),
            "condition": rule.get("condition", ""),
            "layer": rule.get("layer", ""),
        }
        for rule in resolver.rules
        if str(rule.get("kind")) == "disallow"
    ]
    compatibility = manufacturer.board_compatibility(
        resolver.profile, resolver.stackup, board, resolver.board_rules
    ) if resolver.profile else None
    result = {
        "schema": SCHEMA,
        "fingerprint": fingerprint(board, resolver),
        "manufacturer": resolver.catalog.get("manufacturer") if resolver.catalog else None,
        "profile": resolver.profile.get("id") if resolver.profile else None,
        "dataset_version": resolver.profile.get("dataset_version") if resolver.profile else None,
        "stackup": resolver.stackup.get("id") if resolver.stackup else None,
        "layers": layers,
        "nets": nets,
        "via": via,
        "rules": rules,
        "disallow": disallow,
        "compatibility": compatibility,
        "authoring": {
            "layers": compact_layers,
            "nets": compact_nets,
            "via": {
                "min_diameter": via["diameter"]["value"] if via["diameter"] else None,
                "min_drill": via["drill"]["value"] if via["drill"] else None,
                "min_ring": via["ring"]["value"] if via["ring"] else None,
            },
            "min_edge_clearance": (
                rules["edge_clearance"]["value"] if rules["edge_clearance"] else None
            ),
            "min_hole_clearance": (
                rules["hole_clearance"]["value"] if rules["hole_clearance"] else None
            ),
        },
        "unsupported": sorted(set(resolver.unsupported) | set(resolver.warnings)),
        "provenance": "ConstraintResolver effective values with source, layer and condition",
    }
    result["routing"] = {
        "schema": "kicad-scene-routing-constraints/1",
        "fingerprint": result["fingerprint"],
        "layers": compact_layers,
        "nets": compact_nets,
        "via": result["authoring"]["via"],
        "track_width_mm": (
            result["authoring"]["layers"].get("F.Cu", {}).get("min_track_width")
        ),
        "clearance_mm": max(
            (value.get("clearance") for value in compact_layers.values()
             if value.get("clearance") is not None), default=0.0,
        ),
        "edge_clearance_mm": (
            result["rules"]["edge_clearance"]["value"]
            if result["rules"]["edge_clearance"] else None
        ),
        "hole_clearance_mm": (
            result["rules"]["hole_clearance"]["value"]
            if result["rules"]["hole_clearance"] else None
        ),
        "hole_to_hole_mm": (
            result["rules"]["hole_to_hole"]["value"]
            if result["rules"]["hole_to_hole"] else None
        ),
        "conditional": any(
            str(rule.get("condition", "")) for rule in resolver.rules
            if str(rule.get("kind", "")) in {
                "clearance", "track_width", "via_diameter", "via_drill",
                "via_ring", "hole_clearance", "hole_to_hole", "edge_clearance",
            }
        ),
        "unsupported": list(result["unsupported"]),
        "provenance": "Conservative ConstraintResolver minima including supported conditional rules; final object-context DRC remains authoritative",
    }
    return result


def resolver_context(input_path, *, manufacturer_name=None, profile_id=None,
                     stackup_id=None, dataset_path=None,
                     board_path=None, overrides=None):
    from . import drc

    source = Path(input_path)
    board_file, project_path = drc._resolve(source, board_path)
    board = pcb_model.load(board_file)
    catalog, profile, stackup, _selection = drc._manufacturer(
        source, project_path, manufacturer_name, profile_id, stackup_id, dataset_path,
        project_context=board.project_context,
    )
    resolver = constraints.ConstraintResolver(
        project_path or source, catalog=catalog, profile=profile, stackup=stackup,
        overrides=overrides or {}, board_rules=board.rules, project_context=board.project_context, board=board,
        board_path=board_file if board_path is not None else None,
    )
    return board, resolver


def snapshot_context(input_path, resolver, dataset_path=None, *, board_path=None):
    """Preserve effective project inputs across temporary routing files."""
    from . import drc, project_config

    source = Path(input_path)
    _, project_path = drc._resolve(source, board_path)
    selection = (resolver.project_context["manufacturer"] if resolver.project_context is not None
                 else project_config.manufacturer_selection(project_path or source))
    chosen = {}
    if resolver.profile:
        chosen.update(name=resolver.catalog["manufacturer"], profile=resolver.profile["id"])
    if resolver.stackup:
        chosen["stackup"] = resolver.stackup["id"]
    dataset = dataset_path or selection.get("dataset")
    if dataset:
        base = project_path.parent if project_path else source.parent
        chosen["dataset"] = str((base / Path(dataset)).resolve())
    return resolver.snapshot(chosen)


def load_context(input_path, **kwargs) -> tuple[pcb_model.Board, dict]:
    board, resolver = resolver_context(input_path, **kwargs)
    return board, build(board, resolver)


def write_bundle(bundle: dict, output) -> Path:
    path = Path(output)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(bundle, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return path


def freshness(bundle: dict, board: pcb_model.Board,
              resolver: constraints.ConstraintResolver) -> dict:
    expected = fingerprint(board, resolver)
    recorded = bundle.get("fingerprint") if isinstance(bundle, dict) else None
    if not recorded:
        return {"status": "unknown", "recorded": None, "expected": expected}
    return {
        "status": "fresh" if recorded == expected else "stale",
        "recorded": recorded,
        "expected": expected,
    }
