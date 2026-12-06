"""Project-level DC PDN analysis."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from .geometry import (
    PdnError,
    board_fingerprint,
    build_mesh,
    fill_fingerprint,
    layer_thickness_mm,
    layer_z_mm,
    load_board,
    resolve_project,
    stackup_fingerprint,
)
from .intent import (
    INTENT_SCHEMA,
    intent_fingerprint,
    load_intent,
    normalize_intent,
    validate_intent,
)
from .results import (
    DC_SCHEMA,
    SUMMARY_SCHEMA,
    current_fingerprints,
    discover_results,
    intent_path,
    load_dc,
    load_summary,
    result_freshness,
    results_dir,
    status,
    write_result,
)
from .render import build_viewer_data
from .solver import SOLVER_NAME, SOLVER_VERSION, compare_convergence, solve_mesh

__all__ = [
    "PdnError", "INTENT_SCHEMA", "DC_SCHEMA", "SUMMARY_SCHEMA", "SOLVER_NAME", "SOLVER_VERSION",
    "load_intent", "normalize_intent", "validate_intent", "intent_fingerprint",
    "load_board", "resolve_project", "build_mesh", "layer_thickness_mm", "layer_z_mm",
    "board_fingerprint", "fill_fingerprint", "stackup_fingerprint",
    "solve_mesh", "compare_convergence", "solve", "status", "discover_results",
    "current_fingerprints", "result_freshness", "write_result", "load_summary", "load_dc",
    "results_dir", "intent_path", "build_viewer_data",
]


def _solver_config(intent, cell_mm):
    mesh = intent.get("mesh") or {}
    return {
        "cell_mm": float(cell_mm),
        "samples_per_cell": int(mesh.get("samples_per_cell", 4)),
        "convergence_cell_mm": float(mesh.get("convergence_cell_mm", cell_mm * 0.7)),
        "convergence_tolerance_mv": float(mesh.get("convergence_tolerance_mv", 2.0)),
        "temperature_c": float(intent.get("temperature_c", 25.0)),
        "copper_conductivity_s_per_m": float((intent.get("material") or {}).get("copper_conductivity_s_per_m", 5.8e7)),
        "temperature_coefficient_per_c": float((intent.get("material") or {}).get("temperature_coefficient_per_c", 0.00393)),
        "plating_thickness_mm": float((intent.get("material") or {}).get("plating_thickness_mm", 0.025)),
    }


def solve(project=".", *, scenario=None, force=False, cell_mm=None):
    """Run DC PDN analysis for one project and write standardized results."""
    directory, project_path, board_path = resolve_project(project)
    raw_intent = load_intent(intent_path(project))
    board, board_path, _, fills, fill_warnings = load_board(project)
    intent, intent_warnings = validate_intent(raw_intent, board)
    intent_hash = intent_fingerprint(raw_intent)
    thickness = layer_thickness_mm(board, intent)
    z_positions = layer_z_mm(board, intent)
    geometry_hash = board_fingerprint(board_path)
    fill_hash = fill_fingerprint(fills)
    stack_hash = stackup_fingerprint(board, intent, thickness, z_positions)
    base_cell = float(cell_mm if cell_mm is not None else (intent.get("mesh") or {}).get("cell_mm", 0.5))
    fine_cell = float((intent.get("mesh") or {}).get("convergence_cell_mm", base_cell * 0.7))
    tolerance = float((intent.get("mesh") or {}).get("convergence_tolerance_mv", 2.0))
    scenarios = [item for item in intent["scenarios"] if scenario is None or item["id"] == scenario]
    if not scenarios:
        raise PdnError(f"scenario not found: {scenario}")
    written = []
    for item in scenarios:
        target = results_dir(project) / item["id"]
        if target.exists() and not force:
            raise PdnError(f"PDN result already exists: {target}; use --force to replace it")
        try:
            coarse_mesh = build_mesh(board, fills, intent, item, cell_mm=base_cell)
            coarse = solve_mesh(coarse_mesh, intent, item)
            try:
                fine_mesh = build_mesh(board, fills, intent, item, cell_mm=fine_cell)
                fine = solve_mesh(fine_mesh, intent, item)
                convergence = compare_convergence(coarse, fine, tolerance)
            except Exception as exc:
                convergence = {
                    "converged": False,
                    "coarse_cell_mm": base_cell,
                    "fine_cell_mm": fine_cell,
                    "delta_mv": None,
                    "tolerance_mv": tolerance,
                    "error": str(exc),
                }
            status_value = coarse["status"] if convergence["converged"] else "unqualified"
            assumptions = [
                *intent_warnings,
                *fill_warnings,
                *coarse.get("warnings", []),
                "loads are ideal DC current sinks; regulator and capacitor dynamics are not included",
                "source voltages are ideal DC values at the named physical terminals",
                "temperature is uniform across the board",
            ]
            limitations = [
                "DC conduction only; no AC impedance, startup or transient response",
                "thermal coupling and temperature rise are not solved",
                "copper thickness and plating come from the recorded stackup or intent overrides",
                "sub-cell coverage is an approximation for features narrower than the mesh cell",
            ]
            if not convergence.get("converged"):
                limitations.append("mesh convergence criterion was not met; the result is unqualified")
            loads = (coarse.get("summary") or {}).get("loads") or []
            all_pass = bool(loads) and all(row.get("pass") for row in loads)
            acceptance = "pass" if convergence.get("converged") and all_pass else (
                "fail" if loads and not all_pass else "pending"
            )
            summary = {
                "schema": SUMMARY_SCHEMA,
                "scenario": item["id"],
                "status": status_value,
                "acceptance": acceptance,
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "project": str(project_path) if project_path else str(directory),
                "board": str(board_path),
                "geometry_fingerprint": geometry_hash,
                "fill_fingerprint": fill_hash,
                "stackup_fingerprint": stack_hash,
                "intent_fingerprint": intent_hash,
                "solver": {
                    "name": SOLVER_NAME,
                    "version": SOLVER_VERSION,
                    "config": _solver_config(intent, base_cell),
                },
                "temperature_c": float(intent.get("temperature_c", 25.0)),
                "mesh": coarse["mesh"],
                "convergence": convergence,
                "summary": coarse["summary"],
                "assumptions": assumptions,
                "limitations": limitations,
                "warnings": coarse.get("warnings", []),
            }
            write_result(project, item["id"], summary, coarse, force=force)
            written.append(summary)
        except Exception as exc:
            failure = {
                "schema": SUMMARY_SCHEMA,
                "scenario": item["id"],
                "status": "failed",
                "acceptance": "fail",
                "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "project": str(project_path) if project_path else str(directory),
                "board": str(board_path),
                "geometry_fingerprint": geometry_hash,
                "fill_fingerprint": fill_hash,
                "stackup_fingerprint": stack_hash,
                "intent_fingerprint": intent_hash,
                "solver": {"name": SOLVER_NAME, "version": SOLVER_VERSION, "config": _solver_config(intent, base_cell)},
                "error": str(exc),
                "assumptions": [*intent_warnings, *fill_warnings],
                "limitations": ["the solver did not produce a usable result"],
            }
            target.mkdir(parents=True, exist_ok=True)
            (target / "summary.json").write_text(json.dumps(failure, indent=2, sort_keys=True) + "\n", encoding="utf-8")
            written.append(failure)
    return written
