"""Versioned, solver-independent PDN simulation intent."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

INTENT_SCHEMA = "kicad-scene-pdn-intent/1"
STATUSES = ("verified", "provisional", "estimated")
DEFAULT_CELL_MM = 0.5
DEFAULT_SAMPLES = 4
DEFAULT_CONVERGENCE_FACTOR = 0.7
DEFAULT_CONVERGENCE_TOLERANCE_MV = 2.0
DEFAULT_TEMPERATURE_C = 25.0
DEFAULT_CONDUCTIVITY = 5.8e7
DEFAULT_TEMP_COEFFICIENT = 0.00393
DEFAULT_PLATING_MM = 0.025


class PdnError(ValueError):
    """A PDN intent, geometry or result is not usable."""


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def fingerprint(value):
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def load_intent(path) -> dict:
    path = Path(path)
    if path.is_dir():
        path = path / "simulation" / "pdn" / "intent.json"
    if not path.is_file():
        raise PdnError(f"PDN intent not found: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PdnError(f"could not read PDN intent {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise PdnError("PDN intent root must be an object")
    return data


def find_pad(board, spec: dict, *, role: str):
    if not isinstance(spec, dict):
        raise PdnError(f"{role} terminal must be an object")
    pad_id = spec.get("pad")
    ref = spec.get("ref")
    pin = spec.get("pin")
    candidates = []
    for pad in board.pads:
        if pad_id is not None:
            if pad.id == pad_id:
                candidates.append(pad)
            continue
        if ref is not None and pin is not None and pad.part == str(ref) and pad.number == str(pin):
            candidates.append(pad)
    if not candidates:
        label = pad_id if pad_id is not None else f"{ref}.{pin}"
        raise PdnError(f"{role} terminal not found on board: {label}")
    if len(candidates) > 1:
        # Duplicate pin numbers (for example a tab and a pin with the same
        # number) are common. They are interchangeable only on the same net.
        nets = {pad.net for pad in candidates}
        if len(nets) > 1:
            raise PdnError(f"{role} terminal is ambiguous across nets: {candidates[0].id}")
        candidates.sort(key=lambda pad: pad.id)
    return candidates[0]


def _terminal_spec(spec: dict, role: str):
    if not isinstance(spec, dict):
        raise PdnError(f"{role} terminal must be an object")
    has_pad = spec.get("pad") is not None
    has_ref = spec.get("ref") is not None and spec.get("pin") is not None
    if not (has_pad or has_ref):
        raise PdnError(f"{role} terminal requires ref+pin or pad id")
    if not str(spec.get("provenance") or "").strip():
        raise PdnError(f"{role} terminal requires provenance")
    status = str(spec.get("status") or "provisional").lower()
    if status not in STATUSES:
        raise PdnError(f"{role} terminal has invalid status: {status}")
    return status


def normalize_intent(intent: dict, board=None):
    """Fill only explicitly reported defaults; return normalized intent and assumptions."""
    if not isinstance(intent, dict) or intent.get("schema") != INTENT_SCHEMA:
        raise PdnError(f"intent schema must be {INTENT_SCHEMA}")
    assumptions = []
    data = json.loads(json.dumps(intent))
    data.setdefault("description", "")
    if "temperature_c" not in data:
        data["temperature_c"] = DEFAULT_TEMPERATURE_C
        assumptions.append(f"temperature defaulted to {DEFAULT_TEMPERATURE_C:g} C")
    try:
        data["temperature_c"] = float(data["temperature_c"])
    except (TypeError, ValueError) as exc:
        raise PdnError("temperature_c must be numeric") from exc

    material = data.setdefault("material", {})
    if not isinstance(material, dict):
        raise PdnError("material must be an object")
    for key, default, label in (
        ("copper_conductivity_s_per_m", DEFAULT_CONDUCTIVITY, "copper conductivity"),
        ("temperature_coefficient_per_c", DEFAULT_TEMP_COEFFICIENT, "copper temperature coefficient"),
        ("plating_thickness_mm", DEFAULT_PLATING_MM, "plating thickness"),
    ):
        if key not in material:
            material[key] = default
            assumptions.append(f"{label} defaulted to {default:g}")
        try:
            material[key] = float(material[key])
        except (TypeError, ValueError) as exc:
            raise PdnError(f"material.{key} must be numeric") from exc
    if material["copper_conductivity_s_per_m"] <= 0:
        raise PdnError("copper conductivity must be positive")
    if material["plating_thickness_mm"] <= 0:
        raise PdnError("plating thickness must be positive")

    mesh = data.setdefault("mesh", {})
    if not isinstance(mesh, dict):
        raise PdnError("mesh must be an object")
    for key, default, label in (
        ("cell_mm", DEFAULT_CELL_MM, "mesh cell size"),
        ("samples_per_cell", DEFAULT_SAMPLES, "coverage samples per cell"),
        ("convergence_tolerance_mv", DEFAULT_CONVERGENCE_TOLERANCE_MV, "convergence tolerance"),
    ):
        if key not in mesh:
            mesh[key] = default
            assumptions.append(f"{label} defaulted to {default:g}")
    mesh["cell_mm"] = float(mesh["cell_mm"])
    mesh["samples_per_cell"] = int(mesh["samples_per_cell"])
    mesh["convergence_tolerance_mv"] = float(mesh["convergence_tolerance_mv"])
    if mesh["cell_mm"] <= 0 or mesh["samples_per_cell"] < 1:
        raise PdnError("mesh cell size and samples must be positive")
    mesh.setdefault("convergence_cell_mm", round(mesh["cell_mm"] * DEFAULT_CONVERGENCE_FACTOR, 6))
    mesh["convergence_cell_mm"] = float(mesh["convergence_cell_mm"])
    if mesh["convergence_cell_mm"] <= 0:
        raise PdnError("convergence cell size must be positive")

    stackup = data.setdefault("stackup", {})
    if not isinstance(stackup, dict):
        raise PdnError("stackup must be an object")
    thickness = stackup.get("copper_thickness_mm")
    if thickness is not None:
        if not isinstance(thickness, dict):
            raise PdnError("stackup.copper_thickness_mm must be an object")
        stackup["copper_thickness_mm"] = {str(k): float(v) for k, v in thickness.items()}

    scenarios = data.get("scenarios")
    if not isinstance(scenarios, list) or not scenarios:
        raise PdnError("intent requires at least one scenario")
    seen_scenarios = set()
    for scenario in scenarios:
        if not isinstance(scenario, dict):
            raise PdnError("scenario must be an object")
        sid = str(scenario.get("id") or "").strip()
        if not sid or sid in seen_scenarios:
            raise PdnError("scenario ids must be unique and non-empty")
        seen_scenarios.add(sid)
        scenario["id"] = sid
        rails = scenario.get("rails")
        if not isinstance(rails, list) or not rails:
            raise PdnError(f"scenario {sid} requires at least one rail")
        seen_rails = set()
        for rail in rails:
            if not isinstance(rail, dict):
                raise PdnError(f"scenario {sid} rail must be an object")
            rid = str(rail.get("id") or "").strip()
            if not rid or rid in seen_rails:
                raise PdnError(f"scenario {sid} rail ids must be unique and non-empty")
            seen_rails.add(rid)
            rail["id"] = rid
            net = str(rail.get("net") or "").strip()
            ground = str(rail.get("ground_net") or "").strip()
            if not net or not ground:
                raise PdnError(f"scenario {sid} rail {rid} requires net and ground_net")
            if "nominal_v" not in rail:
                raise PdnError(f"scenario {sid} rail {rid} requires nominal_v")
            rail["nominal_v"] = float(rail["nominal_v"])
            rail_max = rail.get("max_drop_mv")
            if rail_max is not None:
                rail["max_drop_mv"] = float(rail_max)
            sources = rail.get("sources")
            loads = rail.get("loads")
            if not isinstance(sources, list) or not sources:
                raise PdnError(f"scenario {sid} rail {rid} requires sources")
            if not isinstance(loads, list) or not loads:
                raise PdnError(f"scenario {sid} rail {rid} requires loads")
            for source in sources:
                _terminal_spec(source, "source")
                source["status"] = str(source.get("status") or "provisional").lower()
                if "voltage_v" not in source:
                    raise PdnError(f"scenario {sid} rail {rid} source requires voltage_v")
                source["voltage_v"] = float(source["voltage_v"])
                if not (source.get("ref") is not None or source.get("pad") is not None):
                    raise PdnError("source terminal requires ref+pin or pad id")
                if source.get("ground_ref") is None and source.get("ground_pad") is None:
                    raise PdnError("source requires an explicit ground terminal")
            for load in loads:
                _terminal_spec(load, "load")
                load["status"] = str(load.get("status") or "provisional").lower()
                if "current_a" not in load:
                    raise PdnError(f"scenario {sid} rail {rid} load requires current_a")
                load["current_a"] = float(load["current_a"])
                if load["current_a"] < 0:
                    raise PdnError("load current must not be negative")
                if load.get("max_drop_mv") is None and rail_max is None:
                    raise PdnError(f"scenario {sid} rail {rid} load requires max_drop_mv or a rail budget")
                if load.get("max_drop_mv") is not None:
                    load["max_drop_mv"] = float(load["max_drop_mv"])
                if load.get("ground_ref") is None and load.get("ground_pad") is None:
                    raise PdnError("load requires an explicit ground terminal")
            for transient_key in ("startup", "transient", "impedance"):
                if transient_key in rail and not isinstance(rail[transient_key], dict):
                    raise PdnError(f"rail {transient_key} must be an object")
    data["_assumptions"] = assumptions
    return data


def validate_intent(intent: dict, board=None):
    """Validate structural and, when a board is supplied, physical terminal identity."""
    data = normalize_intent(intent, board)
    warnings = list(data.pop("_assumptions", []))
    if board is None:
        return data, warnings
    nets = set(board.nets)
    for scenario in data["scenarios"]:
        for rail in scenario["rails"]:
            net, ground = rail["net"], rail["ground_net"]
            if net not in nets:
                raise PdnError(f"scenario {scenario['id']} rail {rail['id']}: net {net!r} is not on the board")
            if ground not in nets:
                raise PdnError(f"scenario {scenario['id']} rail {rail['id']}: ground net {ground!r} is not on the board")
            if net == ground:
                raise PdnError(f"scenario {scenario['id']} rail {rail['id']}: supply and ground nets must differ")
            for source in rail["sources"]:
                pad = find_pad(board, source, role="source")
                if pad.net != net:
                    raise PdnError(f"source {pad.id} is on net {pad.net!r}, expected {net!r}")
                ground_spec = {
                    "ref": source.get("ground_ref"), "pin": source.get("ground_pin"),
                    "pad": source.get("ground_pad"),
                }
                ground_pad = find_pad(board, ground_spec, role="source ground")
                if ground_pad.net != ground:
                    raise PdnError(f"source ground {ground_pad.id} is on net {ground_pad.net!r}, expected {ground!r}")
            for load in rail["loads"]:
                pad = find_pad(board, load, role="load")
                if pad.net != net:
                    raise PdnError(f"load {pad.id} is on net {pad.net!r}, expected {net!r}")
                ground_spec = {
                    "ref": load.get("ground_ref"), "pin": load.get("ground_pin"),
                    "pad": load.get("ground_pad"),
                }
                ground_pad = find_pad(board, ground_spec, role="load ground")
                if ground_pad.net != ground:
                    raise PdnError(f"load ground {ground_pad.id} is on net {ground_pad.net!r}, expected {ground!r}")
    return data, warnings


def intent_fingerprint(intent: dict):
    data = dict(intent)
    data.pop("_assumptions", None)
    return fingerprint(data)
