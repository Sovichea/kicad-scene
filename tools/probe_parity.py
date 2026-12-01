"""Compare a probe with an equivalent native pcbnew modification.

Run with KiCad's bundled Python:

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py \
        --board demo/brd4270b/brd4270b.kicad_pcb --ref C12 --at 55,40

The board is copied to a temporary file, modified with pcbnew, reloaded and
linted.  The probe result must match that independent native result.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pcbnew  # noqa: E402

from kicad_scene import pcb, probe, project, rules, select  # noqa: E402


def options_for(path: Path) -> rules.Options:
    values, _, _, _ = project.design_rules(path)
    options = rules.Options()
    for key, value in values.items():
        setattr(options, key, value)
    return options


def summary(findings) -> dict:
    result = {}
    for finding in findings:
        result[finding.id] = {
            "rule": finding.rule,
            "severity": finding.severity,
            "measured": finding.measured,
            "uids": sorted(finding.uids),
        }
    return result


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--board", required=True)
    parser.add_argument("--ref", required=True)
    parser.add_argument("--at", required=True)
    parser.add_argument("--rotation", type=float, default=0.0)
    parser.add_argument("--output")
    args = parser.parse_args(argv)

    source_path = Path(args.board).resolve()
    at = tuple(float(value) for value in args.at.split(","))
    options = options_for(source_path)
    source = pcb.load(source_path)
    rules.lint(source, options)
    target = select.resolve_item(source, args.ref)
    prediction = probe.probe(source, target, at=at, rotation=args.rotation, options=options)

    board = pcbnew.LoadBoard(str(source_path))
    footprint = next((item for item in board.GetFootprints() if item.GetReference() == args.ref.split(".")[0]), None)
    if footprint is None:
        raise SystemExit(f"native footprint {args.ref} not found")
    footprint.SetPosition(pcbnew.VECTOR2I_MM(at[0], at[1]))
    footprint.SetOrientationDegrees(args.rotation)
    with tempfile.TemporaryDirectory() as directory:
        native_path = Path(directory) / "native.kicad_pcb"
        pcbnew.SaveBoard(str(native_path), board)
        native = pcb.load(native_path)
        rules.lint(native, options)

    predicted = summary(prediction.modified.findings)
    actual = summary(native.findings)
    missing = sorted(set(predicted) - set(actual))
    extra = sorted(set(actual) - set(predicted))
    mismatched = []
    for key in sorted(set(predicted) & set(actual)):
        if predicted[key]["measured"] != actual[key]["measured"]:
            mismatched.append((key, predicted[key]["measured"], actual[key]["measured"]))

    result = {
        "board": str(source_path),
        "ref": args.ref,
        "at": list(at),
        "rotation": args.rotation,
        "predicted_findings": len(predicted),
        "native_findings": len(actual),
        "missing_from_native": missing,
        "extra_in_native": extra,
        "measurement_mismatches": mismatched,
        "ok": not missing and not extra and not mismatched,
    }
    text = json.dumps(result, indent=1)
    if args.output:
        Path(args.output).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
