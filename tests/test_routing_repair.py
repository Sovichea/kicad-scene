"""Local copper edits are atomic, scoped and independently verified."""
import copy
import pytest
from test_drc import board_data as raw_board_data

def board_data():
    b=raw_board_data()
    for p in b["parts"]:p["fixed"]=True
    return b
from kicad_scene.routing.geometry import digest
from kicad_scene.routing.repair import evaluate_repair, repair


def intent(board, **changes):
    return dict(schema='pcb-route-repair/1', baseline_digest=digest(board),
                allowed_nets=['A'], protected_nets=['B'], protected_layers=[],
                region_mm=[1,1,11,5], **changes)


def test_move_via_preserves_incident_junction_and_connections():
    b=board_data()
    b['tracks']=[dict(id='left',net='A',layer='F.Cu',a=[2,2],b=[5,2],width_mm=.3),
                 dict(id='right',net='A',layer='F.Cu',a=[5,2],b=[10,2],width_mm=.3)]
    before=copy.deepcopy(b)
    c,r=evaluate_repair(b,intent(b,move_vias=[dict(id='v1',at=[5,3])]))
    assert r['status']=='accepted',r
    assert b==before and c['vias'][0]['at']==[5,3]
    assert c['tracks'][0]['b']==c['tracks'][1]['a']==[5,3]


def test_lost_connection_rolls_back():
    b=board_data()
    c,r=evaluate_repair(b,intent(b,edits={'tracks':{'remove':['t1']}}))
    assert c==b and r['status']=='rejected'
    assert r['candidate_digest']==digest(b)
    assert any('lost existing connection' in x for x in r['verification']['issues'])


def test_scope_and_stale_intent_rejected():
    b=board_data()
    with pytest.raises(ValueError,match='outside bounded region'):
        repair(b,intent(b,move_vias=[dict(id='v1',at=[5,8])]))
    with pytest.raises(ValueError,match='protected or unrelated'):
        repair(b,intent(b,edits={'tracks':{'add':[dict(id='bad',net='B',layer='F.Cu',a=[2,3],b=[5,3],width_mm=.3)]}}))
    i=intent(b);i['baseline_digest']='stale'
    with pytest.raises(ValueError,match='stale'):
        repair(b,i)


def test_explicit_rebuild_accepted():
    b=board_data()
    track=dict(id='replacement',net='A',layer='F.Cu',a=[2,2],b=[10,2],width_mm=.4)
    c,r=evaluate_repair(b,intent(b,edits={'tracks':{'remove':['t1'],'add':[track]}}))
    assert r['status']=='accepted',r
    assert c['tracks']==[track]


def test_reserved_zone_change_requires_explicit_scope():
    b=board_data()
    b['regions']=[dict(id='power',net='A',layer='B.Cu',fill_status='unfilled',reserve_outline=True,
        shape=dict(kind='rect',bounds=[2,1.5,10,2.5]),connect_clearance=.2,min_thickness=.2)]
    edit=dict(id='power',shape=dict(kind='rect',bounds=[2,1.5,10,3]))
    c,r=repair(b,intent(b,zone_edits=[edit]))
    assert r['electrical_requalification_required'] and r['changed_zones']==['power']
    assert c['regions'][0]['shape']==edit['shape']
    assert b['regions'][0]['shape']!=edit['shape']
    b['regions'][0]['reserve_outline']=False
    with pytest.raises(ValueError,match='reserved refillable'):
        repair(b,intent(b,zone_edits=[edit]))


def test_cli_repair_accepts_explicit_rebuild(tmp_path):
    import json, subprocess, sys
    b=board_data()
    source=tmp_path/'parent.json'; source.write_text(json.dumps(b))
    track=dict(id='replacement',net='A',layer='F.Cu',a=[2,2],b=[10,2],width_mm=.4)
    request=tmp_path/'intent.json'; request.write_text(json.dumps(intent(b,edits={'tracks':{'remove':['t1'],'add':[track]}})))
    out=tmp_path/'candidate.json'; report=tmp_path/'report.json'
    p=subprocess.run([sys.executable,'-m','kicad_scene','route',str(source),'--backend','bounded','--checkpoint','--intent',str(request),'-o',str(out),'--report',str(report),'--format','json'],capture_output=True,text=True,timeout=30)
    assert p.returncode==0,p.stdout+p.stderr
    assert json.loads(out.read_text())['tracks']==[track]
    assert json.loads(report.read_text())['status']=='checkpoint-accepted'
