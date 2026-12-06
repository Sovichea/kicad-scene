"""CLI commands for project-level PDN analysis."""
from __future__ import annotations

import json

from . import PdnError, load_intent, solve, status, validate_intent
from .geometry import load_board
from .results import intent_path


def _print(value, fmt):
    if fmt == "json":
        print(json.dumps(value, indent=2, sort_keys=True, default=str))
    else:
        print(value)


def cmd_validate(args) -> int:
    intent = load_intent(intent_path(args.project))
    board, _, _, _, warnings = load_board(args.project)
    normalized, validation_warnings = validate_intent(intent, board)
    result = {
        "schema": "kicad-scene-pdn-validation/1",
        "intent": str(intent_path(args.project)),
        "valid": True,
        "scenarios": [item["id"] for item in normalized["scenarios"]],
        "assumptions": [*warnings, *validation_warnings],
    }
    _print(result, args.format)
    return 0


def cmd_solve(args) -> int:
    summaries = solve(args.project, scenario=args.scenario, force=args.force, cell_mm=args.mesh)
    if args.format == "json":
        print(json.dumps({"schema": "kicad-scene-pdn-solve/1", "results": summaries}, indent=2, sort_keys=True, default=str))
    else:
        for summary in summaries:
            if summary.get("status") == "failed":
                print(f"{summary['scenario']}: failed: {summary.get('error', '')}")
            else:
                worst = (summary.get("summary") or {}).get("worst_load") or {}
                print(
                    f"{summary['scenario']}: {summary.get('status')} "
                    f"worst drop {worst.get('drop_mv', float('nan')):.3f} mV "
                    f"loss {(summary.get('summary') or {}).get('total_loss_w', 0.0):.4f} W "
                    f"converged={bool((summary.get('convergence') or {}).get('converged'))}"
                )
    return 0


def cmd_status(args) -> int:
    _print(status(args.project), args.format)
    return 0


def add_parser(sub):
    pdn = sub.add_parser("pdn", help="validate, solve and inspect project-level PDN analysis")
    commands = pdn.add_subparsers(dest="pdn_command", required=True)

    validate = commands.add_parser("validate", help="validate simulation intent against the native board")
    validate.add_argument("project", nargs="?", default=".")
    validate.add_argument("--format", choices=("text", "json"), default="text")
    validate.set_defaults(func=cmd_validate)

    solve_cmd = commands.add_parser("solve", help="run DC PDN analysis and write standardized results")
    solve_cmd.add_argument("project", nargs="?", default=".")
    solve_cmd.add_argument("--scenario", help="solve one scenario only")
    solve_cmd.add_argument("--mesh", type=float, help="override the base mesh cell size in mm")
    solve_cmd.add_argument("--force", action="store_true", help="replace existing results")
    solve_cmd.add_argument("--format", choices=("text", "json"), default="text")
    solve_cmd.set_defaults(func=cmd_solve)

    inspect = commands.add_parser("status", help="report existing PDN results and freshness")
    inspect.add_argument("project", nargs="?", default=".")
    inspect.add_argument("--format", choices=("text", "json"), default="json")
    inspect.set_defaults(func=cmd_status)
