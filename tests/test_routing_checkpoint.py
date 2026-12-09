"""Incremental acceptance must not confuse expected opens with DRC waivers."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import xml.etree.ElementTree as ET

from test_drc import board_data
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.checkpoint import checkpoint_state, verify_checkpoint

ROOT = Path(__file__).resolve().parents[1]


def board():
    b = board_data(tracks=[], vias=[])
    for p in b["parts"]:
        p["fixed"] = True
    b["parts"].append({"id":"R4","reference":"R4","origin":[2,10],"fixed":True,
                       "footprint":"Device:R","angle":0,"sheet_instance":"/test",
                       "envelope":{"kind":"rect","bounds":[1,9,3,11]}})
    b["pads"].append({"id":"R4:1:0","part":"R4","pin":"1","at":[2,10],"net":"B",
                      "shape":{"kind":"rect","bounds":[1.75,9.75,2.25,10.25]},
                      "drill_mm":0,"plated":False,"layers":["F.Cu"]})
    return b


def branch(b,net="A"):
    pair = ["R1:1:0","R2:1:0"] if net=="A" else ["R3:1:0","R4:1:0"]
    return {"schema":"pcb-route-branch/1","baseline_digest":digest(b),
            "net":net,"terminals":pair,"active_layers":["F.Cu","B.Cu"],
            "width_mm":.3,"grid_mm":.1,"max_length_mm":30,
            "via_diameter_mm":.6,"via_drill_mm":.3,"max_vias":2,
            "max_cells":50000,"region_mm":[0,0,20,20],
            "protected_nets":[],"protected_layers":[],"costs":{
              "layer_weights":[1,1],"via":28,"secondary_via_extra":12,"bend":5,"extra_turn":3}}


def test_checkpoint_cli_two_steps(tmp_path):
    original=board()
    def run(b,net,i,checkpoint=True):
        source=tmp_path/f"source{i}.json";source.write_text(json.dumps(b))
        intent=tmp_path/f"intent{i}.json";intent.write_text(json.dumps(branch(b,net)))
        out=tmp_path/f"candidate{i}.json";report=tmp_path/f"report{i}.json"
        cmd=[sys.executable,"-m","kicad_scene","route",str(source),"--backend","bounded",
             "--intent",str(intent),"-o",str(out),"--report",str(report),
             "--format","json","--kernel-backend","python"]
        if checkpoint: cmd.append("--checkpoint")
        p=subprocess.run(cmd,cwd=ROOT,capture_output=True,text=True,timeout=60)
        return p,out,report
    p,out,report=run(original,"A",0,False)
    assert p.returncode==1 and not out.exists()
    p,out,report=run(original,"A",1)
    assert p.returncode==0,p.stdout+p.stderr
    r=json.loads(report.read_text())
    assert r["status"]=="checkpoint-accepted"
    assert r["verification"]["final_acceptance"] is False
    assert r["verification"]["open_nets"]==1
    assert r["checkpoint"]["joined_before"]==0 and r["checkpoint"]["joined_after"]==1
    assert [v["net"] for v in r["checkpoint"]["ratsnest"]]==["B"]
    assert r["checkpoint"]["input_digest"]==digest(original)
    ET.parse(out.with_suffix(".review.svg"))
    first=json.loads(out.read_text())
    p,out,report=run(first,"B",2)
    assert p.returncode==0,p.stdout+p.stderr
    assert json.loads(report.read_text())["checkpoint"]["ratsnest"]==[]
    assert audit(json.loads(out.read_text()))["joined_links"]==2


def test_scope_and_partition_regression():
    b=board()
    first=copy.deepcopy(b)
    first["tracks"]=[{"id":"a","net":"A","layer":"F.Cu","a":[2,2],"b":[10,2],"width_mm":.3}]
    r=verify_checkpoint(first,b,allowed_nets={"A"})
    assert r["status"]=="checkpoint-accepted",r
    lost=copy.deepcopy(first)
    lost["tracks"]=[{"id":"b","net":"B","layer":"F.Cu","a":[2,10],"b":[10,10],"width_mm":.3}]
    r=verify_checkpoint(lost,first,allowed_nets={"B"})
    assert r["status"]=="rejected"
    assert any("lost existing" in x for x in r["issues"])
    assert any("unrelated copper" in x for x in r["issues"])


def test_non_open_violation_not_deferred():
    b=board()
    c=copy.deepcopy(b)
    c["tracks"]=[{"id":"bad","net":"A","layer":"F.Cu","a":[2,2],"b":[10,10],"width_mm":.3}]
    r=verify_checkpoint(c,b,allowed_nets={"A"})
    assert r["status"]=="rejected"
    assert r["shorts"] or r["non_open_findings"]


def test_checkpoint_courtyards_use_mounting_side():
    b = board()
    parts = {part["id"]: part for part in b["parts"]}
    front = parts["R1"]
    back = parts["R4"]
    back["envelope"] = copy.deepcopy(front["envelope"])
    overlap = ["placement", "R1", "R4"]
    assert audit(b)["fixed_overlap"] == [overlap]

    back["layer"] = "B.Cu"
    pads = {pad["id"]: pad for pad in b["pads"]}
    pads["R4:1:0"]["layers"] = ["B.Cu"]
    candidate = copy.deepcopy(b)
    candidate["tracks"] = [
        {"id": "a", "net": "A", "layer": "F.Cu", "a": [2, 2], "b": [10, 2], "width_mm": .3}
    ]
    assert audit(b)["fixed_overlap"] == []
    result = verify_checkpoint(candidate, b, allowed_nets={"A"})
    assert result["status"] == "checkpoint-accepted", result

    front["layer"] = "B.Cu"
    assert audit(b)["fixed_overlap"] == [overlap]
    front["layer"] = "F.Cu"
    plated = pads["R1:1:0"]
    plated.update(plated=True, drill_mm=.2, layers=b["layers"])
    pads["R4:1:0"].update(at=plated["at"], shape=copy.deepcopy(plated["shape"]))
    assert ["short", "B.Cu", "R1:1:0", "R4:1:0"] in audit(b)["baseline_pad_findings"]


def test_ratsnest_updates_using_real_connectivity():
    b=board()
    r=checkpoint_state(b,b)
    assert {x["net"] for x in r["ratsnest"]}=={"A","B"}
    assert r["joined_before"]==r["joined_after"]==0
    assert all(x["terminals"] for x in r["ratsnest"])


def test_checkpoint_rejects_whole_board_intent(tmp_path):
    b=board();source=tmp_path/"board.json";source.write_text(json.dumps(b))
    intent=tmp_path/"intent.json";intent.write_text(json.dumps({"schema":"pcb-route-board/1","baseline_digest":digest(b)}))
    p=subprocess.run([sys.executable,"-m","kicad_scene","route",str(source),"--backend","bounded",
        "--checkpoint","--intent",str(intent),"-o",str(tmp_path/"candidate.json"),
        "--report",str(tmp_path/"report.json")],cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert p.returncode==2 and "whole-board intent" in p.stderr


def test_initial_audit_review(tmp_path):
    b=board()
    source=tmp_path/"board.json";source.write_text(json.dumps(b))
    output=tmp_path/"audit.json"
    p=subprocess.run([sys.executable,"-m","kicad_scene","route",str(source),
        "--audit","--audit-review","-o",str(output)],cwd=ROOT,
        capture_output=True,text=True,timeout=30)
    assert p.returncode==0,p.stdout+p.stderr
    report=json.loads(output.read_text())
    assert report["digest"]==digest(b)
    assert {v["net"] for v in report["routing_state"]["ratsnest"]}=={"A","B"}
    assert report["routing_state"]["delta"]["tracks"]["added"]==[]
    ET.parse(output.with_suffix(".review.svg"))
    assert json.loads(source.read_text())==b


def test_ordered_group_checkpoint(tmp_path):
    from test_routing_groups import fixture
    from test_drc import RULES
    b,spec=fixture()
    b["rules"].update(RULES)
    # Width and gap are set from this fixture's actual .2 mm rule.
    spec["width_mm"]=.2
    spec["gap_mm"]=.3
    request={"schema":"pcb-route-group/1","baseline_digest":digest(b),
             "protected_nets":[],"protected_layers":[],"group":spec}
    source=tmp_path/"board.json";source.write_text(json.dumps(b))
    intent=tmp_path/"group.json";intent.write_text(json.dumps(request))
    out=tmp_path/"candidate.json";report=tmp_path/"report.json"
    p=subprocess.run([sys.executable,"-m","kicad_scene","route",str(source),"--backend","bounded",
        "--checkpoint","--intent",str(intent),"-o",str(out),"--report",str(report),
        "--format","json"],cwd=ROOT,capture_output=True,text=True,timeout=60)
    assert p.returncode==0,p.stdout+p.stderr
    r=json.loads(report.read_text())
    assert r["status"]=="checkpoint-accepted"
    assert r["groups"][0]["status"]=="accepted"
    assert r["groups"][0]["group_audit_issues"]==[]
    assert r["checkpoint"]["joined_after"]==2
    assert r["checkpoint"]["ratsnest"]==[]
    ET.parse(out.with_suffix(".review.svg"))


def test_no_verification_bypass(tmp_path):
    b=board()
    source=tmp_path/"board.json";source.write_text(json.dumps(b))
    intent=tmp_path/"intent.json";intent.write_text(json.dumps(branch(b)))
    out=tmp_path/"candidate.json";report=tmp_path/"report.json"
    p=subprocess.run([sys.executable,"-m","kicad_scene","route",str(source),"--backend","bounded",
        "--checkpoint","--no-verify","--intent",str(intent),"-o",str(out),
        "--report",str(report)],cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert p.returncode==2 and not out.exists()
