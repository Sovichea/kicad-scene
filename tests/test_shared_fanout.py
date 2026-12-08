from copy import deepcopy

import pytest

from kicad_scene.routing.fanout import plan_fanout
from kicad_scene.routing.geometry import audit
from kicad_scene.routing.preflight import evaluate
from test_placement_preflight import policy as preflight_policy
from test_routing_transaction import fixture, rect


def congested_fanout():
    board=fixture()
    board['nets']=['A','B']
    board['parts']=[{'id':'U1','origin':[200.8,302.3],'fixed':True,'layer':'F.Cu',
                     'envelope':rect([200.5,301.7,201.3,302.9])}]
    board['pads']=[]
    for i,(net,y) in enumerate((('A',302),('B',302.6))):
        board['pads'].append({'id':f'U1:{i+1}','part':'U1','pin':str(i+1),'at':[201,y],
                              'net':net,'shape':rect([200.85,y-.15,201.15,y+.15]),
                              'drill_mm':0,'plated':False,'layers':['upper']})
    board['keepouts']=[{'id':'lower-keepout','layers':['lower'],'shape':rect([201.2,303.02,203,306])}]
    board['constraints']={'track_width_mm':.15,'via_diameter_mm':.6,'via_drill_mm':.3,
                          'net_nominal':{'A':{'track_width':.15,'via_diameter':.6,'via_drill':.3},
                                         'B':{'track_width':.2,'via_diameter':.8,'via_drill':.3}}}
    req={'id':'shared','pads':['U1:1','U1:2'],'layer':'upper','target_layer':'lower',
         'directions':{'U1:1':'right','U1:2':'right'},'start_mm':.65,'stagger_mm':0,
         'step_mm':.3,'max_candidates':3,'max_search_states':20,
         'pad_dimensions':{'U1:1':{'width_mm':.15,'diameter_mm':.6,'drill_mm':.3},
                           'U1:2':{'width_mm':.2,'diameter_mm':.8,'drill_mm':.3}}}
    return board,req


def test_joint_mixed_dimensions_backtrack_and_preserve_exact_copper():
    board,request=congested_fanout(); original=deepcopy(board)
    # Greedy, independent dimension buckets cannot recover the first launch.
    legacy={k:v for k,v in request.items() if k not in ('pad_dimensions','max_search_states')}
    first,r=plan_fanout(board,{**legacy,'pads':['U1:1'],**request['pad_dimensions']['U1:1']})
    assert r['status']=='accepted'
    second,r=plan_fanout(first,{**legacy,'pads':['U1:2'],**request['pad_dimensions']['U1:2']})
    assert r['status']=='blocked' and second==first
    candidate,r=plan_fanout(board,request)
    assert r['status']=='accepted',r
    assert r['backtracks']>0 and r['candidate_evaluations']<=request['max_search_states']
    assert len(candidate['vias'])==2 and len(candidate['tracks'])==2
    assert [v['diameter_mm'] for v in candidate['vias']]==[.6,.8]
    assert [t['width_mm'] for t in candidate['tracks']]==[.15,.2]
    assert all(v['drill_mm']==.3 for v in candidate['vias'])
    assert not audit(candidate)['findings'] and board==original
    assert plan_fanout(board,request)==(candidate,r)


def test_joint_search_is_atomic_and_fail_closed():
    board,request=congested_fanout()
    request['max_search_states']=1;request['required']=False
    candidate,r=plan_fanout(board,request)
    assert candidate==board and r['rolled_back'] and r['status']=='blocked'
    assert r['candidate_evaluations']==1 and r['maximum_allocated_pads']==1
    assert all(p['status']=='blocked' for p in r['pads'])
    request['max_search_states']=20
    with pytest.raises(ValueError,match='protected fanout'):plan_fanout(board,request,['A'])
    with pytest.raises(ValueError,match='layer selection'):plan_fanout(board,request,[],['lower'])
    request['pad_dimensions']['U1:2']['diameter_mm']=.5
    with pytest.raises(ValueError,match='manufacturing minimum'):plan_fanout(board,request)
    del request['pad_dimensions']['U1:2']
    with pytest.raises(ValueError,match='one dimension record per pad'):plan_fanout(board,request)


def test_preflight_uses_one_atomic_request_for_all_class_dimensions():
    board,request=congested_fanout()
    p=preflight_policy(board)
    p['fanout']=[{k:v for k,v in request.items() if k not in ('id','pad_dimensions')}]
    candidate,report=evaluate(board,p)
    assert len(report['fanout'])==1 and report['fanout'][0]['status']=='accepted',report
    assert report['fanout'][0]['request']['pad_dimensions']==request['pad_dimensions']
    assert report['trials']==1 and len(candidate['vias'])==2
    del board['constraints']['net_nominal']['B']['via_drill']
    p=preflight_policy(board);p['fanout']=[{k:v for k,v in request.items() if k not in ('id','pad_dimensions')}]
    candidate,report=evaluate(board,p)
    assert candidate==board and report['fanout'][0]['status']=='not_tested'
    assert report['fanout'][0]['reason']=='incomplete nominal geometry'
    assert report['trials']==0
