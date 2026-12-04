"""Acceptance policy for the independent workflow's native gate."""
import importlib.util
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / "tools" / "validate_independent_workflow.py"
SPEC = importlib.util.spec_from_file_location("validate_independent_workflow", TOOL)
WORKFLOW = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(WORKFLOW)


def test_advisory_native_warnings_pass():
    result = WORKFLOW._native_result({
        "violations": [
            {"type": "silk_over_copper", "severity": "warning"},
            {"type": "copper_sliver", "severity": "warning"},
        ],
        "unconnected_items": [],
    })
    assert result["status"] == "pass"


def test_missing_native_collection_fails():
    result = WORKFLOW._native_result({"violations": []})
    assert result["status"] == "failed"
    assert "missing" in result["reason"]


def test_invalid_native_collection_type_fails():
    result = WORKFLOW._native_result({"violations": {}, "unconnected_items": []})
    assert result["status"] == "failed"
    assert "not a list" in result["reason"]


def test_invalid_native_violation_item_fails():
    result = WORKFLOW._native_result({
        "violations": [{"description": "missing type"}],
        "unconnected_items": [],
    })
    assert result["status"] == "failed"
    assert "no type" in result["reason"]


def test_native_erc_missing_or_invalid_collections_fail():
    assert WORKFLOW._native_erc_result({})["status"] == "failed"
    assert WORKFLOW._native_erc_result({"sheets": []})["status"] == "failed"
    assert WORKFLOW._native_erc_result({"sheets": {}})["status"] == "failed"
    assert WORKFLOW._native_erc_result({"sheets": [{}]})["status"] == "failed"
    assert WORKFLOW._native_erc_result({"sheets": [{"violations": {}}]})["status"] == "failed"


def test_native_erc_rejects_unexpected_warning_types():
    result = WORKFLOW._native_erc_result({
        "sheets": [{"violations": [{
            "type": "lib_symbol_mismatch", "severity": "warning",
        }]}],
    })
    assert result["status"] == "failed"


def test_native_erc_nonzero_status_fails():
    result = WORKFLOW._native_erc_result({
        "sheets": [{"violations": []}],
    }, 1)
    assert result["status"] == "failed"


def test_unexpected_native_error_fails_even_with_zero_unconnected():
    result = WORKFLOW._native_result({
        "violations": [{"type": "clearance", "severity": "error"}],
        "unconnected_items": [],
    })
    assert result["status"] == "failed"
    assert "unexpected" in result["reason"]


def test_unconnected_native_items_fail():
    result = WORKFLOW._native_result({
        "violations": [],
        "unconnected_items": [{"description": "missing"}],
    })
    assert result["status"] == "failed"
    assert "unconnected" in result["reason"]


def test_native_nonzero_status_fails():
    result = WORKFLOW._native_result({"violations": [], "unconnected_items": []}, 1)
    assert result["status"] == "failed"


def test_missing_native_executable_fails():
    result = WORKFLOW._native_acceptance(Path("does-not-exist-kicad-cli"), Path("board.kicad_pcb"))
    assert result["status"] == "failed"
    assert "execution failed" in result["reason"]
