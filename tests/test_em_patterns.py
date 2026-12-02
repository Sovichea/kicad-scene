from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import em_patterns  # noqa: E402
import em_retrieve  # noqa: E402


def test_pattern_metadata_validates():
    files = sorted(em_patterns.PATTERNS.glob("*/*/pattern.json"))
    assert len(files) >= 5
    ids = set()
    for path in files:
        pattern, errors = em_patterns.validate_one(path)
        assert not errors, errors
        assert pattern["id"] not in ids
        ids.add(pattern["id"])


def test_retrieval_is_deterministic():
    first = subprocess.run([sys.executable, str(ROOT / "tools" / "em_retrieve.py"),
                            "--mechanism", "decoupling", "--json"],
                           capture_output=True, text=True, check=True)
    second = subprocess.run([sys.executable, str(ROOT / "tools" / "em_retrieve.py"),
                             "--mechanism", "decoupling", "--json"],
                            capture_output=True, text=True, check=True)
    assert first.stdout == second.stdout
    payload = json.loads(first.stdout)
    assert payload[0]["id"] == "P01"


def test_retrieval_filters_by_material():
    patterns = [p for p in em_retrieve.load_patterns()
                if em_retrieve.matches(p, type("Args", (), {
                    "mechanism": None, "circuit": None, "signal": None, "material": "PETG",
                    "process": None, "joint": None, "stage": None, "constraint": None,
                    "id": None, "status": None,
                })())]
    assert {p["id"] for p in patterns} >= {"M01", "M02", "M03"}
