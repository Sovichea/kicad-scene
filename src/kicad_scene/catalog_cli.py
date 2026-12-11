"""Discover and query the public catalogs without inspecting framework source."""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys

from .catalog import Catalog, ReferenceCatalog, CATALOGS

LIBRARY_SOURCE = CATALOGS["library"][0]
REFERENCE_SOURCE = CATALOGS["reference"][0]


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
        cls = Catalog if args.group == "library" else ReferenceCatalog
        catalog = cls(args.source, package_id=args.package_id, catalog_id=args.catalog_id)
        action = args.action
        if action == "search":
            options = dict(limit=args.limit, offset=args.offset)
            if args.group == "library":
                options.update(kind=args.kind, library=args.library)
            value = catalog.search(args.query, **options)
        elif args.group == "library":
            if action == "symbol":
                s = catalog.symbol(args.id)
                o = s["object"]
                value = s if args.full else dict(id=o["id"], metadata=o["metadata"],
                    pins=[{"unit": g["unit"], "style": g["style"], **p} for g in o["geometry"]["groups"] for p in g["pins"]],
                    native_sha256=o["native"]["sha256"])
            elif action == "footprint":
                f = catalog.footprint(args.id)
                value = f if args.full else dict(id=f["id"],metadata=f["metadata"],pads=f["geometry"]["pads"],native_sha256=f["native"]["sha256"])
            elif action == "pair":
                p = catalog.pair(args.symbol,args.footprint)
                value = p if args.full else dict(symbol=p["object"]["id"],footprint=p["footprint"]["id"],parity=p["parity"],
                    note="Numbered copper-pad parity only; check datasheet, pin functions and land pattern.")
            else:
                raise ValueError("unknown library action")
        elif action == "patterns":
            value = catalog.patterns(args.id,kind=args.kind,limit=args.limit,offset=args.offset)
        else:
            value = catalog.artifact(args.id,"summary" if action == "board" else action)
        result = dict(catalog_id=catalog.manifest["catalog_id"], package_id=catalog.manifest.get("package_id"), result=value)
        if args.group == "reference":
            result["policy"] = "Reference evidence only; verify source applicability, license, target roles, geometry and constraints. Do not copy coordinates/copper blindly."
        if args.output:
            with Path(args.output).open("x",encoding="utf-8") as f:
                json.dump(result,f,indent=2,ensure_ascii=False); f.write("\n")
            print(json.dumps(dict(output=args.output,catalog_id=result["catalog_id"],package_id=result["package_id"])))
        else:
            print(json.dumps(result,indent=2,ensure_ascii=False))
        return 0
    except (OSError, ValueError, TypeError, KeyError, ImportError) as exc:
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
