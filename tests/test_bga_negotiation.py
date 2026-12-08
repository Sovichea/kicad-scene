from copy import deepcopy
from test_bga_layers import fixture
from kicad_scene.routing.bga_negotiation import object_owners, launch_blockers, ripup_units, commit_if_improved
from kicad_scene.routing.bga_layers import route_bga_bundle
from kicad_scene.routing.geometry import audit,digest


def test_launch_blocker_detection_and_atomic_ripup():
    b,s=fixture();b['nets'].append('SIG_X');b['vias'].append({'id':'normal-via','net':'SIG_X','at':[4.4,5.6],'diameter_mm':.48,'drill_mm':.25,'layers':b['layers']})
    b['vias'].append({'id':'fixed-ground','net':'GND','at':[3.6,5.6],'diameter_mm':.48,'drill_mm':.25,'layers':b['layers']})
    s['baseline_digest']=digest(b);original=deepcopy(b);owners=object_owners(b,{'group':s},{'group':{'status':'blocked'}},{'SIG_X'})
    assert not audit(b)['findings']
    diag=launch_blockers(b,s,owners)
    assert any(x['shift']==[.4,-.4] and x['blockers']==['SIG_X'] and not x['fixed'] for x in diag['banks'][0])
    assert any(x['shift']==[-.4,-.4] and x['fixed'] for x in diag['banks'][0])
    c=ripup_units(b,['SIG_X'],owners,{'group':s});assert b==original
    assert {v['id'] for v in c['vias']}=={'fixed-ground'}
    result,r=commit_if_improved(b,c);assert result==b and r['rolled_back']


def test_whole_group_shared_returns_and_final_rollback():
    b,s=fixture();c,r=route_bga_bundle(b,s,['In2.Cu']);assert r['status']=='accepted'
    original=deepcopy(c);owners=object_owners(c,{'group':s},{'group':r},set())
    q=ripup_units(c,['group'],owners,{'group':s});assert not q['tracks'] and not q['vias'] and c==original
    result,gate=commit_if_improved(c,q);assert result==c and gate['rolled_back'] and not gate['preserves_previous']
    # Same physical route is an improvement relative to the original baseline.
    result,gate=commit_if_improved(b,c);assert result==c and gate['status']=='accepted'
    shared=next(v for v in c['vias'] if v['id'].startswith('return:'))
    owners[shared['id']].add('another-group')
    q=ripup_units(c,['group'],owners,{'group':s});assert shared in q['vias']


def test_multi_blocker_plan_ranking_and_bounded_orders():
    from kicad_scene.routing.bga_negotiation import negotiation_plans,negotiation_orders
    reports={'A':{'status':'blocked'},'B':{'status':'blocked'},'C':{'status':'accepted'},'D':{'status':'accepted'}}
    def d(*sets):return {'options':[{'blockers':list(s)} for s in sets]}
    diag={'A':d(('C','X'),('X','C'),('C','D'),('fixed',)), 'B':d(('D','X'),('C','D','X'))}
    plans=list(negotiation_plans(diag,reports,{'X'},max_blockers=3))
    assert plans==[{'target':'A','blockers':['C','X']},{'target':'B','blockers':['D','X']},{'target':'A','blockers':['C','D']},{'target':'B','blockers':['C','D','X']}]
    orders=list(negotiation_orders('B',['C','D','X'],reports,max_orders=3))
    assert len(orders)==3 and len(set(orders))==3 and all(set(o)=={'B','C','D'} for o in orders)
    assert list(negotiation_plans(diag,reports,{'X'},max_blockers=1))==[]


def test_reject_improvement_that_changes_fixed_design_inputs():
    b,s=fixture();c,r=route_bga_bundle(b,s,['In2.Cu']);assert r['status']=='accepted'
    c['rules']['clearance_mm']*=.9
    out,gate=commit_if_improved(b,c)
    assert out==b and gate['rolled_back'] and not gate['preserves_fixed_inputs']
