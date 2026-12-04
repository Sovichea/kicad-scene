"""Group geometry, symmetric transitions, tuning and real pad escapes."""
from __future__ import annotations

import copy
import math

import pytest

from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.group import audit_group, route_group
from kicad_scene.routing.fanout import plan_fanout
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.planner import build_plane, repair_open_nets
from kicad_scene.routing.transaction import run


def rect(bounds):
    return {"kind":"rect","bounds":bounds}


def fixture(multilayer=False,turn=False):
    layers=["F.Cu","In1.Cu","In2.Cu","B.Cu"]
    board={"schema":"pcb-geometry/1","units":"mm","layers":layers,
           "outline":rect([0,0,20,12]),"nets":["P","N","GND"],
           "rules":{"clearance_mm":.15,"hole_clearance_mm":.2,"edge_clearance_mm":.2,
                    "net_clearance_mm":{},"smd_drill_clearance_mm":.08},
           "parts":[],"pads":[],"tracks":[],"vias":[],"regions":[],"keepouts":[]}
    for net,y,end_x in (("P",4.75,12.25),("N",5.25,11.75)):
        points=[[2,y],[end_x,10] if turn else [18,y]]
        for i,at in enumerate(points):
            identifier=net+str(i)
            x,z=at
            board["parts"].append({"id":identifier,"origin":at,"fixed":True,
                                   "envelope":rect([x-.15,z-.15,x+.15,z+.15])})
            board["pads"].append({"id":identifier+":pad","part":identifier,"pin":"1",
                                  "at":at,"net":net,"shape":rect([x-.125,z-.125,x+.125,z+.125]),
                                  "layers":["B.Cu" if multilayer and i else "F.Cu"],"drill_mm":0,"plated":False})
    spec={"id":"test-pair","members":[{"net":n,"from":n+"0:pad","to":n+"1:pad"} for n in ("P","N")],
          "width_mm":.15,"gap_mm":.35,"max_skew_mm":.05,
          "allowed_layers":["F.Cu"]}
    if turn:
        spec["sections"]=[{"layer":"F.Cu","points":[[2,5],[12,5],[12,10]]}]
    elif multilayer:
        spec["allowed_layers"].append("B.Cu")
        spec["sections"]=[{"layer":"F.Cu","points":[[2,5],[10,5]]},
                          {"layer":"B.Cu","points":[[10,5],[18,5]]}]
        spec["transitions"]={"type":"through","max_transitions":1,"diameter_mm":.45,
                             "drill_mm":.2,"pitch_mm":.65,"ground_spacing_mm":.65,
                             "taper_mm":1.5,"return_topology":"GSSG"}
        # The wider via taper requires explicit trace spacing >= .35 throughout.
        spec["reference"]={"net":"GND","layers":{"F.Cu":"In1.Cu","B.Cu":"In2.Cu"},
                           "max_uncovered_mm":2}
    else:
        spec["sections"]=[{"layer":"F.Cu","points":[[2,5],[18,5]]}]
    return board,spec


def test_group_automatic_and_atomic_block():
    board,spec=fixture()
    del spec["sections"]
    before=digest(board)
    candidate,report=route_group(board,spec,load_kernel(prefer="python"))
    assert report["status"]=="accepted",report
    assert audit(candidate)["joined_links"]==2
    assert audit_group(candidate,spec,report)["status"]=="accepted"
    assert digest(board)==before
    board["keepouts"]=[{"id":"wall","layers":["F.Cu"],"shape":rect([9,0,11,12])}]
    blocked,report=route_group(board,spec,load_kernel(prefer="python"))
    assert report["status"]=="blocked"
    assert blocked==board


def test_group_tuning_is_bounded_and_transactional():
    board,spec=fixture(turn=True)
    candidate,report=route_group(board,spec)
    assert report["status"]=="blocked"
    assert candidate==board
    spec["tuning"]={"region_mm":[3,5.1,10.5,9],"max_amplitude_mm":1.5,
                    "min_leg_mm":.3,"max_attempts":4,"layer":"F.Cu"}
    candidate,report=route_group(board,spec)
    assert report["status"]=="accepted",report
    assert report["tuning"]
    assert report["skew_mm"]<=spec["max_skew_mm"]
    assert audit_group(candidate,spec,report)["status"]=="accepted"


def test_group_symmetric_vias_and_reference_gate():
    board,spec=fixture(multilayer=True)
    candidate,report=route_group(board,spec)
    assert report["status"]=="accepted",report
    assert len(candidate["vias"])==4
    assert audit_group(candidate,spec,report)["status"]=="incomplete"
    # Two real ground-reference layers; cut antipads using the production builder.
    build_plane(candidate,"GND","In1.Cu")
    build_plane(candidate,"GND","In2.Cu")
    assert not audit(candidate)["findings"]
    result=audit_group(candidate,spec,report)
    assert result["status"]=="accepted",result
    assert result["reference"]["evidence"]=="provisional"
    assert audit_group(candidate,spec,report,require_final=True)["status"]=="incomplete"
    broken=copy.deepcopy(candidate)
    signal_id=report["transitions"][0]["signal_vias"][0]
    next(v for v in broken["vias"] if v["id"]==signal_id)["diameter_mm"]=.5
    assert audit_group(broken,spec,report)["status"]=="blocked"


def test_fanout_launches_are_real_and_staggered():
    board,spec=fixture()
    # Reuse one QFP-like origin for two adjacent pads.
    board["parts"][0]["origin"]=[3,5]
    board["parts"][0]["envelope"]=rect([1.85,4.6,3.1,5.4])
    board["parts"]=[p for p in board["parts"] if p["id"]!="N0"]
    next(p for p in board["pads"] if p["id"]=="N0:pad")["part"]="P0"
    request={"id":"escape","pads":["P0:pad","N0:pad"],"layer":"F.Cu","target_layer":"B.Cu",
             "width_mm":.15,"diameter_mm":.45,"drill_mm":.2,"start_mm":.55,
             "stagger_mm":.6,"required":True}
    candidate,report=plan_fanout(board,request)
    assert report["status"]=="accepted",report
    assert len(candidate["vias"])==2
    assert audit(candidate)["findings"]==[]
    assert all(v["fanout_target_layer"]=="B.Cu" for v in candidate["vias"])
    assert len({v["at"][0] for v in candidate["vias"]})==2
    # The route starts on the real reserved via and reaches the other terminal.
    intent={"schema":"pcb-route-branch/1","baseline_digest":digest(candidate),
            "net":"P","terminals":["P0:pad","P1:pad"],"active_layers":["F.Cu","B.Cu"],
            "protected_layers":[],"protected_nets":[],"width_mm":.15,"grid_mm":.1,
            "max_length_mm":40,"via_diameter_mm":.45,"via_drill_mm":.2,"max_vias":2,
            "max_cells":40000,"region_mm":[0,0,20,12],
            "costs":{"layer_weights":[1,1],"via":30,"secondary_via_extra":12,"bend":5,"extra_turn":3}}
    routed,result=run(candidate,intent,load_kernel(prefer="python"))
    assert result["status"]=="accepted",result
    assert audit(routed)["nets"]["P"]["components"]==1


def test_multi_open_recovery_iterates_with_budget(monkeypatch):
    from kicad_scene.routing import planner
    base={"nets":["A","B","RF"]}
    board={}
    report={"status":"incomplete","audit":{"joined_links":0,"nets":{
        "A":{"components":2},"B":{"components":2},"RF":{"components":1}}}}
    calls=[]
    def repair(base,board,report,planes,policy,kernel,budget,net,protected):
        calls.append(net)
        assert "RF" in protected
        updated=copy.deepcopy(report)
        updated["audit"]["joined_links"]+=1
        updated["audit"]["nets"][net]["components"]=1
        updated["repairs"]=[{"open_net":net,"status":"accepted"}]
        if updated["audit"]["joined_links"]==2:
            updated["status"]="accepted"
        return board,updated
    monkeypatch.setattr(planner,"_repair_open",repair)
    _,result=repair_open_nets(base,board,report,{},{"rf_nets":["RF"]},budget=2)
    assert calls==["A","B"]
    assert result["status"]=="accepted"
    assert len(result["repairs"])==2


def test_group_board_policy_two_ground_planes():
    from kicad_scene.routing.planner import route_board
    board,spec=fixture(multilayer=True)
    request={"groups":[spec],"planes":{"GND":["In1.Cu","In2.Cu"]},
             "max_passes":1,"repair_budget":0}
    candidate,result=route_board(board,request,load_kernel(prefer="python"))
    assert result["status"]=="accepted",result
    assert {r["layer"] for r in candidate["regions"]}=={"In1.Cu","In2.Cu"}
    assert len({r["id"] for r in candidate["regions"]})==len(candidate["regions"])


def test_dense_group_explicit_access_anchors():
    board,spec=fixture()
    del spec["sections"]
    # Neighboring land blocks the inflated trunk envelope at the pad row,
    # while the actual individual traces can escape horizontally.
    board["pads"].append({"id":"P0:neighbor","part":"P0","pin":"2","at":[2,4.25],
                          "net":"GND","shape":rect([1.2,4.1,2.8,4.4]),"drill_mm":0,
                          "plated":False,"layers":["F.Cu"]})
    blocked,report=route_group(board,spec,load_kernel(prefer="python"))
    assert report["status"]=="blocked",report
    assert blocked==board
    spec["access_points"]={"from":[4,5],"to":[16,5]}
    routed,report=route_group(board,spec,load_kernel(prefer="python"))
    assert report["status"]=="accepted",report
    assert audit(routed)["joined_links"]==2
    assert audit_group(routed,spec,report)["status"]=="accepted"
    assert not audit(routed)["findings"]
    spec["access_points"]["to"]=[21,5]
    with pytest.raises(ValueError,match="invalid group access anchors"):
        route_group(board,spec,load_kernel(prefer="python"))


def spec_with_auxiliary():
    board,spec=fixture()
    board['parts'].append({'id':'P2','origin':[2,3.5],'fixed':True,'envelope':rect([1.85,3.35,2.15,3.65])})
    board['pads'].append({'id':'P2:pad','part':'P2','pin':'1','at':[2,3.5],'net':'P','shape':rect([1.875,3.375,2.125,3.625]),'layers':['F.Cu'],'drill_mm':0,'plated':False})
    spec['sections']=[{'layer':'F.Cu','points':[[4,5],[16,5]]}]
    spec['escape_width_mm']=.12
    spec['members'][0]['escapes']={'from':[[3,4.75]],'to':[]}
    spec['members'][0]['auxiliary']=[{'from':'P2:pad','to':'P0:pad','layer':'F.Cu','width_mm':.12,'max_length_mm':1.5}]
    spec['require_all_terminals']=True
    return board,spec


def test_group_explicit_escape_and_auxiliary():
    board,spec=spec_with_auxiliary()
    candidate,report=route_group(board,spec)
    assert report['status']=='accepted',report
    assert report['escape_tracks'] and len(report['auxiliary'])==1
    assert report['skew_mm']==0
    assert audit(candidate)['joined_links']==3
    assert not audit(candidate)['findings']
    assert audit_group(candidate,spec,report)['status']=='accepted'
    broken=copy.deepcopy(candidate)
    identifier=report['auxiliary'][0]['tracks'][0]
    broken['tracks']=[t for t in broken['tracks'] if t['id']!=identifier]
    assert audit_group(broken,spec,report)['status']=='blocked'
    falsified=copy.deepcopy(report);falsified['escape_tracks']=[]
    assert audit_group(candidate,spec,falsified)['status']=='blocked'


def test_auxiliary_failure_rolls_back_entire_group():
    board,spec=spec_with_auxiliary()
    spec['members'][0]['auxiliary'][0]['max_length_mm']=1
    candidate,report=route_group(board,spec)
    assert report['status']=='blocked' and candidate==board
    spec['members'][0]['auxiliary']=[]
    candidate,report=route_group(board,spec)
    assert report['status']=='blocked' and candidate==board


def test_escape_width_respects_profile():
    board,spec=spec_with_auxiliary()
    board['constraints']={'track_width_mm':.15}
    with pytest.raises(ValueError,match='escape width below'):
        route_group(board,spec)


def test_pair_spacing_budget_and_independent_recheck():
    board,spec=fixture()
    spec['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':0}
    candidate,report=route_group(board,spec)
    assert report['status']=='accepted',report
    assert report['pair_spacing']['pass']
    assert audit_group(candidate,spec,report)['pair_spacing']['pass']
    board,spec=spec_with_auxiliary()
    spec['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':5}
    candidate,report=route_group(board,spec)
    assert report['status']=='accepted',report
    assert any(v['separated_mm']>1 for v in report['pair_spacing']['members'].values())
    spec['pair_spacing']['max_separated_mm']=.1
    result=audit_group(candidate,spec,report)
    assert result['status']=='blocked' and not result['pair_spacing']['pass']
    rejected,report=route_group(board,spec)
    assert rejected==board and report['status']=='blocked'
    assert 'separated length' in report['reason']
    spec['pair_spacing']['max_gap_mm']=.3
    with pytest.raises(ValueError,match='maximum gap below'):
        route_group(board,spec)
