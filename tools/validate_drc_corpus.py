"""Run standalone DRC over a selected board corpus.

The corpus is a list of projects, boards or pcb-geometry JSON files. KiCad is
not required. Each entry records status, coverage, findings by rule and time.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import time

from kicad_scene import drc


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="+", type=Path)
    parser.add_argument("--manufacturer")
    parser.add_argument("--profile")
    parser.add_argument("--stackup")
    parser.add_argument("--dataset", type=Path)
    parser.add_argument("--refill-zones", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    rows = []
    failed = False
    for path in args.inputs:
        started = time.perf_counter()
        report = drc.check(
            path,
            manufacturer_name=args.manufacturer,
            profile_id=args.profile,
            stackup_id=args.stackup,
            dataset_path=args.dataset,
            refill_zones=args.refill_zones,
        )
        elapsed = time.perf_counter() - started
        counts = Counter(finding["rule"] for finding in report["findings"])
        row = {
            "input": str(path),
            "status": report["status"],
            "findings": report["summary"]["findings"],
            "errors": report["summary"]["errors"],
            "warnings": report["summary"]["warnings"],
            "rules": dict(sorted(counts.items())),
            "pads": report["summary"]["pads"],
            "tracks": report["summary"]["tracks"],
            "vias": report["summary"]["vias"],
            "open_nets": report["summary"]["open_nets"],
            "shorts": report["summary"]["shorts"],
            "unsupported": report["coverage"]["unsupported"],
            "seconds": round(elapsed, 3),
        }
        if report["status"] != "clean":
            failed = True
        rows.append(row)
    payload = {
        "schema": "kicad-scene-drc-corpus/1",
        "status": "pass" if not failed else "fail",
        "boards": len(rows),
        "findings": sum(row["findings"] for row in rows),
        "seconds": round(sum(row["seconds"] for row in rows), 3),
        "results": rows,
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
