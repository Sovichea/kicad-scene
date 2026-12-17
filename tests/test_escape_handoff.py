"""Scope, steering and publication regressions for native local handoffs."""
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
from uuid import UUID
import json
import os

import pytest
from kicad_scene import pcb_model, sexpr
from kicad_scene.cli import main
from kicad_scene.routing.escape_handoff import materialize_candidate, propose

def uid(n):
    return str(UUID(int=n))

def fixture(tmp_path, *, plane=False):
    p = tmp_path / "probe.kicad_pcb"
    p.with_suffix(".kicad_pro").write_text(
        '{"net_settings":{"classes":[{"name":"Default","clearance":0.082,"track_width":0.082}]}}')
    snippets, rows = [], []
    for i, (net, y) in enumerate((("first", 5), ("second", 7)), 1):
        a, b, c, d, e = (4,y), (3,y), (4,y+1), (8,y+1), (9,y+1)
        keys = [uid(i*10+n) for n in range(1, 6)]
        snippets.append(f'(via micro (at 4 {y}) (size 0.254) (drill 0.1) (layers "F.Cu" "In1.Cu") (net {i}) (uuid "{keys[0]}"))')
        for j, (u,v) in enumerate(zip((a,b,c,d),(b,c,d,e)),1):
            snippets.append(f'(segment (start {u[0]} {u[1]}) (end {v[0]} {v[1]}) (width 0.082) (layer "In1.Cu") (net {i}) (uuid "{keys[j]}"))')
        rows.append(dict(net=net,anchor_via=keys[0],movable_tracks=keys[1:4],continuation_track=keys[4]))
    if plane:
        points = "(pts (xy 1 1) (xy 11 1) (xy 11 11) (xy 1 11))"
        snippets.append(f'(zone (net 3) (net_name "GND") (layer "In2.Cu") (uuid "{uid(60)}") (hatch edge 0.5) '
            f'(polygon {points}) (filled_polygon (layer "In2.Cu") {points}))')
    text = "\n".join(snippets)
    p.write_text(f'''(kicad_pcb (version 20241229) (generator pcbnew)
      (general (thickness 1.2))
      (layers (0 "F.Cu" signal) (2 "In1.Cu" signal) (4 "In2.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
      (net 1 "first") (net 2 "second") (net 3 "GND")
      (gr_rect (start 0 0) (end 12 12) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))
      {text})\n''')
    spec = dict(schema="pcb-escape-handoff/1", source_sha256=sha256(p.read_bytes()).hexdigest(),
                layer="In1.Cu",window_mm=[[2,4],[8.6,4],[8.6,9],[2,9]],protected_regions=[],members=rows)
    return p, spec

def scratch(p, name):
    d = p.parent / name
    d.mkdir()
    dest = d / p.name
    dest.with_suffix(".kicad_pro").write_bytes(p.with_suffix(".kicad_pro").read_bytes())
    return dest

def protection(id="guard", layer="In1.Cu"):
    return dict(id=id, layers=[layer], polygon_mm=[[4.20, 4.7],[4.65,4.7],[4.65,5.88],[4.20,5.88]])

def test_removes_acute_turns_and_preserves_fixed_native_objects(tmp_path):
    src,spec=fixture(tmp_path)
    raw=src.read_bytes()
    assert propose(src,spec)==propose(src,spec)
    a,b=scratch(src,"new"),scratch(src,"repeat")
    report=materialize_candidate(src,a,spec)
    replay=materialize_candidate(src,b,spec)
    assert report["status"]=="proposed-local-handoff"
    assert report["return_reference_geometry"]=="not_evaluated"
    assert a.read_bytes()==b.read_bytes() and report==replay
    for m in report["members"]:
        xy=m["new_points_mm"]
        assert len(xy)==3 and xy[1][0]>xy[0][0] and abs(m["saved_mm"]-2)<1e-6
    before,after=[sexpr.parse_file(p) for p in (src,a)]
    for k in ("via","gr_rect","layers","net"):
        assert sexpr.child_all(before,k)==sexpr.child_all(after,k)
    after_tracks={sexpr.value(t,"uuid"):t for t in sexpr.child_all(after,"segment")}
    for m in spec["members"]:
        original=next(t for t in sexpr.child_all(before,"segment") if sexpr.value(t,"uuid")==m["continuation_track"])
        assert after_tracks[m["continuation_track"]]==original
    assert src.read_bytes()==raw

def test_blocked_one_member_emits_no_board_or_partial_receipt(tmp_path):
    src,spec=fixture(tmp_path);out=scratch(src,"rejected")
    spec["protected_regions"]=[protection()]
    r=materialize_candidate(src,out,spec)
    assert r["status"]=="blocked"
    assert r["failing_net"]=="first" and r["members"]==[] and not out.exists()

def test_window_scope_and_wrong_native_via_fail_closed(tmp_path):
    src,spec=fixture(tmp_path);out=scratch(src,"rejected")
    narrow=deepcopy(spec)
    narrow["window_mm"]=[[3.25,4],[8.6,4],[8.6,9],[3.25,9]]
    r=materialize_candidate(src,out,narrow)
    assert r["status"]=="blocked" and "outside" in r["reason"] and not out.exists()
    wrong=deepcopy(spec)
    wrong["members"][0]["anchor_via"]=uid(99)
    with pytest.raises(ValueError,match="fixed via"):
        materialize_candidate(src,out,wrong)
    assert not out.exists()

def test_adjacent_filled_plane_is_not_projected_into_signal_layer(tmp_path):
    src,spec=fixture(tmp_path,plane=True)
    blocked=propose(src,spec)
    assert blocked["status"]=="blocked" and "explicit layer-scoped" in blocked["reason"]
    spec["protected_regions"]=[protection(layer="In2.Cu")]
    out=scratch(src,"candidate")
    r=materialize_candidate(src,out,spec)
    assert r["status"]=="proposed-local-handoff" and r["protected_regions_on_layer"]==0
    assert r["return_reference_geometry"]=="not_evaluated"
    assert sexpr.child_all(sexpr.parse_file(src),"zone")==sexpr.child_all(sexpr.parse_file(out),"zone")
    assert pcb_model.load(out).zones[0].fills

def test_cli_never_overwrites_candidate_or_accepts_stale_input(tmp_path):
    src,spec=fixture(tmp_path);out=scratch(src,"candidate")
    config=tmp_path/"intent.json";config.write_text(json.dumps(spec))
    args=["escape-handoff",str(src),"--spec",str(config),"--candidate",str(out)]
    assert main(args)==0
    saved=out.read_bytes()
    assert main(args)==2 and out.read_bytes()==saved
    bad=deepcopy(spec);bad["source_sha256"]="0"*64
    config.write_text(json.dumps(bad))
    assert main(args)==2 and out.read_bytes()==saved

def dual_output_args(src, spec, candidate, report):
    config = src.parent / "intent.json"
    config.write_text(json.dumps(spec), encoding="utf-8")
    return ["escape-handoff", str(src), "--spec", str(config),
            "--candidate", str(candidate), "-o", str(report)]


@pytest.mark.parametrize("blocked", [False, True])
def test_dual_output_success_and_report_only_rejection(tmp_path, blocked):
    src, spec = fixture(tmp_path)
    if blocked:
        spec["protected_regions"] = [protection()]
    candidate = scratch(src, "candidate")
    report = tmp_path / "evidence.json"
    assert main(dual_output_args(src, spec, candidate, report)) == int(blocked)
    receipt = json.loads(report.read_bytes())
    assert receipt["source_sha256"] == sha256(src.read_bytes()).hexdigest()
    if blocked:
        assert receipt["status"] == "blocked" and not receipt["members"]
        assert not candidate.exists() and "candidate_sha256" not in receipt
    else:
        assert receipt["status"] == "proposed-local-handoff"
        assert receipt["candidate_sha256"] == sha256(candidate.read_bytes()).hexdigest()
    assert not list(tmp_path.rglob(".escape-handoff-*"))


@pytest.mark.parametrize("path_kind", ["existing-report", "missing-parent", "ordinary-file-parent"])
def test_invalid_report_target_prevents_candidate(tmp_path, path_kind):
    src, spec = fixture(tmp_path)
    candidate = scratch(src, "candidate")
    existing = tmp_path / "existing.json"
    if path_kind != "missing-parent":
        existing.write_bytes(b"preserve existing file")
    report = {
        "existing-report": existing,
        "missing-parent": tmp_path / "missing" / "evidence.json",
        "ordinary-file-parent": existing / "evidence.json",
    }[path_kind]
    assert main(dual_output_args(src, spec, candidate, report)) == 2
    assert not candidate.exists()
    if existing.exists():
        assert existing.read_bytes() == b"preserve existing file"
    assert not list(tmp_path.rglob(".escape-handoff-*"))


def test_report_stage_failure_prevents_candidate(tmp_path, monkeypatch):
    src, spec = fixture(tmp_path)
    candidate = scratch(src, "candidate")
    report = tmp_path / "evidence.json"
    flush = os.fsync
    calls = 0

    def fail_report_fsync(fd):
        nonlocal calls
        calls += 1
        if calls == 2:
            assert not candidate.exists() and not report.exists()
            raise OSError("injected report fsync failure")
        return flush(fd)

    monkeypatch.setattr(os, "fsync", fail_report_fsync)
    assert main(dual_output_args(src, spec, candidate, report)) == 2
    assert calls == 2 and not candidate.exists() and not report.exists()
    assert not list(tmp_path.rglob(".escape-handoff-*"))


@pytest.mark.parametrize("competing_target", ["report", "candidate"])
def test_publication_race_preserves_winner_and_retracts_own_report(tmp_path, monkeypatch, competing_target):
    src, spec = fixture(tmp_path)
    candidate = scratch(src, "candidate")
    report = tmp_path / "evidence.json"
    winner = report if competing_target == "report" else candidate
    link = os.link
    targets = []

    def create_competing_file(staged, target):
        targets.append(target)
        assert not candidate.exists()
        if target == candidate:
            assert json.loads(report.read_bytes())["candidate_sha256"] == sha256(staged.read_bytes()).hexdigest()
        if target == winner:
            with winner.open("xb") as writer:
                writer.write(b"concurrent writer")
        return link(staged, target)

    monkeypatch.setattr(os, "link", create_competing_file)
    assert main(dual_output_args(src, spec, candidate, report)) == 2
    assert winner.read_bytes() == b"concurrent writer"
    if winner == report:
        assert targets == [report] and not candidate.exists()
    else:
        assert targets == [report, candidate] and not report.exists()
    assert not list(tmp_path.rglob(".escape-handoff-*"))
