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
