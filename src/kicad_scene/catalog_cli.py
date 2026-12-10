"""Discover and query the public catalogs without inspecting framework source."""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from .workspace_context import find_context
from .runtime import runtime_root

LIBRARY_SOURCE = "https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/"
REFERENCE_SOURCE = "https://raw.githubusercontent.com/Sovichea/kicad-scene-reference/2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2/catalog/v1/expanded-2026-12-r2/"


def describe():
    return {
        "library": {"source": os.environ.get("KICAD_SCENE_LIBRARY_CATALOG") or LIBRARY_SOURCE,
                    "default_source": LIBRARY_SOURCE,
                    "environment": "KICAD_SCENE_LIBRARY_CATALOG",
                    "purpose": "Exact symbols, footprints, pins, pads, native definitions and pair checks",
                    "commands": ["catalog library search", "catalog library symbol", "catalog library footprint", "catalog library pair"]},
        "reference": {"source": os.environ.get("KICAD_SCENE_REFERENCE_CATALOG") or REFERENCE_SOURCE,
                      "default_source": REFERENCE_SOURCE,
                      "environment": "KICAD_SCENE_REFERENCE_CATALOG",
                      "purpose": "Reference-board topology, placement, routing, patterns and metrics; advisory only",
                      "commands": ["catalog reference search", "catalog reference board", "catalog reference patterns", "catalog reference placement", "catalog reference routing", "catalog reference metrics"]},
        "access": "not_tested",
        "guide": ".kicad-scene/CATALOGS.md",
    }


def _status(_args):
    print(json.dumps(describe(), indent=2))
    return 0


def _run(args):
    try:
        root = find_context() or runtime_root()
    except ValueError as exc:
        print(f"catalog: {exc}", file=sys.stderr)
        return 2
    script = root / "packages/authoring/catalog-cli.mjs"
    node = shutil.which("node")
    if not node or not script.is_file():
        print("catalog: Node 22 and the project-local catalog runtime are required; run kicad-scene context --refresh from the installed package", file=sys.stderr)
        return 2
    payload = {k: v for k, v in vars(args).items() if k not in {"func", "command"}}
    try:
        return subprocess.run([node, str(script), json.dumps(payload)], check=False).returncode
    except OSError as exc:
        print(f"catalog: {exc}", file=sys.stderr)
        return 2


def _limit(value):
    import argparse
    n = int(value)
    if not 1 <= n <= 200:
        raise argparse.ArgumentTypeError("limit must be between 1 and 200")
    return n


def _offset(value):
    import argparse
    n = int(value)
    if n < 0:
        raise argparse.ArgumentTypeError("offset must be nonnegative")
    return n


def add_parsers(sub):
    command = sub.add_parser("catalog", help="search component and engineering reference catalogs")
    groups = command.add_subparsers(dest="group", required=True)
    groups.add_parser("status", help="show configured catalog sources without network access").set_defaults(func=_status)
    for group, actions in (("library", ("search", "symbol", "footprint", "pair")),
                           ("reference", ("search", "board", "patterns", "placement", "routing", "metrics"))):
        p = groups.add_parser(group, help="component definitions" if group == "library" else "reference PCB evidence")
        children = p.add_subparsers(dest="action", required=True)
        for action in actions:
            c = children.add_parser(action, help=f"{action} in the {group} catalog")
            c.add_argument("--source", help="local catalog directory or HTTPS package URL; defaults to pinned public package")
            c.add_argument("--package-id", help="require this package identity")
            c.add_argument("--catalog-id", help="require this catalog identity")
            c.add_argument("-o", "--output", help="write JSON to a new file instead of dumping it into the terminal")
            if action == "search":
                c.add_argument("query")
                if group == "library":
                    c.add_argument("--kind", choices=("symbol", "footprint"))
                    c.add_argument("--library", help="filter by exact library name")
            elif action == "pair":
                c.add_argument("symbol")
                c.add_argument("footprint")
            else:
                c.add_argument("id", help="exact symbol, footprint or board ID")
            if action == "patterns":
                c.add_argument("--kind", help="filter functional pattern kind")
            if action in {"search", "patterns"}:
                c.add_argument("--limit", type=_limit, default=10)
                c.add_argument("--offset", type=_offset, default=0)
            if group == "library" and action != "search":
                c.add_argument("--full", action="store_true", help="include complete verified geometry and native definitions")
            c.set_defaults(func=_run)
