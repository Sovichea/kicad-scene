"""Shared routing geometry, verification and experimental bounded routing APIs."""
from __future__ import annotations

from .constraints import StaleRoutingConstraints, apply, from_bundle, validate
from .geometry import audit, digest
from .geometry import validate as validate_geometry
from .intent import normalize_board_intent, normalize_branch_intent
from .group import audit_group, route_group, verify_reference
from .fanout import plan_fanout
from .group_search import search_group
from .placement import enumerate_poses, local_branch, optimize_placement
from .kernel import RoutingKernel, RoutingUnavailable, kernel_info, load_kernel
from .planner import build_plane, net_policy, plane_escape, route_board
from .transaction import evaluate, route_two_terminal, run
from .verify import verify_candidate
from .repair import evaluate_repair

__all__ = [
    "RoutingKernel",
    "RoutingUnavailable",
    "StaleRoutingConstraints",
    "apply",
    "audit",
    "audit_group",
    "build_plane",
    "digest",
    "evaluate",
    "evaluate_repair",
    "enumerate_poses",
    "from_bundle",
    "kernel_info",
    "load_kernel",
    "local_branch",
    "optimize_placement",
    "net_policy",
    "normalize_board_intent",
    "normalize_branch_intent",
    "plane_escape",
    "plan_fanout",
    "route_board",
    "route_group",
    "search_group",
    "verify_reference",
    "route_two_terminal",
    "run",
    "validate",
    "validate_geometry",
    "verify_candidate",
]
