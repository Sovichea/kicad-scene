from copy import deepcopy
import math

import pytest

from kicad_scene.milestones import placement_digest, routing_guard
from kicad_scene.routing.geometry import audit, digest, validate
from kicad_scene.routing.group import audit_group, route_group
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.placement import moved_board
from kicad_scene.routing.planning import analyze, render_svg
from kicad_scene.routing.preflight import evaluate
from kicad_scene.routing.transaction import run
from kicad_scene.routing.tuning_windows import review
from test_milestones import ledger
from test_placement_preflight import policy as preflight_policy
from test_routing_groups import fixture as pair_fixture
from test_routing_transaction import fixture, intent, rect


def pair():
    b,s=pair_fixture(turn=True)
    b['tuning_windows']=[dict(id='N-lane',net='N',layer='F.Cu',bounds_mm=[3,5.0,10.5,9],
        axis='x',width_mm=.15,amplitude_mm=1.5,min_leg_mm=.3,self_gap_mm=.15,guard_mm=.15,required_extra_mm=1)]
    s['tuning']={'reservation_ids':['N-lane'],'max_amplitude_mm':1.5,'min_leg_mm':.3,'max_attempts':4,'layer':'F.Cu'}
    return b,s


def test_capacity_and_reserved_pair_skew():
    b,s=pair();original=deepcopy(b)
    w=review(b)[0]
    assert w['template_count']==2 and w['template_extra_mm']==pytest.approx(3.424778)
    c,r=route_group(b,s,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    assert r['tuning'][0]['reservation_id']=='N-lane' and r['tuning'][0]['added_mm']==pytest.approx(1,abs=5e-6)
    assert r['skew_mm']<=s['max_skew_mm'] and audit_group(c,s,r)['status']=='accepted'
    assert not audit(c)['findings'] and b==original
    assert 'Tuning reservation N-lane' in render_svg(b,analyze(b))
    b['tuning_windows'][0]['required_extra_mm']=3.5
    with pytest.raises(ValueError,match='template capacity'):validate(b)
    b,s=pair();b['tuning_windows'][0]['guard_mm']=.1
    with pytest.raises(ValueError,match='guard below'):validate(b)
    b,s=pair();b['keepouts']=[{'id':'overlap','layers':['F.Cu'],'shape':rect([5,7,6,8])}]
    with pytest.raises(ValueError,match='copper keepout'):validate(b)
    b,s=pair();del s['tuning']['reservation_ids'];s['tuning']['region_mm']=[3,5,10.5,9]
    with pytest.raises(ValueError,match='reservation_ids'):route_group(b,s)


def test_other_copper_and_drills_are_excluded_even_if_owner():
    b,s=pair()
    b['tracks']=[{'id':'foreign','net':'P','layer':'F.Cu','a':[4,7],'b':[6,7],'width_mm':.15},
                 {'id':'owner','net':'N','layer':'F.Cu','a':[4,8],'b':[6,8],'width_mm':.15},
                 {'id':'other-layer','net':'P','layer':'B.Cu','a':[4,6],'b':[6,6],'width_mm':.15}]
    b['vias']=[{'id':'owner-via','net':'N','at':[7,7],'diameter_mm':.45,'drill_mm':.2,'layers':b['layers']}]
    f=audit(b)['findings']
    assert ['tuning_window_copper','N-lane','foreign'] in f
    assert ['tuning_window_copper','N-lane','owner-via'] in f
    assert ['tuning_window_drill','N-lane','owner-via'] in f
    assert not any(row[0].startswith('tuning_window') and row[-1] in ('owner','other-layer') for row in f)
    b['parts'][0]['fixed']=False
    with pytest.raises(ValueError,match='courtyard intersects tuning window'):
        moved_board(b,{'P0':{'origin':[5,6]}},{'P0'})


def test_branch_router_preserves_foreign_lane_and_owner_can_use_it():
    b=fixture();b['keepouts']=[]
    b['tuning_windows']=[dict(id='window',net='other',layer='upper',bounds_mm=[203,302,207,304],
        axis='x',width_mm=.2,amplitude_mm=.5,min_leg_mm=.4,self_gap_mm=.2,guard_mm=.15,required_extra_mm=.3)]
    k=load_kernel(prefer='python');i=intent(b);i.update(active_layers=['upper'],max_vias=0)
    i['costs']['layer_weights']=[1]
    out,r=run(b,i,k)
    assert r['status']=='accepted',r
    assert sum(math.dist(t['a'],t['b']) for t in out['tracks'])>8.1
    assert not audit(out)['findings']
    b['tuning_windows'][0]['net']='data';i['baseline_digest']=digest(b)
    out,r=run(b,i,k)
    assert r['status']=='accepted',r
    assert sum(math.dist(t['a'],t['b']) for t in out['tracks'])==pytest.approx(8)


def test_preflight_actual_tuned_group_and_reference_pending():
    b,s=pair();p=preflight_policy(b);p.update(allowed_layers=['F.Cu','B.Cu'],protected_layers=['In1.Cu','In2.Cu'],
        protected_nets=['GND'],ordinary_nets=[],critical_group_trials=[s])
    out,r=evaluate(b,p,load_kernel(prefer='python'))
    assert r['status']=='candidate_connected',r
    assert r['groups'][0]['route']['tuning'][0]['reservation_id']=='N-lane'
    assert r['draft_group_intents'][0]['schema']=='pcb-route-group/1'
    assert r['tuning_windows'][0]['status']=='space_budget_only'
    s['reference']={'net':'GND','layers':{'F.Cu':'In1.Cu'},'max_uncovered_mm':0}
    out,r=evaluate(b,p,load_kernel(prefer='python'))
    assert r['status']=='marginal_or_untested' and r['groups'][0]['status']=='reference_pending',r
    assert audit(out)['joined_links']==2


def test_approval_guard_freezes_reservations_and_requires_explicit_tuning(tmp_path):
    path,b,_=ledger(tmp_path)
    before=placement_digest(b)
    b['tuning_windows']=[]
    assert placement_digest(b)!=before
    del b['tuning_windows']
    i={'schema':'pcb-route-group/1','protected_layers':[],'group':{'members':[{'net':'P0'}],'tuning':{'region_mm':[1,2,3,4]}}}
    with pytest.raises(ValueError,match='M3 reservation_ids'):routing_guard(path,'critical',b,i)
