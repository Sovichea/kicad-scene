"""Focused tests for the read-only native-copper turn witness experiment."""
import importlib.util
import json
from pathlib import Path

import pytest

PATH = (Path(__file__).resolve().parents[1] / "experiments" / "external-autorouter"
        / "group_turn_clearance.py")
SPEC = importlib.util.spec_from_file_location("group_turn_clearance", PATH)
turn = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(turn)


def pcb(tmp_path, name, tracks):
    path = tmp_path / (name + ".kicad_pcb")
    segments = [
        f'(segment (start 10 {y}) (end 20 {y}) (width 0.2) '
        f'(layer "{layer}") (net "{net}") '
        f'(uuid "12345678-9abc-4def-8000-{ident:012d}"))'
        for ident, y, layer, net in tracks
    ]
    path.write_text(
        '(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal) (31 "B.Cu" signal)) '
        + " ".join(segments) + ")",
        encoding="utf-8",
    )
    return path


def cli(baseline, candidate):
    return turn.main([str(baseline), str(candidate), "--layer", "F.Cu",
                      "--net", "/A", "--net", "/B", "--minimum-mm", ".15"])


@pytest.mark.parametrize(("spacing", "failed"), [(.34, True), (.35, False), (.36, False)])
def test_native_edges_and_threshold(tmp_path, capsys, spacing, failed):
    base = pcb(tmp_path, "before", [(1, 9, "F.Cu", "/A"), (2, 11, "F.Cu", "/B")])
    candidate = pcb(tmp_path, "after", [
        (1, 10, "F.Cu", "/A"), (2, 10 + spacing, "F.Cu", "/B"),
        (3, 10, "B.Cu", "/Other"),
    ])
    assert cli(base, candidate) == int(failed)
    report = json.loads(capsys.readouterr().out)
    assert report["changed_tracks"] == 2
    witness, = report["witnesses"]
    assert witness["below_threshold"] is failed
    assert witness["clearance_mm"] == pytest.approx(spacing - .2)
    a, b = witness["items"]
    assert [(a["net"], a["kind"]), (b["net"], b["kind"])] == [("/A", "track"), ("/B", "track")]
    ax, ay = a["point_mm"]
    bx, by = b["point_mm"]
    assert ax == pytest.approx(bx)
    assert ay == pytest.approx(10.1)
    assert by == pytest.approx(10 + spacing - .1)


def test_no_foreign_copper_on_selected_layer_is_not_a_pass(tmp_path, capsys):
    base = pcb(tmp_path, "before", [(1, 9, "F.Cu", "/A"), (2, 11, "B.Cu", "/B")])
    candidate = pcb(tmp_path, "after", [(1, 10, "F.Cu", "/A"), (2, 10.35, "B.Cu", "/B")])
    with pytest.raises(SystemExit) as err:
        cli(base, candidate)
    assert err.value.code == 2
    assert "no changed tracks on F.Cu for /B" in capsys.readouterr().err


def test_unchanged_scope_is_not_a_pass(tmp_path, capsys):
    base = pcb(tmp_path, "before", [(1, 9, "F.Cu", "/A"), (2, 11, "F.Cu", "/B")])
    with pytest.raises(SystemExit) as err:
        cli(base, base)
    assert err.value.code == 2
    assert "no changed tracks on F.Cu for /A, /B" in capsys.readouterr().err
