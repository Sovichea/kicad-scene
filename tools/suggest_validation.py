"""Validate suggestion candidates against a native file reload.

`kicad-scene suggest` validates candidates with the in-memory probe.  This
harness applies each returned candidate to a temporary copy of the KiCad file,
reloads it, lints it, and checks three things:

1. the target finding is gone;
2. no new or worsened error/warning finding appeared;
3. the predicted findings and review classification match the reload.

It also reports rules that were exercised without producing a native-validated
candidate, so unsupported or ineffective rules can be removed from the engine.

Run it with KiCad's bundled Python when the fixture has a PCB:

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/suggest_validation.py \
        --input tests/fixtures/suggest/suggest.kicad_pcb \
        --output outputs/suggest-validation-pcb.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tools"))

import probe_parity as parity  # noqa: E402

from kicad_scene import probe, review as review_mod, rules, suggestion  # noqa: E402


def _change_summary(change) -> dict:
    return {
        "status": change.status,
        "rule": change.rule,
        "severity": change.severity,
        "uids": sorted(change.finding.uids),
        "value": change.value_text(),
    }


def validate_candidate(scene, path: Path, options, finding, candidate) -> dict:
    prediction = probe.probe(scene, candidate.target, at=candidate.at, options=options)
    try:
        native = parity.native_scene(scene, path, options, candidate.target, candidate.at, None)
    except (parity.ParityError, probe.ProbeError) as error:
        return {
            "at": list(candidate.at),
            "ok": False,
            "error": str(error),
        }
    target_resolved = finding.id not in {entry.id for entry in native.findings}
    native_review = review_mod.review(scene, native)
    regressions = [_change_summary(change) for change in native_review.regressions]
    findings = parity.compare_findings(prediction.modified, native)
    classification = parity.compare_classification(prediction, native)
    classification_ok = (
        classification["predicted_counts"] == classification["native_counts"]
        and not classification["missing"]
        and not classification["extra"]
    )
    ok = (
        target_resolved
        and not regressions
        and not findings["missing"]
        and not findings["extra"]
        and not findings["mismatched"]
        and classification_ok
    )
    return {
        "at": list(candidate.at),
        "movement": round(candidate.movement, 4),
        "ok": ok,
        "target_resolved": target_resolved,
        "regressions": regressions,
        "finding_mismatches": findings,
        "classification_ok": classification_ok,
        "classification": classification,
    }


def validate_file(path: Path, limit: int, radius: float, step: float, max_checks: int) -> dict:
    scene = parity.load_scene(path)
    options = parity.options_for(path)
    rules.lint(scene, options)
    findings = [finding for finding in scene.findings if finding.rule in suggestion.SUPPORTED_RULES]
    entries = []
    exercised = set()
    validated_rules = set()
    for finding in findings:
        exercised.add(finding.rule)
        outcome = suggestion.evaluate(
            scene,
            finding,
            options,
            limit=limit,
            radius=radius,
            step=step,
            max_checks=max_checks,
        )
        entry = {
            "finding": finding.id,
            "rule": finding.rule,
            "severity": finding.severity,
            "message": finding.message,
            "status": outcome.status,
            "checks": outcome.checks,
            "budget": outcome.budget,
            "detail": outcome.detail,
            "candidates": [],
        }
        if outcome.status == suggestion.VALIDATED:
            entry["candidates"] = [
                validate_candidate(scene, path, options, finding, candidate) for candidate in outcome.suggestions
            ]
            if any(candidate["ok"] for candidate in entry["candidates"]):
                validated_rules.add(finding.rule)
        entries.append(entry)
    status_counts = {}
    for entry in entries:
        status_counts[entry["status"]] = status_counts.get(entry["status"], 0) + 1
    return {
        "input": str(path),
        "findings": len(findings),
        "status_counts": status_counts,
        "exercised_rules": sorted(exercised),
        "validated_rules": sorted(validated_rules),
        "ineffective_rules": sorted(exercised - validated_rules),
        "unexercised_rules": sorted(suggestion.SUPPORTED_RULES - exercised),
        "ok": all(
            candidate["ok"]
            for entry in entries
            for candidate in entry["candidates"]
        ),
        "entries": entries,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", "--board", "--project", dest="input", required=True)
    parser.add_argument("--limit", type=int, default=3)
    parser.add_argument("--radius", type=float, default=5.0)
    parser.add_argument("--step", type=float, default=1.0)
    parser.add_argument("--max-checks", dest="max_checks", type=int, default=2000)
    parser.add_argument("--output")
    args = parser.parse_args(argv)
    payload = validate_file(Path(args.input).resolve(), args.limit, args.radius, args.step, args.max_checks)
    text = json.dumps(payload, indent=1)
    if args.output:
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(text + "\n", encoding="utf-8", newline="\n")
    print(text)
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
