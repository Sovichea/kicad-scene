"""Fail-closed approval record validation for the engineered workflow.

This verifies recorded decisions, artifact integrity, stage order and routing
scope. It cannot authenticate a human identity or evaluate engineering judgment.
Low-level diagnostic tools remain available without an approval record.
"""
from __future__ import annotations

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

STAGES = ("G0", "M1", "M2", "M3", "M4", "M5", "M6")
BEFORE = dict(zip(("electrical", "schematic", "placement", "critical-routing",
                   "general-routing", "delivery", "publication"), STAGES))
REQUIRED = {
    "G0": ("requirements", "technology_baseline", "capabilities"),
    "M1": ("electrical_intent", "parts_pinmap", "netclass_policy", "electrical_evidence"),
    "M2": ("schematic_visual", "erc", "netlist_parity", "class_membership", "footprint_inventory"),
    "M3": ("mechanical_anchors", "technology_constraints", "placement_review", "routing_feasibility", "critical_routes_plan"),
    "M4": ("critical_classification", "critical_copper_review", "connectivity_drc", "reference_paths"),
    "M5": ("complete_routing", "final_drc", "parity", "fill_review"),
    "M6": ("native_delivery", "delivery_verification", "limitations"),
}


def _digest(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def revision(entry):
    return _digest({k: v for k, v in entry.items() if k not in ("revision", "approval")})


def _path(root, relative):
    path = (root / relative).resolve()
    if Path(relative).is_absolute() or not path.is_relative_to(root) or not path.is_file():
        raise ValueError(f"missing or invalid frozen artifact: {relative}")
    return path


def _board(root, entry):
    from .routing.geometry import validate
    name = entry.get("board")
    if not isinstance(name, str) or name not in entry["artifacts"]:
        raise ValueError(f"{entry['stage']} requires a frozen pcb-geometry/1 board artifact")
    return validate(json.loads(_path(root, name).read_text(encoding="utf-8")))


def placement_digest(board):
    """Bind physical placement, net identities and constraints, not new copper."""
    keys = ("schema", "units", "outline", "layers", "nets", "parts", "pads", "keepouts", "tuning_windows",
            "rules", "constraints", "constraints_fingerprint", "project_context", "stackup",
            "thickness_mm", "material")
    return _digest({key: board.get(key) for key in keys})


def _scope(entry, board):
    values = entry.get("critical_nets")
    layers = entry.get("protected_layers")
    for key, rows, valid in (("critical_nets", values, board["nets"]),
                             ("protected_layers", layers, board["layers"])):
        if (not isinstance(rows, list) or len(rows) != len(set(rows))
                or not set(rows) <= set(valid)):
            raise ValueError(f"invalid M3/M4 {key}")
    from .routing.tuning_windows import window_owners
    if not {n for w in board.get("tuning_windows", []) for n in window_owners(w)} <= set(values):
        raise ValueError("tuning reservation owners must be in the approved critical net scope")
    return set(values), set(layers)


def _copper(board, nets, layers):
    return {key: sorted((row for row in board[key]
                        if row["net"] in nets or row.get("layer") in layers), key=lambda r: r["id"])
            for key in ("tracks", "vias", "regions")}


def verify(path, through):
    """Validate the required prefix, rejecting stale or out-of-order decisions."""
    if through not in STAGES:
        raise ValueError("unknown milestone")
    path = Path(path).resolve()
    root = path.parent
    data = json.loads(path.read_text(encoding="utf-8"))
    entries = data.get("entries")
    if data.get("schema") != "kicad-scene-milestones/1" or not isinstance(entries, list):
        raise ValueError("invalid milestone record")
    if [e.get("stage") for e in entries] != list(STAGES[:len(entries)]):
        raise ValueError("milestones must be consecutive and unique")
    prefix = STAGES[:STAGES.index(through)+1]
    if len(entries) < len(prefix):
        raise ValueError(f"missing approval through {through}")
    accepted = {}
    previous = None
    for entry in entries[:len(prefix)]:
        stage = entry["stage"]
        if entry.get("previous_revision") != previous or entry.get("revision") != revision(entry):
            raise ValueError(f"stale or broken approval chain at {stage}")
        artifacts = entry.get("artifacts")
        if not isinstance(artifacts, dict) or not artifacts:
            raise ValueError(f"{stage} has no frozen artifacts")
        for name, expected in artifacts.items():
            if sha256(_path(root, name).read_bytes()).hexdigest() != expected:
                raise ValueError(f"{stage} artifact changed: {name}")
        checks = entry.get("checks")
        if not isinstance(checks, dict) or not set(REQUIRED[stage]) <= set(checks):
            raise ValueError(f"{stage} has missing required check families")
        for name, check in checks.items():
            status = check.get("status")
            evidence = check.get("evidence", [])
            if status == "N/A":
                allowed = (name not in REQUIRED[stage] or (stage == "M4" and
                           not entry.get("critical_nets") and name in ("critical_copper_review", "reference_paths")))
                if not allowed or not str(check.get("reason", "")).strip():
                    raise ValueError(f"{stage} {name}: unjustified or forbidden N/A")
            elif status != "PASS" or not evidence:
                raise ValueError(f"{stage} {name}: missing or nonpassing evidence")
            if not isinstance(evidence, list) or not set(evidence) <= set(artifacts):
                raise ValueError(f"{stage} {name}: evidence is not frozen")
        decision = entry.get("approval") or {}
        if (decision.get("decision") != "APPROVED" or decision.get("revision") != entry["revision"]
                or any(not isinstance(decision.get(k), str) or not decision[k].strip()
                       for k in ("approver", "response_source", "quote"))):
            raise ValueError(f"{stage} missing exact recorded human approval")
        accepted[stage] = entry
        previous = entry["revision"]
    return root, accepted


def routing_guard(path, phase, board, intent):
    """Return a post-route guard bound to the approved placement and critical copper."""
    if phase not in ("critical", "general"):
        raise ValueError("routing phase must be critical or general")
    root, entries = verify(path, "M3" if phase == "critical" else "M4")
    placed = _board(root, entries["M3"])
    nets, layers = _scope(entries["M3"], placed)
    if placement_digest(placed) != placement_digest(board):
        raise ValueError("current board differs from the approved M3 placement/constraints")
    schema = intent.get("schema")
    if schema == "pcb-route-group/1":
        group = intent["group"]
        touched = {member["net"] for member in group["members"]}
        if group.get("tuning") and not group["tuning"].get("reservation_ids"):
            raise ValueError("approval-controlled tuning requires M3 reservation_ids")
        if group.get("transitions") and group.get("reference"):
            touched.add(group["reference"]["net"])
    elif schema == "pcb-route-timing/1":
        from .routing.timing import timing_nets
        touched = timing_nets(intent["timing"])
        if phase != "critical":
            raise ValueError("timing groups require critical routing phase")
        if any(not p["group"].get("tuning", {}).get("reservation_ids") for p in intent["timing"]["pairs"] if p["group"].get("tuning")):
            raise ValueError("approval-controlled timing requires M3 reservation_ids")
    elif schema == "pcb-route-bundle/1":
        touched = {member["net"] for member in intent["bundle"]["members"]}
    elif schema == "pcb-route-repair/1":
        touched = set(intent["allowed_nets"])
    elif schema in ("pcb-route-branch/1", "pcb-route-intent/1"):
        touched = {intent["net"]}
    else:
        raise ValueError("approval-controlled routing requires an explicit checkpoint intent")
    if not touched <= set(board["nets"]) or not touched:
        raise ValueError("invalid checkpoint net scope")
    if not layers <= set(intent.get("protected_layers", [])):
        raise ValueError("checkpoint omits approved protected layers")
    if phase == "critical" and not touched <= nets:
        raise ValueError("ordinary routing before M4 approval")
    ordinary = set(board["nets"]) - nets
    protected = _copper(placed, ordinary, layers)
    if phase == "critical" and _copper(board, ordinary, layers) != protected:
        raise ValueError("ordinary or protected-layer copper changed before M4 approval")
    if phase == "general":
        critical = _board(root, entries["M4"])
        if _scope(entries["M4"], critical) != (nets, layers) or placement_digest(critical) != placement_digest(placed):
            raise ValueError("M4 changed the approved M3 placement or critical scope")
        if _copper(critical, ordinary, layers) != _copper(placed, ordinary, layers):
            raise ValueError("M4 contains ordinary or protected-layer copper changes")
        if touched & nets or not nets <= set(intent.get("protected_nets", [])):
            raise ValueError("general checkpoint touches or omits protection of critical nets")
        protected = _copper(critical, nets, layers)
        if _copper(board, nets, layers) != protected:
            raise ValueError("approved critical copper has changed since M4")

    def check(candidate):
        if placement_digest(candidate) != placement_digest(placed):
            raise ValueError("routing candidate changed approved placement or constraints")
        if _copper(candidate, nets if phase == "general" else ordinary, layers) != protected:
            raise ValueError("routing candidate changed protected copper")

    return check


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger")
    parser.add_argument("--before", choices=BEFORE, required=True)
    args = parser.parse_args(argv)
    try:
        _, entries = verify(args.ledger, BEFORE[args.before])
        print(json.dumps({"status": "record_verified", "before": args.before,
                          "revision": list(entries.values())[-1]["revision"],
                          "limitation": "Recorded approval integrity only; not identity authentication or engineering approval."}))
        return 0
    except (ValueError, OSError, KeyError, TypeError) as error:
        print(f"milestones: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
