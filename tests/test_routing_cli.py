"""Installed-style CLI routing and production dependency boundaries."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_route_cli_writes_candidate_and_compact_report(tmp_path):
    output = tmp_path / "routed.json"
    report = tmp_path / "report.json"
    run = subprocess.run(
        [sys.executable, "-m", "kicad_scene", "route",
         str(ROOT / "tests/fixtures/routing/generic_fixture.json"),
         "--intent", str(ROOT / "tests/fixtures/routing/generic_intent.json"),
         "-o", str(output), "--report", str(report),
         "--format", "json", "--backend", "bounded", "--no-verify"],
        cwd=ROOT, capture_output=True, text=True, timeout=300, check=False,
    )
    assert run.returncode == 0, run.stderr
    candidate = json.loads(output.read_text(encoding="utf-8"))
    assert len(candidate["tracks"]) >= 1
    value = json.loads(report.read_text(encoding="utf-8"))
    assert value["status"] == "accepted"
    assert value["completed_links"] == value["required_links"] == 1
    assert value["candidate_digest"]
    assert value["kernel"]["status"] == "available"
    assert value["backend"] == "bounded"


def test_route_cli_rejects_overwriting_input(tmp_path):
    source = ROOT / "tests/fixtures/routing/generic_fixture.json"
    run = subprocess.run(
        [sys.executable, "-m", "kicad_scene", "route", str(source),
         "--intent", str(ROOT / "tests/fixtures/routing/generic_intent.json"),
         "-o", str(source), "--backend", "bounded", "--no-verify"],
        cwd=ROOT, capture_output=True, text=True, timeout=120, check=False,
    )
    assert run.returncode == 2
    assert "must not overwrite" in run.stderr


def test_production_python_does_not_import_experiments():
    offenders = []
    for path in (ROOT / "src").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if "experiments/" in text or "experiments\\" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []


def test_production_javascript_does_not_import_experiments():
    offenders = []
    for path in (ROOT / "packages").rglob("*"):
        if path.suffix not in {".js", ".mjs", ".ts"} or not path.is_file():
            continue
        text = path.read_text(encoding="utf-8")
        if "experiments/" in text or "experiments\\" in text:
            offenders.append(str(path.relative_to(ROOT)))
    assert offenders == []
