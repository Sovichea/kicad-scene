"""PDN result serialization, discovery and freshness checks."""
from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path

import numpy as np

from . import geometry
from .intent import PdnError, intent_fingerprint, load_intent, validate_intent

SUMMARY_SCHEMA = "kicad-scene-pdn-result/1"
DC_SCHEMA = "kicad-scene-pdn-dc-result/1"


def intent_path(project) -> Path:
    directory, _, _ = geometry.resolve_project(project)
    return directory / "simulation" / "pdn" / "intent.json"


def results_dir(project) -> Path:
    directory, _, _ = geometry.resolve_project(project)
    return directory / "simulation" / "pdn" / "results"


def pack_array(array, dtype="float32"):
    values = np.asarray(array, dtype=np.dtype(dtype))
    return {
        "encoding": "base64",
        "dtype": values.dtype.str,
        "shape": list(values.shape),
        "data": base64.b64encode(values.tobytes(order="C")).decode("ascii"),
    }


def unpack_array(payload):
    if not isinstance(payload, dict) or payload.get("encoding") != "base64":
        raise PdnError("unsupported result array encoding")
    dtype = np.dtype(payload["dtype"])
    shape = tuple(int(value) for value in payload["shape"])
    raw = base64.b64decode(payload["data"])
    values = np.frombuffer(raw, dtype=dtype)
    return values.reshape(shape)


def _pack_layer(layer):
    return {
        key: pack_array(value, "int16" if key == "net_ids" else "float32")
        for key, value in layer.items()
    }


def _unpack_layer(layer):
    return {
        key: unpack_array(value)
        for key, value in layer.items()
    }


def write_result(project, scenario_id: str, summary: dict, dc: dict, *, force=False):
    target = results_dir(project) / scenario_id
    if target.exists() and not force:
        raise PdnError(f"PDN result already exists: {target}; use --force to replace it")
    target.mkdir(parents=True, exist_ok=True)
    dc_payload = {
        "schema": DC_SCHEMA,
        **{key: value for key, value in dc.items() if key != "layers"},
        "layers": {layer: _pack_layer(values) for layer, values in dc["layers"].items()},
    }
    dc_path = target / "dc.json"
    dc_path.write_text(json.dumps(dc_payload, separators=(",", ":"), sort_keys=True) + "\n", encoding="utf-8")
    summary_payload = {
        "schema": SUMMARY_SCHEMA,
        **summary,
        "scenario": scenario_id,
        "files": {"dc.json": hashlib.sha256(dc_path.read_bytes()).hexdigest()},
    }
    (target / "summary.json").write_text(json.dumps(summary_payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


def load_summary(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PdnError(f"could not read PDN result {path}: {exc}") from exc


def load_dc(path: Path):
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise PdnError(f"could not read PDN DC result {path}: {exc}") from exc
    payload["layers"] = {layer: _unpack_layer(values) for layer, values in payload.get("layers", {}).items()}
    return payload


def discover_results(project):
    directory, _, _ = geometry.resolve_project(project)
    root = directory / "simulation" / "pdn" / "results"
    results = []
    if not root.is_dir():
        return results
    for path in sorted(root.glob("*/summary.json")):
        try:
            summary = load_summary(path)
        except PdnError as exc:
            results.append({"scenario": path.parent.name, "path": str(path), "error": str(exc)})
            continue
        results.append({
            "scenario": summary.get("scenario", path.parent.name),
            "path": str(path),
            "directory": str(path.parent),
            "summary": summary,
        })
    return results


def current_fingerprints(project, *, board=None, board_path=None, intent=None, fills=None):
    warnings = []
    if board is None or board_path is None or fills is None:
        board, board_path, _, fills, warnings = geometry.load_board(project)
    if intent is None:
        intent = load_intent(intent_path(project))
    normalized, _ = validate_intent(intent, board)
    thickness = geometry.layer_thickness_mm(board, normalized)
    z_positions = geometry.layer_z_mm(board, normalized)
    return {
        "geometry_fingerprint": geometry.board_fingerprint(board_path),
        "fill_fingerprint": geometry.fill_fingerprint(fills),
        "stackup_fingerprint": geometry.stackup_fingerprint(board, normalized, thickness, z_positions),
        "intent_fingerprint": intent_fingerprint(intent),
        "warnings": warnings,
    }


def result_freshness(summary: dict, current: dict):
    reasons = []
    for key, label in (
        ("geometry_fingerprint", "PCB geometry changed"),
        ("fill_fingerprint", "filled copper changed"),
        ("stackup_fingerprint", "stackup or materials changed"),
        ("intent_fingerprint", "simulation intent changed"),
    ):
        expected = summary.get(key)
        actual = current.get(key)
        if expected and actual and expected != actual:
            reasons.append(label)
        elif not expected:
            reasons.append(f"result is missing {key}")
        elif not actual:
            reasons.append(f"current project is missing {key}")
    return {"fresh": not reasons, "reasons": reasons}


def status(project):
    directory, project_path, board_path = geometry.resolve_project(project)
    intent = load_intent(intent_path(project))
    board, board_path, _, fills, warnings = geometry.load_board(project)
    try:
        current = current_fingerprints(project, board=board, board_path=board_path, intent=intent)
    except PdnError as exc:
        current = {"error": str(exc)}
        warnings.append(str(exc))
    rows = []
    for result in discover_results(project):
        if "summary" not in result:
            rows.append({"scenario": result["scenario"], "fresh": False, "error": result.get("error")})
            continue
        summary = result["summary"]
        freshness = result_freshness(summary, current)
        rows.append({
            "scenario": result["scenario"],
            "path": result["path"],
            "status": summary.get("status", "unknown"),
            "fresh": freshness["fresh"],
            "reasons": freshness["reasons"],
            "convergence": summary.get("convergence"),
            "summary": summary.get("summary"),
        })
    return {
        "schema": "kicad-scene-pdn-status/1",
        "project": str(project_path) if project_path else str(directory),
        "board": str(board_path),
        "intent": str(intent_path(project)),
        "current_fingerprints": current,
        "results": rows,
        "warnings": warnings,
    }
