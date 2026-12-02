#!/usr/bin/env python3
"""Check that committed electromechanical evidence is traceable and labelled."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ELECTRO = ROOT / "electromechanical"
INDEX = ELECTRO / "evidence-index.json"

REQUIRED = ("schema", "pattern", "status")
SIMULATION_CLASSES = (
    "simulation", "full_wave", "four_port", "observed_geometry",
)


def valid_number(value) -> bool:
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, list):
        return all(valid_number(item) for item in value)
    if isinstance(value, dict):
        return all(valid_number(item) for item in value.values())
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    errors = []
    records = []
    for path in sorted(ELECTRO.rglob("*.json")):
        if path.name in ("pattern.json", "index.json", "m01_cad.json", "m02_cad.json",
                         "m03_cad.json", "m03_enclosure.json", "slicer_evidence.json",
                         "m03_interface.json", "scoring.schema.json", "results.json"):
            continue
        if "evidence" not in path.parts and "benchmark" not in path.parts:
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            errors.append(f"{path}: invalid JSON: {exc}")
            continue
        if not isinstance(data, dict):
            continue
        if "evidence_class" in data or data.get("schema") in ("em-evidence/1", "em-slicer/1", "em-assembly/1"):
            for key in REQUIRED:
                if key not in data:
                    errors.append(f"{path}: missing {key}")
            if not valid_number(data):
                errors.append(f"{path}: non-finite number")
            if "evidence_class" in data and not any(
                token in data["evidence_class"] for token in SIMULATION_CLASSES
            ):
                errors.append(f"{path}: evidence class is not recognised")
            records.append({
                "file": str(path.relative_to(ROOT)),
                "pattern": data.get("pattern"),
                "schema": data.get("schema"),
                "status": data.get("status"),
                "evidence_class": data.get("evidence_class"),
            })
    if args.json:
        print(json.dumps({"errors": errors, "records": records}, indent=2))
    else:
        print(f"evidence_files={len(records)} errors={len(errors)}")
        for error in errors:
            print(error, file=sys.stderr)
    if not errors:
        INDEX.write_text(json.dumps({"schema": "em-evidence-index/1", "count": len(records),
                                     "records": records}, indent=2) + "\n", encoding="utf-8")
    return 1 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
