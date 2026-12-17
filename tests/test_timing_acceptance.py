from copy import deepcopy
from hashlib import sha256
import json
import math

import pytest

from kicad_scene.cli import main
from kicad_scene.routing.escape_handoff import materialize_candidate
from kicad_scene.routing.timing_acceptance import inspect, validate_intent
from test_escape_handoff import fixture as handoff_fixture, scratch as handoff_scratch


def fp(ref,x,y,net,layer="F.Cu"):
    return (f'(footprint "Timing" (layer "{layer}") (at {x} {y}) (property "Reference" "{ref}") '
            f'(pad "A.01" smd circle (at 0 0) (size .28 .28) (layers "{layer}") (net {net})))')


def line(a,b,net,layer="F.Cu"):
    return f'(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width .12) (layer "{layer}") (net {net}))'


def append(p,nodes):
    text=p.read_text().rstrip()
    p.write_text(text[:-1]+"\n"+"\n".join(nodes)+"\n)\n")


def intent(*rows,match=None):
    spec=dict(schema="pcb-route-timing-acceptance/1",group="critical endpoints",measure="planar_copper_centerline_mm",
              basis=dict(kind="declared_requirement",note="independent fixture requirement"))
    spec["members"]=[{"net":n,"from":{"ref":a,"pad":"A.01"},"to":{"ref":b,"pad":"A.01"},"min_mm":lo,"max_mm":hi}
                     for n,a,b,lo,hi in rows]
    if match is not None:spec["matching"]={"max_span_mm":match}
    return spec


def scene(tmp_path,style="normal"):
    p=tmp_path/"traces.kicad_pcb"
    p.write_text('''(kicad_pcb (version 20241229) (generator pcbnew) (general (thickness 1.6))
      (layers (0 "F.Cu" signal) (2 "In1.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
      (net 1 "/A/bus.signal") (net 2 "/B/bus.signal")
      (gr_rect (start 0 0) (end 14 24) (stroke (width .05) (type default)) (fill none) (layer "Edge.Cuts")))''')
    common=[fp("U1",1,5,1),fp("U2",5,5,1,"B.Cu" if style=="via" else "F.Cu"),
            fp("U3",1,9,2),fp("U4",5,9,2),line((1,9),(5,9),2)]
    if style=="via":
        body=[line((1,5),(3,5),1),'(via (at 3 5) (size .45) (drill .2) (layers "F.Cu" "B.Cu") (net 1))',
              line((3,5),(5,5),1,"B.Cu")]
    elif style=="arc":
        body=[line((1,5),(2,5),1),'(arc (start 2 5) (mid 3 6) (end 4 5) (width .12) (layer "F.Cu") (net 1))',
              line((4,5),(5,5),1)]
    else:
        body=[line((1,5),(1,7),1),line((1,7),(5,7),1),line((5,7),(5,5.01 if style=="disconnected" else 5),1)]
    if style=="shorted-centerlines":
        body += [line((3,6),(3,8),1)]
    if style=="parallel":
        body += [line((1,5),(5,5),1)]
    if style=="same-net-zone":
        body += ['(zone (net 1) (net_name "/A/bus.signal") (layer "F.Cu") (hatch edge 0.5) '
                 '(polygon (pts (xy 1 1) (xy 10 1) (xy 10 10) (xy 1 10))))']
    if style=="duplicate-pad":
        body += [fp("U2",6,5,1)]
    append(p,common+body)
    return p


def test_native_path_exact_hierarchy_not_displacement(tmp_path):
    p=scene(tmp_path)
    spec=intent(("/A/bus.signal","U1","U2",7.9,8.1),("/B/bus.signal","U3","U4",3.9,4.1))
    report=inspect(p,spec)
    assert report["status"]=="within_limits"
    assert [m["physical_length_mm"] for m in report["members"]]==[8,4]
    assert report["board_sha256"]==sha256(p.read_bytes()).hexdigest()
    assert report["propagation_delay"]==report["impedance"]=="not_evaluated"
    bad=deepcopy(spec);bad["members"][0]["net"]="bus.signal"
    assert inspect(p,bad)["members"][0]["status"]=="unmeasurable"


def test_independent_optional_matching_and_member_bounds(tmp_path):
    p=scene(tmp_path)
    spec=intent(("/A/bus.signal","U1","U2",7.9,8.1),("/B/bus.signal","U3","U4",3.9,4.1),match=.2)
    result=inspect(p,spec)
    assert result["status"]=="rejected" and result["matching"]["observed_span_mm"]==4
    assert all(m["status"]=="within_limits" for m in result["members"])
    spec["matching"]["max_span_mm"]=4
    assert inspect(p,spec)["status"]=="within_limits"
    spec["members"][1]["max_mm"]=3.99
    assert inspect(p,spec)["status"]=="rejected"


@pytest.mark.parametrize("fault",["missing","disconnected","parallel","shorted-centerlines","same-net-zone","duplicate-pad"])
def test_absent_or_ambiguous_trace_path_fails_closed(tmp_path,fault):
    r=inspect(scene(tmp_path,fault),intent(("/A/bus.signal","U1","U2" if fault!="missing" else "U99",7.9,8.1)))
    assert r["status"]=="rejected" and r["members"][0]["physical_length_mm"] is None
    assert r["members"][0]["status"]=="unmeasurable"


def test_arc_and_via_use_native_planar_measurement(tmp_path):
    spec=intent(("/A/bus.signal","U1","U2",4,6))
    t=inspect(scene(tmp_path,"arc"),spec)["members"][0]
    assert t["physical_length_mm"]==pytest.approx(math.pi+2)
    t=inspect(scene(tmp_path,"via"),spec)["members"][0]
    assert t["physical_length_mm"]==4 and t["via_transitions"]==1
    assert t["via_barrel_length"]=="not_evaluated" and t["route_layers"]==["B.Cu","F.Cu"]


@pytest.mark.parametrize("change",[
    lambda d:d.pop("members"),lambda d:d["members"][0].pop("max_mm"),
    lambda d:d["members"][0].update(min_mm=float("nan")),lambda d:d["members"][0].update(min_mm=True),
    lambda d:d["members"][0].update(min_mm=99),lambda d:d["members"].append(d["members"][0]),
    lambda d:d.update(by_default=True),lambda d:d.update(measure="ps"),lambda d:d.update(basis={}),
])
def test_no_default_for_missing_or_malformed_intent(change):
    spec=intent(("/A/bus.signal","U1","U2",7.9,8.1))
    change(spec)
    with pytest.raises(ValueError):
        validate_intent(spec)


def test_cli_rejects_and_never_overwrites_report(tmp_path):
    p=scene(tmp_path);spec=tmp_path/"intent.json";out=tmp_path/"review.json"
    spec.write_text(json.dumps(intent(("/A/bus.signal","U1","U2",8.01,8.1))))
    args=["route-timing-check",str(p),"--intent",str(spec),"--output",str(out)]
    assert main(args)==1 and json.loads(out.read_text())["status"]=="rejected"
    before=out.read_bytes()
    assert main(args)==2 and out.read_bytes()==before


def test_opt_in_handoff_gate_uses_exact_candidate_before_output(tmp_path):
    base,handoff=handoff_fixture(tmp_path)
    for i,y in [(1,5),(2,7)]:
        append(base,[fp(f"U{i*10+1}",2,y,i),line((2,y),(4,y),i),
              f'(via (at 9 {y+1}) (size .40) (drill .20) (layers "F.Cu" "B.Cu") (net {i}))',
              line((9,y+1),(10.5,y+1),i,"B.Cu"),fp(f"U{i*10+2}",10.5,y+1,i,"B.Cu")])
    handoff["source_sha256"]=sha256(base.read_bytes()).hexdigest()
    strict=intent(("first","U11","U12",10.86,10.96),("second","U21","U22",10.86,10.96))
    assert inspect(base,strict)["status"]=="within_limits"
    handoff["timing_intent"]=strict
    dest=handoff_scratch(base,"new")
    failed=materialize_candidate(base,dest,handoff)
    assert failed["status"]=="timing-rejected" and failed["members"]==[]
    assert failed["timing_acceptance"]["status"]=="rejected" and not dest.exists()
    handoff["timing_intent"]=intent(("first","U11","U12",8.86,8.96),("second","U21","U22",8.86,8.96))
    report=materialize_candidate(base,dest,handoff)
    assert dest.exists() and report["timing_acceptance"]["status"]=="within_limits"
    assert report["timing_acceptance"]["board_sha256"]==sha256(dest.read_bytes()).hexdigest()


def test_handoff_requires_intent_covering_every_edited_net(tmp_path):
    base,handoff=handoff_fixture(tmp_path)
    handoff["timing_intent"]=intent(("first","U11","U12",8.8,9.0))
    dest=handoff_scratch(base,"never")
    with pytest.raises(ValueError,match="all candidate group nets"):
        materialize_candidate(base,dest,handoff)
    assert not dest.exists()


def _both_outputs(tmp_path, *, accepts):
    src, spec = handoff_fixture(tmp_path)
    for i, y in [(1, 5), (2, 7)]:
        append(src, [fp(f"U{i*10+1}", 2, y, i), line((2,y), (4,y), i),
                    f'(via (at 9 {y+1}) (size .40) (drill .20) (layers "F.Cu" "B.Cu") (net {i}))',
                    line((9,y+1), (10.5,y+1), i, "B.Cu"), fp(f"U{i*10+2}",10.5,y+1,i,"B.Cu")])
    spec["source_sha256"] = sha256(src.read_bytes()).hexdigest()
    lo, hi = (8.86, 8.96) if accepts else (10.86, 10.96)
    spec["timing_intent"] = intent(("first","U11","U12",lo,hi),("second","U21","U22",lo,hi))
    candidate = handoff_scratch(src, "output")
    request, receipt = tmp_path/"intent.json", tmp_path/"receipt.json"
    request.write_text(json.dumps(spec))
    args = ["escape-handoff", str(src), "--spec", str(request), "--candidate", str(candidate), "-o", str(receipt)]
    return args, candidate, receipt


def _files(root):
    return {p.relative_to(root) for p in root.rglob("*") if p.is_file()}


def test_cli_timing_rejection_writes_only_requested_diagnostic(tmp_path):
    args, candidate, receipt = _both_outputs(tmp_path, accepts=False)
    initial = _files(tmp_path)
    assert main(args) == 1
    new = json.loads(receipt.read_bytes())
    assert _files(tmp_path) - initial == {receipt.relative_to(tmp_path)}
    assert not candidate.exists() and "candidate_sha256" not in new
    assert new["status"] == "timing-rejected" and new["members"] == []
    assert new["timing_acceptance"]["status"] == "rejected"
    assert [row["physical_length_mm"] for row in new["timing_acceptance"]["members"]] == [8.914213562] * 2


def test_cli_valid_timing_cannot_publish_without_requested_receipt(tmp_path, monkeypatch):
    from pathlib import Path
    from kicad_scene.routing import escape_handoff

    args, candidate, receipt = _both_outputs(tmp_path, accepts=True)
    initial = _files(tmp_path)
    real_link, seen = escape_handoff.os.link, []

    def fail_receipt(source, destination):
        dest = Path(destination)
        seen.append(dest)
        if dest == receipt:
            staged = json.loads(Path(source).read_bytes())
            assert staged["timing_acceptance"]["status"] == "within_limits"
            assert staged["timing_acceptance"]["board_sha256"] == staged["candidate_sha256"]
            raise PermissionError("simulated receipt link failure after a valid timing decision")
        return real_link(source, destination)

    monkeypatch.setattr(escape_handoff.os, "link", fail_receipt)
    assert main(args) == 2 and seen == [receipt]
    assert _files(tmp_path) == initial and not candidate.exists() and not receipt.exists()


def test_cli_valid_timing_receipt_matches_exact_atomic_board(tmp_path):
    args, candidate, receipt = _both_outputs(tmp_path, accepts=True)
    initial = _files(tmp_path)
    assert main(args) == 0
    sealed = json.loads(receipt.read_bytes())
    native_hash = sha256(candidate.read_bytes()).hexdigest()
    assert _files(tmp_path) - initial == {receipt.relative_to(tmp_path), candidate.relative_to(tmp_path)}
    assert sealed["candidate_sha256"] == sealed["timing_acceptance"]["board_sha256"] == native_hash
    assert sealed["timing_acceptance"]["status"] == "within_limits"
