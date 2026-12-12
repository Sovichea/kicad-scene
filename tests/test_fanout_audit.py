"""Constructive simultaneous fanout regression fixtures (no external CAD)."""
import copy
import json
from hashlib import sha256

import pytest

from kicad_scene.routing.fanout_audit import verify, check_report, dense_parts
from kicad_scene.routing.checkpoint import verify_checkpoint


def rect(a,b,c,d):
    return {"kind":"rect","bounds":[a,b,c,d]}


def pad(identifier, part, net, at, bounds, layer="F.Cu"):
    return {"id":identifier,"part":part,"pin":identifier.split(":")[-1],
            "net":net,"at":at,"shape":rect(*bounds),"layers":[layer],
            "drill_mm":0,"plated":False}


def track(identifier, net, layer, a, b, width=.2):
    return {"id":identifier,"net":net,"layer":layer,"a":a,"b":b,"width_mm":width}


def row(p, strategy, items=(), destination=None):
    return {"pad":p["id"],"part":p["part"],"net":p["net"],"strategy":strategy,
            "items":list(items),"destination":destination}


def corridor(identifier, layer, at):
    return {"kind":"corridor","id":identifier,"layer":layer,"at":at}


def fixture():
    layers=["F.Cu","B.Cu"]
    board={"schema":"pcb-geometry/1","units":"mm","outline":rect(0,0,12,12),
           "layers":layers,"nets":["A","B","GND"],
           "rules":{"clearance_mm":.15,"edge_clearance_mm":.15,"hole_clearance_mm":.15,
                    "net_clearance_mm":{}},
           "parts":[{"id":"U1","origin":[5,5],"fixed":True,"envelope":rect(3,3,7,7)}],
           "pads":[pad("U1:1","U1","A",[3.2,4],[3.05,3.85,3.35,4.15]),
                   pad("U1:2","U1","B",[3.2,4.7],[3.05,4.55,3.35,4.85]),
                   pad("U1:3","U1",None,[3.2,5.4],[3.05,5.25,3.35,5.55])],
           "tracks":[],"vias":[],"regions":[],"keepouts":[]}
    via={"id":"v1","net":"A","at":[4.2,4],"diameter_mm":.4,"drill_mm":.2,"layers":layers}
    plan={"schema":"pcb-fanout-plan/1",
          "tracks":[track("a","A","F.Cu",[3.2,4],[4.2,4]),
                    track("a-next","A","B.Cu",[4.2,4],[8,4]),
                    track("b","B","F.Cu",[3.2,4.7],[1.5,4.7])],
          "vias":[via],"pads":[
              row(board["pads"][0],"inward",["a","v1","a-next"],corridor("a-next","B.Cu",[8,4])),
              row(board["pads"][1],"outward",["b"],corridor("b","F.Cu",[1.5,4.7])),
              row(board["pads"][2],"no-connect")]}
    return board,plan


def write_evidence(folder, name, board, plan=None):
    if plan is None:
        plan={"schema":"pcb-fanout-plan/1","critical_nets":[],
              "critical_scope_reason":"Synthetic fixture only; no critical classification","pads":[
            row(p,"no-connect" if p["net"] is None else "not-required") for p in board["pads"]]}
    source=folder/f"{name}-board.json"
    plan_path=folder/f"{name}-plan.json"
    report_path=folder/f"{name}-fanout.json"
    source.write_text(json.dumps(board))
    plan_path.write_text(json.dumps(plan))
    report,svg=verify(board,plan)
    assert report["status"]=="pass",report["findings"]
    report_path.write_text(json.dumps(report))
    report_path.with_suffix(".svg").write_bytes(svg.encode())
    return source,plan_path,report_path


def test_inward_mixed_and_complete_inventory():
    board,plan=fixture()
    before=copy.deepcopy(board)
    assert dense_parts(board)=={"U1"}
    report,svg=verify(board,plan)
    assert report["status"]=="pass",report["findings"]
    assert report["metrics"]["physical_pads_accounted"]==3
    assert report["metrics"]["resolved_escapes"]==2
    assert report["svg_sha256"]==sha256(svg.encode()).hexdigest()
    assert board==before
    plan["pads"].pop()
    assert verify(board,plan)[0]["status"]=="failed"


def test_exposed_pad_obstructs_inward_only_where_copper_exists():
    board,plan=fixture()
    ep=pad("U1:EP","U1","GND",[5.1,5.7],[4.7,5.3,5.5,6.1])
    board["pads"].append(ep)
    plan["tracks"].append(track("ep","GND","F.Cu",[5.1,5.7],[5.1,8]))
    plan["pads"].append(row(ep,"direct",["ep"],corridor("ep","F.Cu",[5.1,8])))
    assert verify(board,plan)[0]["status"]=="pass"
    ep["shape"]=rect(3.9,3.8,5.5,6.1)
    r,_=verify(board,plan)
    assert r["status"]=="failed" and r["metrics"]["conflicting_escape_geometry"]>0
    assert r["metrics"]["unauthorized_via_in_pad"]>0


def test_conflicting_via_reservations_even_on_same_net():
    board,plan=fixture()
    other=copy.deepcopy(plan["vias"][0])
    other.update(id="v2",at=[4.25,4])
    plan["vias"].append(other)
    r,_=verify(board,plan)
    assert r["status"]=="failed" and r["metrics"]["conflicting_via_reservations"]>0


def test_bare_via_or_disconnected_target_layer_is_not_escape():
    board,plan=fixture()
    plan["tracks"][1]["a"]=[5,4]
    r,_=verify(board,plan)
    assert r["status"]=="failed" and r["metrics"]["unresolved_destinations"]==1
    plan["tracks"].pop(1)
    plan["pads"][0].update(items=["a","v1"],destination=corridor("v1","B.Cu",[4.2,4]))
    assert verify(board,plan)[0]["metrics"]["unresolved_destinations"]==1


def test_critical_power_track_blocks_previously_clear_escape(monkeypatch):
    board,plan=fixture()
    assert verify(board,plan)[0]["status"]=="pass"
    candidate=copy.deepcopy(board)
    candidate["tracks"].append(track("power","GND","B.Cu",[6,2],[6,7],.6))
    r,_=verify(candidate,plan)
    assert r["status"]=="failed"
    assert r["metrics"]["conflicting_escape_geometry"]>0
    # Isolate the reservation gate from the existing authoritative DRC runner.
    monkeypatch.setattr("kicad_scene.routing.checkpoint.drc.check",
                        lambda *a,**k: {"status":"clean","findings":[]})
    checkpoint=verify_checkpoint(candidate,board,allowed_nets={"GND"},
                                 allow_rebuild=True,fanout_plan=plan)
    assert checkpoint["status"]=="rejected"
    assert "fanout reservations obstructed" in checkpoint["reason"]


def test_actual_zone_fill_not_outline():
    board,plan=fixture()
    zone={"id":"power-zone","net":"GND","layer":"B.Cu","shape":rect(5,2,7,7),
          "fill_status":"stored","fills":[{"shape":rect(5,5,7,7)}]}
    board["regions"].append(zone)
    assert verify(board,plan)[0]["status"]=="pass"
    zone["fills"]=[{"shape":rect(5,3,7,5)}]
    assert verify(board,plan)[0]["status"]=="failed"


def test_stale_geometry_constraints_and_svg_are_rejected(tmp_path):
    board,plan=fixture()
    _,plan_path,report_path=write_evidence(tmp_path,"m3",board,plan)
    check_report(board,plan_path,report_path)
    changed=copy.deepcopy(board)
    changed["rules"]["clearance_mm"]=.16
    with pytest.raises(ValueError,match="stale or altered"):
        check_report(changed,plan_path,report_path)
    report_path.with_suffix(".svg").write_text("<svg/>")
    with pytest.raises(ValueError,match="stale or altered"):
        check_report(board,plan_path,report_path)

def test_inventory_template_and_net_minimum():
    from kicad_scene.routing.fanout_audit import template
    board,plan=fixture()
    draft=template(board)
    assert len(draft["pads"])==3
    assert verify(board,draft)[0]["status"]=="failed"
    plan["net_requirements"]={"A":{"min_track_width_mm":.3}}
    assert verify(board,plan)[0]["status"]=="failed"


def test_trapped_corridor_end():
    board,plan=fixture()
    # A legal landing track outside the courtyard ends in a tiny pocket.
    # Forward and tangential continuations are blocked at the required width.
    board["keepouts"] += [
        {"id":"right","layers":["B.Cu"],"shape":rect(8.25,2,9.5,6)},
        {"id":"top","layers":["B.Cu"],"shape":rect(7.5,4.25,8.25,6)},
        {"id":"bottom","layers":["B.Cu"],"shape":rect(7.5,2,8.25,3.75)},
    ]
    report,_=verify(board,plan)
    assert report["status"]=="failed"
    assert any("no legal onward exit" in f for f in report["findings"])

def test_critical_copper_must_be_real_at_m4():
    from kicad_scene.routing.fanout_audit import require_m4
    board,plan=fixture()
    # The planned path passes, but it does not constitute implemented critical copper.
    plan["critical_nets"]=["A"]
    assert verify(board,plan)[0]["status"]=="pass"
    with pytest.raises(ValueError,match="implementation of planned critical copper"):
        require_m4(board,plan)
