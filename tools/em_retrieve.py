#!/usr/bin/env python3
"""Deterministic, compact retrieval of electromechanical patterns.

Only pattern metadata and compact evidence are loaded.  Full scene JSON and
full CAD files are not required for a normal query.  PCB geometry excerpts are
delegated to the existing kicad-scene CLI when ``--geometry`` is requested.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ROOT / "electromechanical" / "patterns"
INDEX = PATTERNS / "index.json"


def load_patterns() -> list[dict]:
    patterns = []
    for path in sorted(PATTERNS.glob("*/*/pattern.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        data["_path"] = path
        data["_dir"] = path.parent
        patterns.append(data)
    return patterns


def searchable(pattern: dict) -> str:
    values = []
    for key in ("id", "slug", "title", "domain", "engineering_principle", "status"):
        values.append(str(pattern.get(key, "")))
    for key in ("mechanism", "circuit_function", "signal_class", "materials", "manufacturing",
                "joint_type", "design_stage", "constraints"):
        values.extend(str(item) for item in pattern.get(key, []))
    for variant in pattern.get("variants", {}).values():
        values.append(str(variant))
    return " ".join(values).lower()


def matches(pattern: dict, args) -> bool:
    tests = {
        "mechanism": args.mechanism,
        "circuit": args.circuit,
        "signal": args.signal,
        "material": args.material,
        "process": args.process,
        "joint": args.joint,
        "stage": args.stage,
        "constraint": args.constraint,
    }
    text = searchable(pattern)
    for value in tests.values():
        if value and value.lower() not in text:
            return False
    if args.id and pattern.get("id", "").lower() != args.id.lower():
        return False
    if args.status and pattern.get("status", "").lower() != args.status.lower():
        return False
    return True


def compact(pattern: dict, with_evidence: bool) -> str:
    lines = [f"{pattern['id']} {pattern['slug']} [{pattern['domain']}, {pattern['status']}]",
             f"  {pattern['title']}",
             f"  principle: {pattern['engineering_principle']}"]
    variants = pattern.get("variants", {})
    for role in ("recommended", "counterexample"):
        item = variants.get(role)
        if item:
            detail = item.get("difference") or item.get("assembly") or item.get("manufacturing") or ""
            if not detail:
                detail = ", ".join(f"{key}={value}" for key, value in item.items()
                                   if not isinstance(value, (dict, list)))
            lines.append(f"  {role}: {item.get('name', '')} {detail}".rstrip())
    if with_evidence:
        evidence = pattern.get("numerical_evidence", {})
        if evidence:
            lines.append(f"  evidence: {evidence.get('class', '')}")
            highlights = evidence.get("highlights", {})
            for key, value in list(highlights.items())[:4]:
                lines.append(f"    {key}: {value}")
    limits = pattern.get("limitations", [])
    if limits:
        lines.append(f"  limit: {limits[0]}")
    return "\n".join(lines)


def geometry_excerpt(pattern: dict) -> str:
    native = pattern.get("native", {})
    if "variants" in native:
        board = None
        for item in native["variants"].values():
            candidate = pattern["_dir"] / item.get("board", "")
            if candidate.is_file():
                board = candidate
                break
        if board:
            result = subprocess.run(
                [sys.executable, "-m", "kicad_scene", "map", str(board), "--width", "54"],
                capture_output=True, text=True, timeout=120,
            )
            return result.stdout.strip() or result.stderr.strip()
    if "cad" in native:
        lines = ["mechanical assembly summary:"]
        for role, rel in native["cad"].items():
            path = pattern["_dir"] / rel
            if path.is_file():
                lines.append(f"  {role}: {path.name} ({path.stat().st_size} bytes)")
        return "\n".join(lines)
    return "no compact native geometry excerpt available"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--id")
    parser.add_argument("--mechanism")
    parser.add_argument("--circuit")
    parser.add_argument("--signal")
    parser.add_argument("--material")
    parser.add_argument("--process")
    parser.add_argument("--joint")
    parser.add_argument("--stage")
    parser.add_argument("--constraint")
    parser.add_argument("--status")
    parser.add_argument("--limit", type=int, default=5)
    parser.add_argument("--evidence", action="store_true")
    parser.add_argument("--geometry", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    patterns = [p for p in load_patterns() if matches(p, args)][: args.limit]
    if args.json:
        payload = []
        for pattern in patterns:
            item = {key: pattern[key] for key in
                    ("id", "slug", "title", "domain", "status", "engineering_principle", "mechanism",
                     "circuit_function", "signal_class", "materials", "manufacturing", "joint_type",
                     "design_stage", "constraints", "variants", "limitations") if key in pattern}
            item["numerical_evidence"] = pattern.get("numerical_evidence", {})
            if args.geometry:
                item["geometry_excerpt"] = geometry_excerpt(pattern)
            payload.append(item)
        print(json.dumps(payload, indent=2))
        return 0
    if not patterns:
        print("no matching patterns")
        return 0
    for index, pattern in enumerate(patterns):
        if index:
            print()
        print(compact(pattern, args.evidence))
        if args.geometry:
            print(geometry_excerpt(pattern))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
