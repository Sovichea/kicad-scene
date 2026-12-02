#!/usr/bin/env python3
"""Validate electromechanical pattern metadata and build a compact index."""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ROOT / "electromechanical" / "patterns"
INDEX = PATTERNS / "index.json"

REQUIRED = (
    "schema", "id", "slug", "title", "domain", "version", "status",
    "engineering_principle", "mechanism", "sources", "native", "generators",
    "variants", "variables", "controls", "assumptions", "geometry_observations",
    "simulation_inputs", "numerical_evidence", "limitations", "validation",
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def iter_native_paths(pattern: dict):
    native = pattern.get("native", {})
    for group in native.values():
        if isinstance(group, dict):
            for value in group.values():
                if isinstance(value, str):
                    yield value
        elif isinstance(group, str):
            yield group


def validate_one(path: Path) -> tuple[dict, list[str]]:
    errors = []
    try:
        pattern = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {}, [f"{path}: invalid JSON: {exc}"]
    for key in REQUIRED:
        if key not in pattern:
            errors.append(f"{path}: missing {key}")
    if pattern.get("schema") != "em-pattern/1":
        errors.append(f"{path}: unexpected schema {pattern.get('schema')!r}")
    validation = pattern.get("validation", {})
    allowed = {"validated", "partial", "blocked", "pending", "illustrative"}
    if validation.get("status") not in allowed:
        errors.append(f"{path}: invalid validation status {validation.get('status')!r}")
    if validation.get("status") != pattern.get("status"):
        errors.append(
            f"{path}: validation status {validation.get('status')!r} "
            f"does not match pattern status {pattern.get('status')!r}"
        )
    if not validation.get("checks"):
        errors.append(f"{path}: validation has no checks")
    for rel in iter_native_paths(pattern):
        candidate = path.parent / rel
        if not candidate.exists():
            errors.append(f"{path}: missing native file {rel}")
    generators = pattern.get("generators", [])
    for rel in generators:
        if not (path.parent / rel).is_file():
            errors.append(f"{path}: missing generator {rel}")
    evidence = pattern.get("numerical_evidence", {})
    evidence_file = evidence.get("file")
    if pattern.get("status", "").startswith("validated") and not evidence_file:
        errors.append(f"{path}: validated pattern has no numerical_evidence.file")
    if evidence_file and not (path.parent / evidence_file).is_file() and pattern.get("status", "").startswith("validated"):
        errors.append(f"{path}: missing evidence {evidence_file}")
    text = path.read_text(encoding="utf-8")
    if "\u2014" in text:
        errors.append(f"{path}: em dash is not permitted")
    return pattern, errors


def build_index(patterns: list[tuple[Path, dict]]) -> dict:
    entries = []
    for path, pattern in sorted(patterns, key=lambda item: item[1].get("id", "")):
        entry = {
            "id": pattern.get("id"),
            "slug": pattern.get("slug"),
            "title": pattern.get("title"),
            "domain": pattern.get("domain"),
            "status": pattern.get("status"),
            "mechanism": pattern.get("mechanism", []),
            "circuit_function": pattern.get("circuit_function", []),
            "signal_class": pattern.get("signal_class", []),
            "materials": pattern.get("materials", []),
            "manufacturing": pattern.get("manufacturing", []),
            "joint_type": pattern.get("joint_type", []),
            "design_stage": pattern.get("design_stage", []),
            "constraints": pattern.get("constraints", []),
            "path": path.relative_to(ROOT).as_posix(),
            "fingerprint_sha256": sha256(path),
        }
        entries.append(entry)
    return {"schema": "em-pattern-index/1", "count": len(entries), "patterns": entries}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-index", action="store_true")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    files = sorted(PATTERNS.glob("*/*/pattern.json"))
    errors = []
    loaded = []
    seen = set()
    for path in files:
        pattern, item_errors = validate_one(path)
        errors.extend(item_errors)
        if pattern:
            pattern_id = pattern.get("id")
            if pattern_id in seen:
                errors.append(f"{path}: duplicate id {pattern_id}")
            seen.add(pattern_id)
            loaded.append((path, pattern))
    if not files:
        errors.append("no pattern.json files found")
    index = build_index(loaded)
    if args.write_index and not errors:
        INDEX.write_text(json.dumps(index, indent=2) + "\n", encoding="utf-8")
    if args.json:
        print(json.dumps({"errors": errors, "index": index}, indent=2))
    else:
        print(f"patterns={len(files)} ids={len(seen)} errors={len(errors)}")
        for error in errors:
            print(error, file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
