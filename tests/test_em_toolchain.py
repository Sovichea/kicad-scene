from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import em_toolchain


def test_profiles_cover_required_capabilities():
    assert "review" in em_toolchain.PROFILES
    assert "electronics" in em_toolchain.PROFILES
    assert "mechanical" in em_toolchain.PROFILES
    assert "print" in em_toolchain.PROFILES
    assert "circuit" in em_toolchain.PROFILES
    assert "em" in em_toolchain.PROFILES
    assert "structural" in em_toolchain.PROFILES


def test_doctor_is_json_safe():
    report = em_toolchain.doctor(em_toolchain.DEFAULT_ROOT, ["review"])
    assert report["schema"] == "em-toolchain/1"
    assert "profiles" in report and "tools" in report
    json.dumps(report)


def test_skill_manifest_and_install_round_trip(tmp_path):
    destination = tmp_path / "skills"
    manifest = em_toolchain.skill_manifest()
    assert manifest["skill_count"] == 20
    result = em_toolchain.skills_install(destination)
    assert result["status"] == "installed"
    assert (destination / "kicad-optimizer" / "SKILL.md").is_file()
    check = em_toolchain.skills_check(destination)
    assert check["ready"] is True
    assert not check["missing"]
    removed = em_toolchain.skills_uninstall(destination)
    assert removed["status"] == "removed"
    assert not destination.exists() or not (destination / "kicad-layout").exists()
    assert not (destination / "kicad-optimizer").exists()


def test_skill_conflict_is_not_overwritten(tmp_path):
    destination = tmp_path / "skills"
    destination.mkdir()
    (destination / "kicad-layout").mkdir()
    (destination / "kicad-layout" / "SKILL.md").write_text("local\n", encoding="utf-8")
    result = em_toolchain.skills_install(destination)
    assert result["status"] == "conflict"
    assert (destination / "kicad-layout" / "SKILL.md").read_text(encoding="utf-8") == "local\n"


def test_lock_contains_pinned_hashes():
    lock = json.loads(em_toolchain.LOCK_PATH.read_text(encoding="utf-8"))
    assert lock["schema"] == "em-toolchain-lock/1"
    for name in ("ngspice", "slicer", "openems"):
        assert len(lock["tools"][name]["sha256"]) == 64
