import copy
import json

import pytest
from shapely.geometry import box

from kicad_scene.routing.fanout_construct import construct, _allocate
from kicad_scene.routing.fanout_audit import template, verify, placement_key
from test_fanout_audit import fixture, rect


def test_joint_draft_audited_and_revision_bound():
    board, _ = fixture()
    before = copy.deepcopy(board)
    request = {'layers':['F.Cu','B.Cu'], 'width_mm':.2, 'radius_mm':4,
               'via':{'diameter_mm':.4,'drill_mm':.2}, 'max_options_per_pad':12}
    plan, allocation, report, svg = construct(board,request)
    assert board == before
    assert report['status'] == 'pass', report['findings']
    assert allocation['allocated_pads'] == 2
    assert allocation['requirement_review']['status']=='no-blocker-detected'
    assert not allocation['requirement_review']['affected_pads']
    assert plan['placement_digest'] == placement_key(board)
    assert all(r['destination']['onward_at'] for r in plan['pads'] if r['strategy'].startswith('constructed'))
    assert verify(board, plan) == (report,svg)
    broken = copy.deepcopy(plan)
    row = next(r for r in broken['pads'] if r['strategy'].startswith('constructed'))
    row['destination']['onward_at'] = [0,0]
    assert verify(board,broken)[0]['status'] == 'failed'


def test_joint_allocator_selects_alternative_not_greedy():
    board,_=fixture()
    def option(pid, net, g, cost):
        return {'pid':pid,'net':net,'geoms':{'F.Cu':g},'hole':None,'onward':None,'cost':cost}
    opts=[option('p1','A',box(1,1,2,2),1),
          option('p1','A',box(4,1,5,2),3),
          option('p2','B',box(1.5,1,2.5,2),1)]
    selected,status,conflicts=_allocate(board,opts,5)
    assert selected==[1,2] and status=='catalog-optimal' and conflicts==1


def test_planner_does_not_accept_bare_via_or_blocked_pad():
    board,_=fixture()
    # A surrounding keepout blocks every route, including through-vias.
    board['keepouts']=[{'id':'block','layers':['F.Cu','B.Cu'],'shape':rect(0,0,12,12)}]
    plan, allocation, report, _=construct(board,{'layers':['F.Cu','B.Cu'],
                        'via':{'diameter_mm':.4,'drill_mm':.2},'radius_mm':3})
    assert allocation['allocated_pads']==0 and len(allocation['unallocated'])==2
    assert report['status']=='failed' and not plan['tracks'] and not plan['vias']
    review=allocation['requirement_review']
    assert review['status']=='blocked-review' and len(review['affected_pads'])==2
    assert review['requested_via']=={'diameter_mm':.4,'drill_mm':.2}
    assert review['equal_drill_center_spacing_mm']==pytest.approx(.2+review['hole_to_hole_clearance_mm'])
    assert all(r['allocation_reason']=='no-candidate' for r in review['affected_pads'])
    assert review['board_digest']==allocation['board_digest']
    assert 'human decision' in review['decision_rule']
    assert 'not proof' in review['limitations']


def test_constraints_and_protected_layers_preserved():
    board,_=fixture()
    seed=template(board)
    seed['protected_layers']=['B.Cu']
    seed['net_requirements']={'A':{'min_track_width_mm':.25,'allowed_layers':['F.Cu']}}
    plan, _, report, _=construct(board,{'layers':['F.Cu'],'width_mm':.2,'radius_mm':4},seed)
    assert plan['net_requirements']==seed['net_requirements']
    assert report['status']=='pass',report['findings']
    assert all(t['width_mm']>=.25 for t in plan['tracks'] if t['net']=='A')
    with pytest.raises(ValueError,match='protected'):
        construct(board,{'layers':['F.Cu','B.Cu']},seed)
    with pytest.raises(ValueError,match='transit policy'):
        construct(board,{'layers':['F.Cu'],'via':{'diameter_mm':.4,'drill_mm':.2}},seed)
    seed['placement_digest']='stale'
    with pytest.raises(ValueError,match='revision-bound'):
        construct(board,{'layers':['F.Cu']},seed)


def test_cli_writes_complete_evidence_without_overwriting(tmp_path):
    from kicad_scene.cli import main
    board,_=fixture()
    b=tmp_path/'board.json';b.write_text(json.dumps(board))
    q=tmp_path/'request.json';q.write_text(json.dumps({'layers':['F.Cu'],'radius_mm':4}))
    p=tmp_path/'draft.json'
    args=['fanout-plan',str(b),'--request',str(q),'-o',str(p)]
    assert main(args)==0
    assert p.with_suffix('.audit.svg').exists()
    assert json.loads(p.with_suffix('.audit.json').read_text())['status']=='pass'
    assert main(args)==2


def test_grid_and_via_continuation_when_top_escape_is_enclosed():
    board,_=fixture()
    board['keepouts']=[{'id':str(i),'layers':['F.Cu'],'shape':rect(*bounds)}
                      for i,bounds in enumerate([(2.4,2.4,2.9,7.6),(7.1,2.4,7.6,7.6),
                                                  (2.4,2.4,7.6,2.9),(2.4,7.1,7.6,7.6)])]
    request={'layers':['F.Cu','B.Cu'],'width_mm':.2,'via':{'diameter_mm':.4,'drill_mm':.2},
             'max_options_per_pad':24,'grid_mm':.1,'radius_mm':5}
    plan,allocation,report,_=construct(board,request)
    assert report['status']=='pass',report['findings']
    assert allocation['allocated_pads']==2
    assert len(plan['vias'])==2
    assert all(r['destination']['layer']=='B.Cu' for r in plan['pads'] if r['strategy'].startswith('constructed'))


def test_bounded_solver_without_incumbent_has_feasible_partial(monkeypatch):
    from types import SimpleNamespace
    board,_=fixture()
    opts=[{'pid':p,'net':n,'geoms':{'F.Cu':g},'hole':None,'onward':None,'cost':c}
          for p,n,g,c in [('p1','A',box(1,1,2,2),1),('p1','A',box(4,1,5,2),3),('p2','B',box(1.5,1,2.5,2),1)]]
    monkeypatch.setattr('kicad_scene.routing.fanout_construct.milp',lambda *a,**k:SimpleNamespace(status=1,x=None))
    selected,status,_=_allocate(board,opts,1)
    assert selected==[1,2] and status=='bounded-greedy'


def test_grid_budget_and_nominal_width():
    board,_=fixture()
    board['constraints']={'net_nominal':{'A':{'track_width':.25}},'net_min_track_width_mm':{'A':.2}}
    request={'layers':['F.Cu'],'width_mm':.15,'radius_mm':4}
    plan,_,report,_=construct(board,request)
    assert report['status']=='pass',report['findings']
    assert all(t['width_mm']==.25 for t in plan['tracks'] if t['net']=='A')
    request['net_widths']={'A':.15}
    plan,_,report,_=construct(board,request)
    assert report['status']=='pass',report['findings']
    assert all(t['width_mm']==.2 for t in plan['tracks'] if t['net']=='A')
    request['grid_mm']=.01
    with pytest.raises(ValueError,match='grid step'):
        construct(board,request)


def test_mixed_width_launch_is_bounded_and_independently_verified():
    from test_fanout_audit import pad, track
    board, _ = fixture()
    # A narrow gap adjacent to the launch, then ample space outside it.
    board['parts'].append({'id':'X','origin':[3.6,4.5],'fixed':True,'envelope':rect(3.4,3.5,3.8,4.3),'layer':'B.Cu'})
    board['pads'].append(pad('X:1','X','GND',[3.6,4.0],[3.55,3.7,3.85,4.3]))
    seed=template(board)
    seed['net_requirements']={'A':{'min_track_width_mm':.6}}
    seed['neckdowns']={'U1:1':{'min_width_mm':.15,'max_length_mm':1.5,'reason':'synthetic restricted launch'}}
    plan,_,report,_=construct(board,{'layers':['F.Cu'],'radius_mm':4,'grid_mm':.1},seed)
    assert report['status']=='pass',report['findings']
    a=[t for t in plan['tracks'] if t['net']=='A']
    assert any(t['width_mm']<.6 for t in a) and any(t['width_mm']>=.6 for t in a)
    assert next(r for r in report['pads'] if r['pad']=='U1:1')['onward_reservation']['width_mm']>=.6
    for bad in ('shorten','unclaimed','disconnected'):
        broken=copy.deepcopy(plan)
        if bad=='shorten':broken['neckdowns']['U1:1']['max_length_mm']=.01
        elif bad=='unclaimed':broken['tracks'].append(track('rogue','A','F.Cu',[10,10],[11,10],.15))
        else:next(t for t in broken['tracks'] if t['net']=='A' and t['width_mm']<.6)['a']=[3.2,3.99]
        assert verify(board,broken)[0]['status']=='failed'
    from kicad_scene.routing.fanout_audit import preserve_scope
    with pytest.raises(ValueError,match='reopening M3'):
        preserve_scope(seed,{**seed,'neckdowns':{}})


def test_protected_plane_transit_requires_windows_and_named_reservation():
    from test_fanout_audit import pad, row
    from kicad_scene.routing.fanout_audit import preserve_scope
    from kicad_scene.workflow_memory import _preserve_copper
    board,plan=fixture()
    board['layers'].insert(1,'In1.Cu')
    plan['vias'][0]['layers']=list(board['layers'])
    board['parts'].append({'id':'G1','origin':[10,10],'layer':'B.Cu','fixed':True,'envelope':rect(9.7,9.7,10.3,10.3)})
    land=pad('G1:1','G1','GND',[10,10],[9.8,9.8,10.2,10.2],'In1.Cu')
    board['pads'].append(land);plan['pads'].append(row(land,'not-required'))
    board['regions']=[{'id':'ground','net':'GND','layer':'In1.Cu','shape':rect(.5,.5,11.5,11.5),
                       'fill_status':'stored','fills':[{'shape':rect(.5,.5,11.5,11.5)}]}]
    plan['protected_layers']=['In1.Cu']
    plan['refill_regions']=['ground']
    plan['reference_windows']=[{'id':'return','region':'ground','shape':rect(9,9,10,10)}]
    report,_=verify(board,plan)
    assert any(f[0]=='protected-via-transit' for f in report['findings'])
    plan['via_transit']={'layers':['In1.Cu'],'reason':'synthetic explicit return window'}
    report,_=verify(board,plan)
    assert report['status']=='pass',report['findings']
    with pytest.raises(ValueError,match='reopening M3'):
        preserve_scope(plan,{k:v for k,v in plan.items() if k!='via_transit'})
    broken=copy.deepcopy(plan);broken['reference_windows']=[]
    with pytest.raises(ValueError,match='reference window'):
        verify(board,broken)
    broken=copy.deepcopy(plan);broken['reference_windows'][0]['shape']=rect(4,3.8,4.4,4.2)
    assert any(f[0]=='protected-via-transit' for f in verify(board,broken)[0]['findings'])
    current=copy.deepcopy(board);current['vias']=copy.deepcopy(plan['vias'])
    current['vias'][0]['id']='unreserved'
    with pytest.raises(ValueError,match='unreserved via transit'):
        _preserve_copper(board,current,plan)
    # Construct on both unprotected layers, using protected-plane transit.
    seed=template(board)
    for key in ('protected_layers','refill_regions','reference_windows','via_transit'):
        seed[key]=plan[key]
    board['keepouts']=[{'id':str(i),'layers':['F.Cu'],'shape':rect(*bounds)}
                      for i,bounds in enumerate([(2.4,2.4,2.9,7.6),(7.1,2.4,7.6,7.6),
                                                  (2.4,2.4,7.6,2.9),(2.4,7.1,7.6,7.6)])]
    seed['placement_digest']=placement_key(board)
    generated,_,result,_=construct(board,{'layers':['F.Cu','B.Cu'],'via':{'diameter_mm':.4,'drill_mm':.2},
                                    'grid_mm':.1,'radius_mm':5},seed)
    assert result['status']=='pass',result['findings']
    assert len(generated['vias'])==2
    assert not any(t['layer']=='In1.Cu' for t in generated['tracks'])


def test_keepout_exact_boundary_contact_not_interior_intrusion():
    from kicad_scene.routing.geometry import audit
    board,_=fixture()
    board['rules']['strict_pad_checks']=True
    board['keepouts']=[{'id':'edge','layers':['F.Cu'],'shape':rect(3.35,3.85,3.9,4.15)}]
    assert not any(f[0]=='edge_or_keepout' for f in audit(board)['findings'])
    board['keepouts'][0]['shape']=rect(3.349,3.85,3.9,4.15)
    assert ['edge_or_keepout','F.Cu','U1:1'] in audit(board)['findings']


def test_shared_same_net_escape_requires_independent_full_width_peer():
    board,_=fixture()
    board['pads'][1]['net']='A'
    seed=template(board)
    seed['net_requirements']={'A':{'min_track_width_mm':.2}}
    seed['shared_escape_nets']={'A':'synthetic shared trunk sized for both pads'}
    plan,_,report,_=construct(board,{'layers':['F.Cu'],'radius_mm':4},seed)
    assert report['status']=='pass',report['findings']
    assert any(r['strategy']=='constructed-shared' for r in plan['pads'])
    # Independent solver regression: no mutual/cyclic escape or reliance on
    # a narrow peer path whose electrical aggregate current is unspecified.
    a={'pid':'p1','net':'A','geoms':{},'hole':None,'onward':None,'cost':1,'peer':'p2','full_width':True}
    b={**a,'pid':'p2','peer':'p1'}
    assert _allocate(board,[a,b],5)[0]==[]
    b.update(peer=None,full_width=False)
    assert _allocate(board,[a,b],5)[0]==[1]
    b['full_width']=True
    assert _allocate(board,[a,b],5)[0]==[0,1]


def test_allocator_protects_corridor_endpoint_from_same_net_via():
    from shapely.geometry import Point
    board, _ = fixture()
    def corridor(at, cost):
        return {'pid':'p1', 'net':'A', 'geoms':{}, 'hole':None, 'via':None,
                'dest':{'kind':'corridor','at':at,'layer':'B.Cu'},
                'onward':{'a':at,'b':[at[0]+2,at[1]],'width_mm':1.0,'layer':'B.Cu'}, 'cost':cost}
    via={'pid':'p2','net':'A','geoms':{},'hole':Point(4,4).buffer(.1),'onward':None,
         'via':{'at':[4,4],'diameter_mm':.4,'layers':['F.Cu','B.Cu']},'cost':1}
    selected,status,conflicts=_allocate(board,[corridor([4.2,4],1),corridor([5,4],2),via],5)
    assert selected==[1,2] and status=='catalog-optimal' and conflicts==1


def test_critical_pad_contract_requires_named_destination_layer_and_budget():
    from test_fanout_audit import pad, track
    from kicad_scene.routing.fanout_audit import preserve_scope
    board,_=fixture()
    board['parts'].append({'id':'X1','origin':[1.5,4.0],'fixed':True,'envelope':rect(1.2,3.7,1.8,4.3)})
    board['pads'].append(pad('X1:1','X1','A',[1.5,4.0],[1.35,3.85,1.65,4.15]))
    seed=template(board)
    seed['critical_nets']=['A']
    spec={'destination_pads':['X1:1'],'allowed_layers':['F.Cu'],'max_length_mm':2.,'max_vias':0,'reason':'Synthetic crystal launch'}
    seed['pad_requirements']={'U1:1':spec}
    plan,_,report,_=construct(board,{'layers':['F.Cu','B.Cu'],'radius_mm':4,'via':{'diameter_mm':.4,'drill_mm':.2}},seed)
    assert report['status']=='pass',report['findings']
    row=next(r for r in plan['pads'] if r['pad']=='U1:1')
    assert row['destination']=={'kind':'pad','id':'X1:1','layer':'F.Cu'}
    assert all(t['layer']=='F.Cu' for t in plan['tracks'] if t['net']=='A')
    assert not any(v['net']=='A' for v in plan['vias'])
    broken=copy.deepcopy(plan)
    broken['pad_requirements']['U1:1']['max_length_mm']=.1
    assert verify(board,broken)[0]['status']=='failed'
    with pytest.raises(ValueError,match='reopening M3'):
        preserve_scope(plan,broken)
    broken=copy.deepcopy(plan)
    broken['pad_requirements']['U1:1']['destination_pads']=['U1:2']
    with pytest.raises(ValueError,match='critical pad targets'):
        verify(board,broken)
    # A formerly legal corridor must not satisfy a now-contracted launch.
    b=copy.deepcopy(plan);r=next(x for x in b['pads'] if x['pad']=='U1:1');r['destination']={'kind':'corridor','id':r['items'][-1],'layer':'F.Cu','at':[1.5,4.]}
    assert verify(board,b)[0]['status']=='failed'


def test_critical_contracts_take_precedence_over_generic_corridors():
    board,_=fixture()
    # Two cheap generic routes each conflict with the single critical path.
    opts=[{'pid':'critical','net':'A','geoms':{'F.Cu':box(1,1,5,2)},'hole':None,'onward':None,'cost':10},
          {'pid':'ordinary1','net':'B','geoms':{'F.Cu':box(1,1,2,2)},'hole':None,'onward':None,'cost':1},
          {'pid':'ordinary2','net':'GND','geoms':{'F.Cu':box(4,1,5,2)},'hole':None,'onward':None,'cost':1}]
    assert _allocate(board,opts,5)[0]==[1,2]
    assert _allocate(board,opts,5,{'critical'})[0]==[0]


def test_netwide_no_via_contract_rejects_unclaimed_critical_via():
    board,plan=fixture()
    plan['net_requirements']={'A':{'allow_vias':False}}
    r,_=verify(board,plan)
    assert r['status']=='failed' and ['net-constraint','v1'] in r['findings']
    seed=template(board);seed['net_requirements']=plan['net_requirements']
    generated,_,r,_=construct(board,{'layers':['F.Cu','B.Cu'],'radius_mm':4,'via':{'diameter_mm':.4,'drill_mm':.2}},seed)
    assert r['status']=='pass',r['findings']
    assert not any(v['net']=='A' for v in generated['vias'])


def test_joint_conflict_reports_chain_without_claiming_global_impossibility():
    board, _ = fixture()
    def option(pid, net, copper, cost, **kwargs):
        return {'pid': pid, 'net': net, 'geoms': {'F.Cu': copper},
                'hole': None, 'onward': None, 'cost': cost, **kwargs}
    opts = [option('p1', 'A', box(1, 1, 2, 2), 1),
            option('p2', 'B', box(1.5, 1, 2.5, 2), 1),
            option('p2', 'B', box(4, 4, 5, 5), 2, peer='p3')]
    details = {}
    selected, status, conflicts = _allocate(board, opts, 5, {'p1'}, recovery=details)
    assert selected == [0] and status == 'catalog-optimal' and conflicts == 1
    assert details == {'p2': {
        'retained_candidates': 2, 'candidates_unblocked_by_current_selection': 0,
        'selected_blockers': [{'pad': 'p1', 'blocked_candidates': 1,
                              'reasons': ['copper-clearance:F.Cu']}],
        'unsatisfied_shared_peers': [{'pad': 'p3', 'affected_candidates': 1}],
    }}


def test_joint_drill_blocker_counts_a_candidate_once_across_rules():
    from shapely.geometry import Point
    board, _ = fixture()
    opts = [{'pid': pid, 'net': net, 'geoms': {'F.Cu': box(1, 1, 2, 2)},
             'hole': Point(1.5, 1.5).buffer(.1), 'onward': None, 'cost': 1}
            for pid, net in [('a', 'A'), ('b', 'B')]]
    details = {}
    selected, _, _ = _allocate(board, opts, 5, {'a'}, recovery=details)
    assert selected == [0]
    assert details['b']['selected_blockers'] == [
        {'pad': 'a', 'blocked_candidates': 1,
         'reasons': ['copper-clearance:F.Cu', 'drill-spacing']}]


def test_placement_pressure_counts_pads_and_collapses_filled_fragments():
    from kicad_scene.routing.fanout_construct import _placement_pressure

    board = {'pads': [{'id': 'U1:1', 'part': 'U1'}, {'id': 'U1:2', 'part': 'U1'},
                      {'id': 'R1:1', 'part': 'R1'}], 'tracks': [], 'vias': [],
             'regions': [{'id': 'power'}]}
    def rejection(obj, count):
        return {'reason': 'copper', 'object': obj, 'rejected_checks': count}
    allocation = {'blocker_diagnostics': {
        'U1:1': [rejection('power:fill:1', 1), rejection('power:fill:2', 1),
                 rejection('R1:1', 10_000)],
        'U1:2': [rejection('power:fill:3', 1)],
        'not-failed': [rejection('R1:1', 1)]}}
    allocation['joint_recovery'] = {'pads': {'U1:2': {
        'selected_blockers': [{'pad': 'U1:1', 'blocked_candidates': 4}]}}}
    result = _placement_pressure(board, allocation, ['U1:2', 'U1:1'])
    shared, competing, neighbor = result['highest_pressure']
    assert shared['object'] == 'power' and shared['affected_pad_count'] == 2
    assert shared['affected_pads'] == ['U1:1', 'U1:2']
    assert 'preserve' in shared['suggested_trial']
    assert neighbor['object_part'] == 'R1' and 'neighboring' in neighbor['suggested_trial']
    assert competing['reason'] == 'competing-escape'
    assert _placement_pressure(board, allocation, [])['highest_pressure'] == []
