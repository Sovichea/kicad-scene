from copy import deepcopy
import math

import pytest

from kicad_scene.routing.autoplace import place
from kicad_scene.routing.cluster_moves import group_candidates
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.loop_geometry import annotate_loops, loop_metrics, loops_preserved
from kicad_scene.routing.refine import refine
from test_autoplace import unplaced, placement_policy
from test_placement_preflight import bundle_board
from test_placement_refine import settings
from test_routing_transaction import rect


def blocked_pair():
    board = bundle_board()
    for i, y in enumerate((302, 303)):
        ref = f'B{i}'
        board['nets'].append(ref)
        board['parts'].append({'id':ref,'origin':[205,y],'fixed':False,'layer':'F.Cu',
                               'angle':0,'envelope':rect([204.6,y-.4,205.4,y+.4])})
        board['pads'].append({'id':ref+':1','part':ref,'pin':'1','at':[205,y],
                              'net':ref,'shape':rect([204.65,y-.35,205.35,y+.35]),
                              'drill_mm':0,'plated':False,'layers':['upper']})
    p = settings(board)
    p['placement']['anchors'] = ['X0','X1']
    p['placement']['movable'] = {r:{'angles':[0],'region_mm':[204.9,301.9,205.1,305.1]} for r in ('B0','B1')}
    p['placement']['critical_links'] = [{'pads':['B0:1','B1:1'],'max_distance_mm':1.01}]
    p['refine_refs'] = ['B0','B1']
    p['radius_mm'] = 1.75
    p['steps_mm'] = [1.75]
    p['max_route_trials'] = 3
    p['candidates_per_round'] = 2
    p['preflight']['ordinary_nets'] = []
    p['preflight']['branch_trials'] = [{'id':f'branch-{i}','net':f'P{i}',
        'terminals':[f'X0:{i}',f'X1:{i}'],'active_layers':['upper'],'grid_mm':.1,
        'margin_mm':1.5,'max_length_mm':8.1,'max_vias':0,'max_cells':10000} for i in (0,1)]
    return board,p


def test_joint_move_unlocks_two_routes_without_illegal_intermediate():
    board,p = blocked_pair()
    original = deepcopy(board)
    kernel = load_kernel(prefer='python')
    control, before, _ = refine(board,p,kernel)
    assert control == board and before['selected_metrics']['joined_links'] == 0
    p['move_groups'] = [{'id':'pair','root':'B0','members':['B0','B1'],'rotations_deg':[0]}]
    out,report,copper = refine(board,p,kernel)
    assert report['status']=='improved', report
    assert report['selected_metrics']['joined_links']==2, report
    assert report['trials'][1]['move_group']=='pair'
    assert math.dist(out['parts'][2]['origin'],out['parts'][3]['origin']) == 1
    assert out['parts'][:2]==board['parts'][:2] and board==original
    assert not out['tracks'] and not out['vias'] and audit(copper)['findings']==[]
    assert report['route_trials']<=p['max_route_trials']
    assert refine(board,p,kernel)[:2]==(out,report)


def test_group_respects_permissions_budget_and_rotates_about_root():
    b,p=blocked_pair()
    group={'id':'pair','root':'B0','members':['B0','B1'],'rotations_deg':[90]}
    p['move_groups']=[group]
    # Members cannot be rotated if either one's authorized angles forbid it.
    assert not list(group_candidates(b,p['placement'],group,.5,.5,9))
    for v in p['placement']['movable'].values():
        v['angles']=[0,90];del v['region_mm']
    candidates=list(group_candidates(b,p['placement'],group,.5,.5,9))
    assert candidates
    _,poses=next((c,poses) for c,poses in candidates if poses['B0']['origin']==[205,302])
    assert poses['B1']=={'origin':[204,302],'angle':90}
    assert not list(group_candidates(b,p['placement'],group,.5,.5,8))
    group['members']=['B0','X0']
    with pytest.raises(ValueError,match='coordinated move members'):refine(b,p)
    group['members']=['B0','B1'];p['max_pose_evaluations']=1
    out,r,_=refine(b,p,load_kernel(prefer='python'))
    assert out==b and r['route_trials']==1


def test_critical_loop_limits_and_nonregression():
    b=unplaced();p=placement_policy(b);del p['preflight']
    # Closed center path uses real terminal IDs; no return current is inferred.
    loop={'id':'return-proxy','pads':['X0:0','X1:0','X1:1','X0:1'],
          'max_perimeter_mm':15,'max_area_mm2':7}
    p['critical_loops']=[loop]
    out,r=place(b,p)
    assert out is not None, r
    measured=loop_metrics(out['pads'],[loop])
    assert measured[0]['within_limits']
    assert r['candidate_trials'][0]['critical_loops']
    svg=annotate_loops('<svg xmlns="http://www.w3.org/2000/svg"></svg>',out['pads'],[loop])
    assert 'not actual copper or return paths' in svg and 'return-proxy' in svg
    import xml.etree.ElementTree as ET
    ET.fromstring(svg)
    p['critical_loops'][0]['max_area_mm2']=1
    assert place(b,p)[0] is None
    p['critical_loops'][0]['pads']=['X0:0','X1:0','bad']
    with pytest.raises(ValueError,match='critical loop'):place(b,p)
    a={'id':'loop','perimeter_mm':10,'hull_area_mm2':2,'within_limits':True}
    assert not loops_preserved([a],[{**a,'perimeter_mm':9,'hull_area_mm2':2.1}])
    assert loops_preserved([a],[{**a,'perimeter_mm':9,'hull_area_mm2':1.9}])


def test_refinement_reports_loop_metrics_and_keeps_hard_budget():
    b,p=blocked_pair()
    p['placement']['critical_loops']=[{'id':'geometry','pads':['X0:0','B0:1','B1:1','X0:1'],
                                       'max_perimeter_mm':10,'max_area_mm2':5}]
    p['move_groups']=[{'id':'pair','root':'B0','members':['B0','B1'],'rotations_deg':[0]}]
    out,r,_=refine(b,p,load_kernel(prefer='python'))
    assert r['control_metrics']['critical_loops'][0]['within_limits']
    assert loops_preserved(r['control_metrics']['critical_loops'],r['selected_metrics']['critical_loops'])
    p['placement']['critical_loops'][0]['max_area_mm2']=.1
    with pytest.raises(ValueError,match='loop limits'):refine(b,p)
