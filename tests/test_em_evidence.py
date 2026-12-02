from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import em_evidence  # noqa: E402


def write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def sha(path: Path) -> str:
    return em_evidence.sha256(path)


def refresh(tmp_path: Path, entry: dict) -> None:
    files = em_evidence.collect_inputs(tmp_path, entry)
    entry["input_paths"] = [em_evidence.posix(tmp_path, path) for path in files]
    entry["input_fingerprint"] = em_evidence.fingerprint(files, tmp_path)


def fixture(tmp_path: Path):
    pattern_dir = tmp_path / "patterns" / "P"
    pattern_dir.mkdir(parents=True)
    board = pattern_dir / "board.kicad_pcb"
    board.write_text("(kicad_pcb)\n", encoding="utf-8")
    write_json(pattern_dir / "drc.json", {
        "$schema": "https://schemas.kicad.org/drc.v1.json",
        "coordinate_units": "mm",
        "kicad_version": "10.0.8",
        "source": "board.kicad_pcb",
        "violations": [],
        "unconnected_items": [],
        "schematic_parity": [],
    })
    write_json(pattern_dir / "evidence.json", {
        "schema": "em-evidence/1",
        "pattern": "P",
        "status": "complete",
        "evidence_class": "simulation_with_extracted_parameters",
        "value": 5.0,
    })
    write_json(pattern_dir / "pattern.json", {
        "schema": "em-pattern/1",
        "id": "P",
        "status": "validated",
        "native": {"board": "board.kicad_pcb"},
        "generators": [],
        "numerical_evidence": {"file": "evidence.json"},
        "validation": {
            "status": "validated",
            "checks": [{"name": "DRC", "result": "pass"}],
        },
    })
    entry = {
        "pattern": "patterns/P/pattern.json",
        "gate": "validated",
        "evidence": "patterns/P/evidence.json",
        "required_checks": ["native_drc", "simulation"],
        "checks": {
            "native_drc": {
                "status": "passed",
                "evidence_class": "native_observation",
                "reports": [{
                    "path": "patterns/P/drc.json",
                    "kind": "drc",
                    "violations": 0,
                    "unconnected": 0,
                    "parity": 0,
                    "geometry": "patterns/P/board.kicad_pcb",
                    "geometry_sha256": sha(board),
                }],
            },
            "simulation": {
                "status": "passed",
                "evidence_class": "simulation_with_extracted_parameters",
                "evidence": ["patterns/P/evidence.json"],
                "required_keys": ["value"],
                "assertions": [{"path": "value", "min": 1.0}],
            },
        },
        "inputs": [],
    }
    refresh(tmp_path, entry)
    return entry, pattern_dir


def errors_for(tmp_path: Path, entry: dict, strict: bool = False) -> list[str]:
    errors: list[str] = []
    em_evidence.validate_pattern(tmp_path, "P", entry, strict, errors)
    return errors


def test_fixture_passes(tmp_path):
    entry, _ = fixture(tmp_path)
    assert errors_for(tmp_path, entry) == []


def test_missing_required_check(tmp_path):
    entry, _ = fixture(tmp_path)
    entry["checks"].pop("simulation")
    errors = errors_for(tmp_path, entry)
    assert any("missing required check simulation" in error for error in errors)


def test_stale_geometry_fingerprint(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    (pattern_dir / "board.kicad_pcb").write_text("(kicad_pcb changed)\n", encoding="utf-8")
    errors = errors_for(tmp_path, entry)
    assert any("stale input fingerprint" in error for error in errors)


def test_nonfinite_evidence(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    data = json.loads((pattern_dir / "evidence.json").read_text(encoding="utf-8"))
    data["value"] = float("nan")
    write_json(pattern_dir / "evidence.json", data)
    errors = errors_for(tmp_path, entry)
    assert any("non-finite number" in error for error in errors)


def test_missing_evidence_file(tmp_path):
    entry, _ = fixture(tmp_path)
    entry["checks"]["simulation"]["evidence"] = ["patterns/P/missing.json"]
    errors = errors_for(tmp_path, entry)
    assert any("missing evidence patterns/P/missing.json" in error for error in errors)


def test_failed_solver_claimed_passed(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    data = json.loads((pattern_dir / "evidence.json").read_text(encoding="utf-8"))
    data["status"] = "failed"
    write_json(pattern_dir / "evidence.json", data)
    errors = errors_for(tmp_path, entry)
    assert any("contradicts evidence status" in error for error in errors)


def test_missing_drc_collection(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    data = json.loads((pattern_dir / "drc.json").read_text(encoding="utf-8"))
    data.pop("unconnected_items")
    write_json(pattern_dir / "drc.json", data)
    errors = errors_for(tmp_path, entry)
    assert any("no unconnected_items collection" in error for error in errors)


def test_expected_defect_mismatch(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    write_json(pattern_dir / "erc.json", {
        "$schema": "https://schemas.kicad.org/erc.v1.json",
        "coordinate_units": "mm",
        "kicad_version": "10.0.8",
        "source": "board.kicad_sch",
        "sheets": [{
            "path": "/",
            "violations": [{"type": "isolated_pin_label", "severity": "warning"}],
        }],
    })
    entry["checks"]["native_erc"] = {
        "status": "passed",
        "evidence_class": "native_observation",
        "reports": [{"path": "patterns/P/erc.json", "kind": "erc", "violations": 0}],
        "expected_defects": [{
            "report": "patterns/P/erc.json",
            "type": "isolated_pin_label",
            "count": 2,
            "reason": "fixture",
        }],
    }
    entry["required_checks"].append("native_erc")
    errors = errors_for(tmp_path, entry)
    assert any("expected 2" in error for error in errors)


def test_assembly_motion_claimed_passed(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    write_json(pattern_dir / "assembly.json", {
        "schema": "em-assembly/1",
        "pattern": "P",
        "status": "complete",
        "assembly_motion": [{"extra_z_mm": 5.0, "base_interference_mm3": 14.0}],
    })
    entry["checks"]["assembly"] = {
        "status": "passed",
        "evidence_class": "native_observation",
        "evidence": ["patterns/P/assembly.json"],
        "kind": "assembly_motion",
        "tolerance_mm3": 0.001,
    }
    entry["required_checks"].append("assembly")
    errors = errors_for(tmp_path, entry)
    assert any("status passed but assembly motion reaches" in error for error in errors)


def test_validated_with_blocked_check(tmp_path):
    entry, _ = fixture(tmp_path)
    entry["checks"]["simulation"]["status"] = "blocked"
    entry["checks"]["simulation"]["notes"] = "solver unavailable"
    errors = errors_for(tmp_path, entry)
    assert any("contradicts checks" in error for error in errors)


def test_strict_rejects_partial(tmp_path):
    entry, pattern_dir = fixture(tmp_path)
    entry["checks"]["simulation"]["status"] = "pending"
    entry["checks"]["simulation"]["notes"] = "pending solver run"
    entry["gate"] = "partial"
    pattern = json.loads((pattern_dir / "pattern.json").read_text(encoding="utf-8"))
    pattern["status"] = "partial"
    pattern["validation"]["status"] = "partial"
    write_json(pattern_dir / "pattern.json", pattern)
    refresh(tmp_path, entry)
    errors = errors_for(tmp_path, entry, strict=True)
    assert not any("does not match gate" in error for error in errors)
    assert any("strict completion requires validated" in error for error in errors)


def test_fingerprint_normalizes_line_endings(tmp_path):
    lf = tmp_path / "lf.txt"
    crlf = tmp_path / "crlf.txt"
    lf.write_bytes(b"line one\nline two\n")
    crlf.write_bytes(b"line one\r\nline two\r\n")
    assert em_evidence.sha256(lf) == em_evidence.sha256(crlf)


def test_fingerprint_normalizes_json(tmp_path):
    one = tmp_path / "one.json"
    two = tmp_path / "two.json"
    one.write_text('{"a": 1, "b": [2, 3]}\n', encoding="utf-8")
    two.write_text('{\r\n  "b": [2, 3],\r\n  "a": 1\r\n}\r\n', encoding="utf-8")
    assert em_evidence.sha256(one) == em_evidence.sha256(two)


def test_collect_inputs_recurses_native_directory(tmp_path):
    pattern_dir = tmp_path / "patterns" / "P"
    (pattern_dir / "cad").mkdir(parents=True)
    (pattern_dir / "cad" / "a.step").write_text("a", encoding="utf-8")
    write_json(pattern_dir / "pattern.json", {
        "schema": "em-pattern/1",
        "id": "P",
        "status": "partial",
        "native": {"cad": "cad"},
        "generators": [],
        "validation": {"status": "partial", "checks": [{"name": "x", "result": "y"}]},
    })
    entry = {"pattern": "patterns/P/pattern.json", "inputs": []}
    files = em_evidence.collect_inputs(tmp_path, entry)
    assert "a.step" in {path.name for path in files}
    nested = pattern_dir / "cad" / "nested"
    nested.mkdir()
    (nested / "b.step").write_text("b", encoding="utf-8")
    files = em_evidence.collect_inputs(tmp_path, entry)
    assert "b.step" in {path.name for path in files}


def test_contract_declares_fingerprint_algorithm():
    contract = json.loads(
        (ROOT / "electromechanical" / "evidence-contract.json").read_text(encoding="utf-8")
    )
    assert contract["fingerprint_algorithm"] == em_evidence.FINGERPRINT_ALGORITHM


def test_committed_contract_gates():
    contract = json.loads(
        (ROOT / "electromechanical" / "evidence-contract.json").read_text(encoding="utf-8")
    )
    gates = {key: value["gate"] for key, value in contract["patterns"].items()}
    assert gates == {
        "P01": "validated",
        "P03": "partial",
        "P05": "blocked",
        "P11": "validated",
        "M01": "partial",
        "M02": "validated",
        "M03": "validated",
    }
