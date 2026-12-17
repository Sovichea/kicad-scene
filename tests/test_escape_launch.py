"""Deterministic grouped short-microvia launch candidate tests."""

from copy import deepcopy
from hashlib import sha256
import os
import json
from pathlib import Path

import pytest

from kicad_scene.routing.escape_launch import materialize_candidate, propose
from kicad_scene.pcb_model import load

INTENT = {
    "schema": "pcb-escape-launch/1", "ref": "U2", "pads": ["A26", "A27", "A28"],
    "net_class": "Default", "outward": "west", "trace_width_mm": .082, "clearance_mm": .082,
    "via": {"type": "micro", "span": ["F.Cu", "In1.Cu"], "diameter_mm": .254, "drill_mm": .100},
}


def native(tmp_path):
    src = tmp_path / "placed"; src.mkdir()
    path = src / "probe.kicad_pcb"
    path.with_suffix(".kicad_pro").write_text(
        '{"net_settings":{"classes":[{"name":"Default","clearance":0.082,"track_width":0.082}]}}')
    pads = "\n".join(f'(pad "{n}" smd circle (at 0 {i / 2}) (size 0.254 0.254) '
                     f'(layers "F.Cu" "F.Paste" "F.Mask") (net {i+1} "{n}"))'
                     for i, n in enumerate(INTENT["pads"]))
    path.write_text(f'''(kicad_pcb (version 20241229) (generator pcbnew)
      (general (thickness 1.2))
      (layers (0 "F.Cu" signal) (2 "In1.Cu" signal) (4 "In2.Cu" signal) (31 "B.Cu" signal)
              (44 "Edge.Cuts" user))
      (net 1 "A26") (net 2 "A27") (net 3 "A28")
      (footprint "Placeholder" (layer "F.Cu") (at 5 5)
        (property "Reference" "U2") {pads})
      (gr_rect (start 0 0) (end 10 10) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))
    )
    ''')
    return path


def test_synthesize_from_actual_pad_row_without_input_coordinates(tmp_path):
    src = native(tmp_path)
    r = propose(src, INTENT)
    assert r["status"] == "proposed-local-launch"
    assert r["pad_pitch_mm"] == .5
    assert [m["via"] for m in r["members"]] == [[4.75, 4.75], [4.75, 5.25], [4.75, 5.75]]
    assert [m["handoff"] for m in r["members"]] == [[4.0, 4.75], [4.0, 5.25], [4.0, 5.75]]
    assert r == propose(src, INTENT)


def test_no_partial_group_or_hidden_smaller_via(tmp_path):
    src = native(tmp_path)
    bad = deepcopy(INTENT)
    bad["via"]["diameter_mm"] = .400
    r = propose(src, bad)
    assert r["status"] == "no-local-launch"
    assert r["members"] == []
    assert r["via_technology"]["diameter_mm"] == .400
    assert sum(r["rejected_options"].values()) == 4


def test_oversized_native_through_substitution_is_never_considered(tmp_path):
    src = native(tmp_path)
    bad = deepcopy(INTENT)
    bad["via"].update(type="through", span=["F.Cu", "B.Cu"], diameter_mm=.300, drill_mm=.150)
    with pytest.raises(ValueError, match="adjacent-layer microvia"):
        propose(src, bad)


def test_existing_other_copper_forces_other_bank_offset(tmp_path):
    src = native(tmp_path)
    baseline = propose(src, INTENT)
    raw = src.read_text().rstrip()
    src.write_text(raw[:-1] + '(segment (start 4.50 4.75) (end 4.75 4.75) '
                   '(width 0.082) (layer "F.Cu") (net 2)))')
    r = propose(src, INTENT)
    assert r["status"] == "proposed-local-launch"
    assert r["offset"] != baseline["offset"]
    assert "existing copper clearance" in r["rejected_options"]


def test_scratch_emits_actual_native_microvias_and_never_writes_over(tmp_path):
    src = native(tmp_path)
    raw = src.read_bytes()
    dest = tmp_path / "candidate" / src.name
    dest.parent.mkdir()
    with pytest.raises(ValueError, match="byte-identical"):
        materialize_candidate(src, dest, INTENT)
    dest.with_suffix(".kicad_pro").write_bytes(src.with_suffix(".kicad_pro").read_bytes())
    report = materialize_candidate(src, dest, INTENT)
    b = load(dest)
    assert report["added_native_objects"] == 9
    assert report["candidate_sha256"] == sha256(dest.read_bytes()).hexdigest()
    assert len(b.vias) == 3 and len(b.tracks) == 6
    assert all(v.layers == ("F.Cu", "In1.Cu") and v.diameter == .254 and v.drill == .100 for v in b.vias)
    assert all(t.width == .082 for t in b.tracks)
    assert dest.read_bytes().count(b"(via micro ") == 3
    assert src.read_bytes() == raw
    with pytest.raises(ValueError, match="new scratch"):
        materialize_candidate(src, dest, INTENT)


def test_native_antmicro_opt_in():
    path = os.getenv("KICAD_SCENE_ANTMICRO_ESCAPE_BOARD")
    if not path:
        pytest.skip("set KICAD_SCENE_ANTMICRO_ESCAPE_BOARD to replay the placed-only fixture")
    r = propose(path, INTENT)
    assert r["status"] == "proposed-local-launch" and r["pad_pitch_mm"] == .5
    assert [m["via"] for m in r["members"]] == [
        [74.549999, 89.65], [74.549999, 89.15], [74.549999, 88.65]]

def run_cli(src, tmp_path, spec, *args):
    from kicad_scene.cli import build_parser
    settings = tmp_path / "intent.json"
    settings.write_text(json.dumps(spec), encoding="utf-8")
    ns = build_parser().parse_args(["escape-launch", str(src), "--spec", str(settings), *map(str, args)])
    return ns.func(ns)


def test_cli_default_is_read_only_and_reports_candidate(tmp_path, capsys):
    src = native(tmp_path)
    digest = sha256(src.read_bytes()).hexdigest()
    assert run_cli(src, tmp_path, INTENT) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["status"] == "proposed-local-launch"
    assert result["source_sha256"] == sha256(src.read_bytes()).hexdigest() == digest
    assert "candidate_sha256" not in result
    assert len(result["members"]) == 3
    assert list(src.parent.glob("*.kicad_pcb")) == [src]


def test_cli_rejected_group_writes_only_evidence(tmp_path):
    src = native(tmp_path)
    dest = tmp_path / "copy" / src.name
    dest.parent.mkdir()
    spec = deepcopy(INTENT)
    spec["via"]["diameter_mm"] = .4
    report_path = tmp_path / "failed.json"
    assert run_cli(src, tmp_path, spec, "--candidate", dest, "-o", report_path) == 1
    assert not dest.exists()
    report = json.loads(report_path.read_bytes())
    assert report["status"] == "no-local-launch" and not report["members"]
    assert sum(report["rejected_options"].values()) == 4


def test_cli_candidate_requires_copied_project_and_rule_bytes(tmp_path, capsys):
    src = native(tmp_path)
    rules = src.with_suffix(".kicad_dru")
    rules.write_text("(version 1)\n", encoding="utf-8")
    dest = tmp_path / "scratch" / src.name
    dest.parent.mkdir()
    dest.with_suffix(".kicad_pro").write_bytes(src.with_suffix(".kicad_pro").read_bytes())
    dest.with_suffix(".kicad_dru").write_text("(version 1)\n# different\n", encoding="utf-8")
    assert run_cli(src, tmp_path, INTENT, "--candidate", dest) == 2
    assert "byte-identical" in capsys.readouterr().err and not dest.exists()
    dest.with_suffix(".kicad_dru").write_bytes(rules.read_bytes())
    report = tmp_path / "receipt.json"
    assert run_cli(src, tmp_path, INTENT, "--candidate", dest, "-o", report) == 0
    old, new = dest.read_bytes(), report.read_bytes()
    summary = json.loads(new)
    assert summary["added_native_objects"] == 9
    assert summary["candidate_sha256"] == sha256(old).hexdigest()
    assert run_cli(src, tmp_path, INTENT, "--candidate", dest) == 2
    assert run_cli(src, tmp_path, INTENT, "-o", report) == 2
    assert dest.read_bytes() == old and report.read_bytes() == new
    assert run_cli(src, tmp_path, INTENT, "-o", src) == 2
    assert src.read_bytes().count(b"(via micro ") == 0


def test_cli_does_not_round_declared_native_copper(tmp_path, capsys):
    src = native(tmp_path)
    spec = deepcopy(INTENT)
    spec["trace_width_mm"] = .0820001
    assert run_cli(src, tmp_path, spec) == 2
    assert "representable" in capsys.readouterr().err
