"""Regression checks for installed-style discovery and skill export."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from kicad_scene import onboarding

ROOT = Path(__file__).resolve().parents[1]


def test_guides_and_skill_export(tmp_path):
    names = onboarding.skill_names()
    assert len(names) == 21
    assert "kicad-scene" in names
    for topic in onboarding.TOPICS:
        assert onboarding.guide(topic).strip()
    destination = tmp_path / "skills"
    first = onboarding.export_skills(destination)
    assert first["status"] == "complete"
    assert first["skill_count"] == 21
    assert (destination / "kicad-scene/references/design.md").is_file()
    assert (destination / "mechanical-sources.md").is_file()
    assert onboarding.export_skills(destination)["written"] == 0
    target = destination / "kicad-scene/SKILL.md"
    target.write_text("local instructions", encoding="utf-8")
    with pytest.raises(ValueError, match="conflicting"):
        onboarding.export_skills(destination)
    assert target.read_text(encoding="utf-8") == "local instructions"


def test_export_conflict_does_not_copy_partial_tree(tmp_path):
    destination = tmp_path / "skills"
    destination.mkdir()
    (destination / "README.md").write_text("other", encoding="utf-8")
    with pytest.raises(ValueError, match="conflicting"):
        onboarding.export_skills(destination)
    assert sorted(p.name for p in destination.iterdir()) == ["README.md"]


def test_cli_discovery_and_guide_from_other_directory(tmp_path):
    result = subprocess.run(
        [sys.executable, "-m", "kicad_scene", "capabilities", "--repo", str(ROOT),
         "--format", "json"], cwd=tmp_path, capture_output=True, text=True,
        timeout=60, check=False,
    )
    assert result.returncode == 0, result.stderr
    report = json.loads(result.stdout)
    assert report["schema"] == "kicad-scene-capabilities/1"
    assert {"route", "erc", "drc", "guide", "skills", "doctor"} <= set(report["commands"])
    routing = report["routing"]
    assert routing["default_backend"] == routing["backend"] == "freerouting"
    assert routing["status"] == routing["freerouting"]["status"]
    assert routing["fallback"] is None
    assert routing["bounded"]["experimental"] is True
    assert routing["bounded"]["command"] == "route --backend bounded"
    assert report["routing"]["probe"] == "python_only"
    assert report["routing"]["native_backend"] == "not_probed"
    assert report["catalog"]["access"] == "not_tested"
    assert report["native_kicad"]["execution"] == "not_tested"
    assert report["skills"]["activation"] == "not_checked"
    result = subprocess.run(
        [sys.executable, "-m", "kicad_scene", "guide", "routing"],
        cwd=tmp_path, capture_output=True, text=True, timeout=60, check=False,
    )
    assert result.returncode == 0, result.stderr
    assert "kicad-scene route" in result.stdout
