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


def write_evidence(folder, name, board, plan=None, *, critical_nets=()):
    if plan is None:
        plan={"schema":"pcb-fanout-plan/1","critical_nets":list(critical_nets),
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


def test_exact_thermal_via_and_mechanical_approval_do_not_waive_other_findings():
    from kicad_scene.routing.fanout_audit import placement_key, preserve_scope, require_m4
    from kicad_scene.routing.geometry import digest
    board, plan = fixture()
    board['parts'].append({'id':'H1','origin':[6.9,6.9],'fixed':True,'envelope':rect(6.8,6.8,7.5,7.5)})
    via=plan['vias'][0]
    via['at']=[3.2,4]
    plan['tracks'][0]['b']=[3.2,4.0+.01]
    plan['tracks'][1]['a']=via['at']
    board['rules']['smd_drill_clearance_mm']=.05
    assert verify(board,plan)[0]['status']=='failed'
    plan['mechanical_exceptions']=[{'parts':['H1','U1'],'placement_digest':placement_key(board),
                                    'approval':'synthetic reviewed pair','reason':'fixture'}]
    land=board['pads'][0]
    plan['via_in_pad']={land['id']:{'approval':'synthetic assembly approval','reason':'fixture',
                                  'pad_digest':digest(land),'vias':{via['id']:digest(via)}}}
    assert verify(board,plan)[0]['status']=='pass'
    actual=copy.deepcopy(board)
    actual['tracks']=copy.deepcopy(plan['tracks']);actual['vias']=copy.deepcopy(plan['vias'])
    with pytest.raises(ValueError,match='not materialized'):
        require_m4(actual,plan)
    from kicad_scene.routing.fanout_audit import materialize
    report,svg=verify(board,plan)
    actual=materialize(board,plan,report,svg.encode())
    require_m4(actual,plan)
    # Move an approved via while retaining its ID: approval must not transfer.
    via['at']=[3.22,4]
    report,_=verify(board,plan)
    assert report['metrics']['unauthorized_via_in_pad']==1
    # An approval cannot silently disappear or change after M3.
    altered=copy.deepcopy(plan);altered['mechanical_exceptions']=[]
    with pytest.raises(ValueError,match='reopening M3'):
        preserve_scope(plan,altered)
    board['parts'][1]['origin'][0]+=.1
    with pytest.raises(ValueError,match='exact placement'):
        verify(board,plan)


def test_named_intermediate_pad_is_conductive_but_not_an_escape_destination():
    board,plan=fixture()
    mid=pad('U1:EP','U1','A',[5,4],[4.5,3.8,5.5,4.2])
    board['pads'].append(mid)
    board['parts'].append({'id':'R1','origin':[8,4],'fixed':True,'envelope':rect(7.8,3.8,8.2,4.2)})
    end=pad('R1:1','R1','A',[8,4],[7.9,3.9,8.1,4.1])
    board['pads'].append(end)
    plan['vias']=[]
    plan['tracks']=[track('a','A','F.Cu',[3.2,4],[4.6,4]),
                    track('a-next','A','F.Cu',[5.4,4],[8,4]),plan['tracks'][2]]
    destination={'kind':'pad','id':end['id'],'layer':'F.Cu'}
    plan['pads'][0].update(items=['a',mid['id'],'a-next'],destination=destination)
    plan['pads'].extend([row(mid,'direct',['a-next'],destination),row(end,'not-required')])
    assert verify(board,plan)[0]['status']=='pass'
    plan['pads'][0]['items'].remove(mid['id'])
    assert verify(board,plan)[0]['metrics']['unresolved_destinations']==1
    plan['pads'][0].update(items=['a'],destination={'kind':'pad','id':mid['id'],'layer':'F.Cu'})
    assert verify(board,plan)[0]['metrics']['unresolved_destinations']==1


def test_ordinary_copper_must_be_reserved_before_m4():
    from kicad_scene.workflow_memory import preserve_breakout
    board,plan=fixture()
    plan['critical_nets']=['A']
    candidate=copy.deepcopy(board)
    candidate['tracks']=[copy.deepcopy(plan['tracks'][2])]
    preserve_breakout(board,candidate,plan)
    candidate['tracks'][0]['b']=[1.6,4.7]
    with pytest.raises(ValueError,match='unreserved ordinary'):
        preserve_breakout(board,candidate,plan)


def test_existing_plan_recovers_intermediate_pad_path():
    from kicad_scene.routing.fanout_audit import existing_plan
    board,plan=fixture()
    mid=pad('U1:EP','U1','A',[5,4],[4.5,3.8,5.5,4.2])
    board['pads'].append(mid)
    board['parts'].append({'id':'R1','origin':[8,4],'fixed':True,'envelope':rect(7.8,3.8,8.2,4.2)})
    end=pad('R1:1','R1','A',[8,4],[7.9,3.9,8.1,4.1])
    board['pads'].append(end)
    board['tracks']=[track('a','A','F.Cu',[3.2,4],[4.6,4]),track('a-next','A','F.Cu',[5.4,4],[8,4])]
    draft=existing_plan(board)
    assert any(mid['id'] in r['items'] for r in draft['pads'] if r['pad']=='U1:1')
    report,_=verify(board,draft)
    assert report['metrics']['resolved_escapes']==2
    assert report['metrics']['unresolved_destinations']==1
    assert report['status']=='failed'


def test_disposable_refill_requires_reference_window_and_actual_m4_fill():
    from kicad_scene.routing.fanout_audit import require_m4
    board,plan=fixture()
    board['parts'].append({'id':'G1','origin':[10,10],'layer':'B.Cu','fixed':True,'envelope':rect(9.8,9.8,10.2,10.2)})
    land=pad('G1:1','G1','GND',[10,10],[9.9,9.9,10.1,10.1],'B.Cu')
    board['pads'].append(land);plan['pads'].append(row(land,'not-required'))
    region={'id':'ground','net':'GND','layer':'B.Cu','shape':rect(.5,.5,11.5,11.5),
            'fill_status':'stored','fills':[{'shape':rect(.5,.5,11.5,11.5)}]}
    board['regions'].append(region)
    assert verify(board,plan)[0]['status']=='failed'
    plan['refill_regions']=['ground']
    with pytest.raises(ValueError,match='explicit protected reference window'):
        verify(board,plan)
    plan['reference_windows']=[{'id':'return','region':'ground','shape':rect(9,9,10,10)}]
    baseline=copy.deepcopy(board)
    report,_=verify(board,plan)
    assert report['status']=='pass',report['findings']
    assert board==baseline and report['refill_regions']==['ground']
    # Copper cannot be sacrificed across a protected return window.
    plan['reference_windows'][0]['shape']=rect(5,3.9,6,4.1)
    report,_=verify(board,plan)
    assert any(f[0]=='reference-window' for f in report['findings'])
    # A computed candidate fill never substitutes for serialized M4 copper.
    region.pop('fills');region['fill_status']='unfilled'
    with pytest.raises(ValueError,match='actual filled copper'):
        require_m4(board,plan)


def test_materialization_preserves_exact_onward_paths_and_requires_complete_evidence(tmp_path):
    from kicad_scene.routing.fanout_audit import materialize, require_materialized, placement_key
    from kicad_scene.cli import main
    board,plan=fixture()
    baseline=copy.deepcopy(board)
    report,svg=verify(board,plan)
    with pytest.raises(ValueError,match='not materialized'):
        require_materialized(board,plan)
    with pytest.raises(ValueError,match='stale or altered'):
        materialize(board,plan,report,b'bad')
    draft=materialize(board,plan,report,svg.encode())
    assert board==baseline and placement_key(board)==placement_key(draft)
    assert len(draft['tracks'])==len(plan['tracks'])+2
    assert require_materialized(draft,plan)['status']=='pass'
    from kicad_scene.workflow_memory import preserve_breakout
    preserve_breakout(board,draft,plan)
    from kicad_scene.routing.fanout_audit import require_m4
    require_m4(draft,plan)
    rechecked, review = verify(draft,plan)
    assert materialize(draft,plan,rechecked,review.encode())==draft
    broken=copy.deepcopy(draft)
    next(t for t in broken['tracks'] if t['id'].startswith('fanout-exit:'))['b']=[0,0]
    assert verify(broken,plan)[0]['status']=='failed'
    bp,pp,rp=write_evidence(tmp_path,'source',board,plan)
    output=tmp_path/'draft.json'
    args=['fanout-audit',str(bp),'--plan',str(pp),'--materialize-report',str(rp),'-o',str(output)]
    assert main(args)==0 and json.loads(output.read_text())==draft
    assert main(args)==2
    partial=copy.deepcopy(plan);partial['pads'][0].update(strategy='unresolved',items=[],destination=None)
    r,s=verify(board,partial)
    with pytest.raises(ValueError,match='incomplete fanout'):
        materialize(board,partial,r,s.encode())
    from kicad_scene.routing.freerouting import route
    with pytest.raises(ValueError,match='not materialized'):
        route(board,{},fanout_plan=plan)


def test_native_materialization_round_trip_and_rules(tmp_path):
    from kicad_scene.routing.native_input import prepare_native
    from kicad_scene.routing.fanout_audit import template, reservation_id, require_materialized
    from kicad_scene.routing.fanout_native import native_candidate
    from test_native_routing_input import _native
    source=_native(tmp_path)
    board=prepare_native(source,preserve_fill=True)
    plan=template(board);plan['additional_dense_parts']=['R1']
    a=next(p for p in board['pads'] if p['part']=='R1')
    b=next(p for p in board['pads'] if p['part']=='R2')
    t=track(reservation_id(board,'example-track'),'A','F.Cu',a['at'],b['at'])
    # The example obstacle on the straight path is near but not touching it.
    plan['tracks']=[t]
    p=next(p for p in plan['pads'] if p['pad']==a['id'])
    p.update(strategy='direct',items=[t['id']],destination={'kind':'pad','id':b['id'],'layer':'F.Cu'})
    report,svg=verify(board,plan)
    assert report['status']=='pass',report['findings']
    output=tmp_path/'candidate.kicad_pcb'
    baseline=source.read_bytes()
    with pytest.raises(ValueError,match='destination rules'):
        native_candidate(source,output,board,plan,report,svg.encode())
    assert not output.exists()
    output.with_suffix('.kicad_pro').write_bytes(source.with_suffix('.kicad_pro').read_bytes())
    native_candidate(source,output,board,plan,report,svg.encode())
    assert source.read_bytes()==baseline
    actual=prepare_native(output,preserve_fill=True)
    assert require_materialized(actual,plan)['status']=='pass'
    assert actual['tracks']==[t]


def test_native_materialization_refills_existing_zone_atomically(tmp_path):
    from kicad_scene import fill_io, constraint_bundle
    from kicad_scene.routing.native_input import prepare_native
    from kicad_scene.routing.fanout_audit import template, reservation_id, require_materialized
    from kicad_scene.routing.fanout_native import native_candidate
    from test_native_routing_input import _native
    source=_native(tmp_path)
    text=source.read_text().rstrip()
    anchor='''(footprint "Test:Through" (layer "F.Cu") (at 7 9)
        (property "Reference" "J1")
        (fp_rect (start -0.6 -0.6) (end 0.6 0.6) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
        (pad "1" thru_hole circle (at 0 0) (size 1 1) (drill 0.5) (layers "*.Cu" "*.Mask") (net 2 "B")))'''
    zone='''(zone (net 2) (net_name "B") (layer "B.Cu")
        (uuid "8ad6d748-e286-41f6-adb1-17a7c5415a1e")
        (hatch edge 0.5) (connect_pads yes (clearance 0.2))
        (min_thickness 0.2) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
        (polygon (pts (xy 0.5 0.5) (xy 19.5 0.5) (xy 19.5 19.5) (xy 0.5 19.5))))'''
    source.write_text(text[:-1]+anchor+zone+')')
    board=prepare_native(source,preserve_fill=True)
    plan=template(board);plan['additional_dense_parts']=['R1']
    a=next(p for p in board['pads'] if p['part']=='R1'); b=next(p for p in board['pads'] if p['part']=='R2')
    plan['tracks']=[track(reservation_id(board,'top1'),'A','F.Cu',a['at'],[2,3]),
                    track(reservation_id(board,'back'),'A','B.Cu',[2,3],[10,3]),
                    track(reservation_id(board,'top2'),'A','F.Cu',[10,3],b['at'])]
    plan['vias']=[{'id':reservation_id(board,f'via{i}'),'net':'A','at':[x,3],
                   'diameter_mm':.6,'drill_mm':.3,'layers':board['layers']} for i,x in enumerate((2,10))]
    p=next(p for p in plan['pads'] if p['pad']==a['id'])
    p.update(strategy='via',items=[r['id'] for r in plan['tracks']+plan['vias']],destination={'kind':'pad','id':b['id'],'layer':'F.Cu'})
    region=board['regions'][0]['id']
    output=tmp_path/'candidate.kicad_pcb'
    output.with_suffix('.kicad_pro').write_bytes(source.with_suffix('.kicad_pro').read_bytes())
    report,svg=verify(board,plan)
    assert report['status']=='failed'
    with pytest.raises(ValueError,match='incomplete fanout'):
        native_candidate(source,output,board,plan,report,svg.encode())
    assert not output.exists() and not fill_io.evidence_path(output).exists()
    plan['refill_regions']=[region]
    plan['reference_windows']=[{'id':'return','region':region,'shape':rect(6,8,8,10)}]
    report,svg=verify(board,plan)
    assert report['status']=='pass',report['findings']
    baseline=source.read_bytes()
    native_candidate(source,output,board,plan,report,svg.encode())
    assert source.read_bytes()==baseline
    actual=prepare_native(output,preserve_fill=True)
    assert actual['regions'][0]['fill_status']=='stored'
    assert require_materialized(actual,plan)['status']=='pass'
    from shapely.geometry import Point
    from kicad_scene.routing.geometry import region_copper
    plane = list(region_copper(actual, actual=True))[0][2]
    assert not plane.intersects(Point(2,3).buffer(.3))
    assert plane.covers(Point(7,9))
    restored,resolver=constraint_bundle.resolver_context(output)
    assert fill_io.freshness(restored,resolver,output)['status']=='fresh'
