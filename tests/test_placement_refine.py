from copy import deepcopy
import json

import pytest

from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.refine import refine, main
from test_placement_preflight import bundle_board, policy as preflight_policy
from test_routing_transaction import rect


def reversed_board():
    b=bundle_board();b['parts'][1]['fixed']=False;b['parts'][1]['angle']=0
    for i,p in enumerate(b['pads'][3:]):
        x,y=209,304-i;p['at']=[x,y];p['shape']=rect([x-.2,y-.2,x+.2,y+.2])
    return b


def settings(b):
    pre=preflight_policy(b);del pre['baseline_digest']
    return {'schema':'pcb-placement-refine/1','baseline_digest':digest(b),
            'placement':{'schema':'pcb-autoplace/1','anchors':['X0'],
                         'movable':{'X1':{'angles':[0,180]}},'grid_mm':.5,
                         'courtyard_gap_mm':.2,'outline_margin_mm':.2},
            'refine_refs':['X1'],'radius_mm':.5,'steps_mm':[.5,.25],
            'max_route_trials':5,'candidates_per_round':2,'preflight':pre}


def test_refine_actual_group_connectivity_and_cli(tmp_path):
    b=reversed_board();original=deepcopy(b);p=settings(b)
    out,report,trial=refine(b,p,load_kernel(prefer='python'))
    assert report['control_metrics']['joined_links']==0
    assert report['selected_metrics']['joined_links']==3,report
    assert report['status']=='improved'
    assert out['parts'][0]==b['parts'][0] and out['parts'][1]['angle']==180
    assert b==original and not out['tracks'] and not out['vias'] and not out['regions']
    assert audit(trial)['joined_links']==3 and not report['production_approved']
    assert report['route_trials']<=p['max_route_trials']
    assert refine(b,p,load_kernel(prefer='python'))[:2]==(out,report)
    files=[tmp_path/n for n in ['in.json','policy.json','out.json','report.json','review.svg','trial.svg']]
    files[0].write_text(json.dumps(b));files[1].write_text(json.dumps(p))
    assert main([str(files[0]),'--policy',str(files[1]),'--candidate',str(files[2]),'--report',str(files[3]),'--svg',str(files[4]),'--trial-svg',str(files[5])])==0
    assert json.loads(files[2].read_text())==out
    assert 'Private placement refinement trial' in files[5].read_text()


def test_refine_no_unauthorized_move_or_stale_policy():
    b=reversed_board();p=settings(b);p['refine_refs']=['X0']
    with pytest.raises(ValueError,match='refinement refs'):refine(b,p)
    p=settings(b);p['baseline_digest']='stale'
    with pytest.raises(ValueError,match='stale'):refine(b,p)
    p=settings(b);p['placement']['movable']['X1']['region_mm']=[205,301,208,305]
    with pytest.raises(ValueError,match='initial origin'):refine(b,p)
    p=settings(b);p['max_route_trials']=1
    out,report,trial=refine(b,p,load_kernel(prefer='python'))
    assert out==b and report['status']=='unchanged' and report['route_trials']==1


def test_refine_critical_limits_and_clearance():
    b=reversed_board();p=settings(b)
    p['placement']['critical_links']=[{'pads':['X0:0','X1:0'],'max_distance_mm':8.3}]
    p['placement']['placement_keepouts']=[{'shape':rect([207.5,300.5,208.5,305.5]),'sides':['F.Cu']}]
    out,r,t=refine(b,p,load_kernel(prefer='python'))
    assert not audit(out)['findings']
    assert r['route_trials']<=5
    assert out['parts'][0]==b['parts'][0]
    assert out['parts'][1]['origin'][0]>208.5


def test_board_route_explicit_nominals_and_no_implicit_dimensions():
    b=bundle_board();b['parts'][1]['fixed']=False;b['parts'][1]['angle']=0
    p=settings(b);del p['preflight'];p['max_route_trials']=1
    p['board_route']={'schema':'pcb-route-board/1','defaults':{'active_layers':['upper'],'grid_mm':.1,'max_length_mm':30,'max_vias':0,'max_cells':30000},'max_passes':1,'repair_budget':0}
    result,report,trial=refine(b,p,load_kernel(prefer='python'))
    assert result==b and report['selected_metrics']['joined_links']==3,report
    del b['constraints'];p['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='missing explicit or class nominal'):refine(b,p)


def test_explicit_branch_probe_reserves_copper_and_blocks_ordinary_overlap():
    b=bundle_board();b['parts'][1]['fixed']=False;b['parts'][1]['angle']=0
    p=settings(b);pre=p['preflight'];pre['ordinary_nets']=[];p['max_route_trials']=1
    pre['branch_trials']=[{'id':'critical','net':'P0','terminals':['X0:0','X1:0'],
                           'active_layers':['upper'],'grid_mm':.1,'margin_mm':1,
                           'max_length_mm':20,'max_vias':0,'max_cells':10000}]
    out,r,t=refine(b,p,load_kernel(prefer='python'))
    assert out==b and r['selected_metrics']['joined_links']==1
    assert r['selected_metrics']['accepted_route_units']==[['branch','critical']]
    assert audit(t)['joined_links']==1
    pre['ordinary_nets']=['P0']
    with pytest.raises(ValueError,match='ordinary or protected'):refine(b,p)
    pre['ordinary_nets']=[];pre['protected_nets']=['P0']
    with pytest.raises(ValueError,match='ordinary or protected'):refine(b,p)


def test_refine_total_pose_budget_preserves_control():
    b=reversed_board();p=settings(b);p['max_pose_evaluations']=1
    out,r,t=refine(b,p,load_kernel(prefer='python'))
    assert out==b and r['route_trials']==1
    assert r['rounds'][0]['pose_budget_exhausted']
    assert r['pose_evaluations_upper_bound']<=p['max_pose_evaluations']


def test_failed_branch_chord_prioritizes_movable_obstacle():
    b=bundle_board();b['parts'][1]['fixed']=True
    b['nets'].append('OBSTACLE')
    b['parts'].append({'id':'B1','origin':[205,303],'fixed':False,'layer':'F.Cu',
                       'angle':0,'envelope':rect([204.5,302.5,205.5,303.5])})
    b['pads'].append({'id':'B1:1','part':'B1','pin':'1','at':[205,303],
                      'net':'OBSTACLE','shape':rect([204.6,302.6,205.4,303.4]),
                      'drill_mm':0,'plated':False,'layers':['upper']})
    p=settings(b);p['placement']['anchors']=['X0','X1'];p['placement']['movable']={'B1':{'angles':[0]}}
    p['refine_refs']=['B1'];p['radius_mm']=1;p['steps_mm']=[1];p['max_route_trials']=2;p['candidates_per_round']=1
    p['preflight']['ordinary_nets']=[]
    p['preflight']['branch_trials']=[{'id':'short-corridor','net':'P1','terminals':['X0:1','X1:1'],
                                    'active_layers':['upper'],'grid_mm':.1,'margin_mm':1.5,
                                    'max_length_mm':8.1,'max_vias':0,'max_cells':10000}]
    out,r,trial=refine(b,p,load_kernel(prefer='python'))
    assert r['control_metrics']['joined_links']==0,r
    assert r['selected_metrics']['joined_links']==1,r
    assert r['rounds'][0]['failed_chord_candidates']=={'B1':1}
    assert out['parts'][2]['origin'][1]!=303
    assert out['parts'][:2]==b['parts'][:2] and not out['tracks']


def test_refine_does_not_trade_previously_connected_branch_for_another():
    b=bundle_board();b['parts'][1]['fixed']=True
    b['nets'].append('OBSTACLE')
    b['parts'].append({'id':'B1','origin':[205,303],'fixed':False,'layer':'F.Cu','angle':0,
                       'envelope':rect([204.5,302.5,205.5,303.5])})
    b['pads'].append({'id':'B1:1','part':'B1','pin':'1','at':[205,303],
                      'net':'OBSTACLE','shape':rect([204.6,302.6,205.4,303.4]),
                      'drill_mm':0,'plated':False,'layers':['upper']})
    p=settings(b);p['placement']['anchors']=['X0','X1']
    p['placement']['movable']={'B1':{'angles':[0],'region_mm':[204.9,302,205.1,303]}}
    p['refine_refs']=['B1'];p['radius_mm']=1;p['steps_mm']=[1];p['max_route_trials']=2;p['candidates_per_round']=1
    p['preflight']['ordinary_nets']=[]
    p['preflight']['branch_trials']=[{'id':f'branch-{i}','net':f'P{i}','terminals':[f'X0:{i}',f'X1:{i}'],
                                    'active_layers':['upper'],'grid_mm':.1,'margin_mm':1.5,
                                    'max_length_mm':8.1,'max_vias':0,'max_cells':10000} for i in (0,1)]
    out,r,trial=refine(b,p,load_kernel(prefer='python'))
    assert r['control_metrics']['accepted_route_units']==[['branch','branch-0']]
    assert r['trials'][1]['metrics']['accepted_route_units']==[['branch','branch-1']]
    assert not r['trials'][1]['preserves_control_connections']
    assert out==b and r['status']=='unchanged'
