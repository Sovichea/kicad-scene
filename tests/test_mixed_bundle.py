from copy import deepcopy

import pytest

from kicad_scene.routing.bundle import route_bundle
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.milestones import routing_guard
from test_milestones import ledger
from test_placement_preflight import bundle_board
from test_routing_transaction import rect


def request(board):
    return {'schema':'pcb-route-bundle/1','baseline_digest':digest(board),
            'bundle':{'id':'mixed','allowed_layers':['upper','lower'],
                      'region_mm':[200,300,210,306],'max_search_states':12,
                      'max_added_vias':6,'grid_mm':.1,'max_cells':10000,
                      'members':[{'net':n,'terminals':[f'X0:{i}',f'X1:{i}'],
                                  'layer_options':[['upper'],['upper','lower']],
                                  'max_vias':2,'max_length_mm':20} for i,n in enumerate(board['nets'])]}}


def test_atomic_multilayer_mixed_bundle():
    board=bundle_board();original=deepcopy(board)
    board['constraints']['net_nominal']['P1'].update(track_width=.2,via_diameter=.5,via_drill=.25)
    board['keepouts']=[{'id':'wall','layers':['upper'],'shape':rect([204.8,300,205.2,306])}]
    original=deepcopy(board);spec=request(board);kernel=load_kernel(prefer='python')
    candidate,report=route_bundle(board,spec,kernel)
    assert report['status']=='accepted',report
    assert report['joined_links_after']==3 and report['added_vias']==6
    assert report['search_states']<=12 and not report['rolled_back']
    assert any(a['status']=='blocked' for a in report['attempts'])
    assert audit(candidate)['findings']==[] and board==original
    for t in candidate['tracks']:
        assert t['width_mm']==board['constraints']['net_nominal'][t['net']]['track_width']
    for v in candidate['vias']:
        nominal=board['constraints']['net_nominal'][v['net']]
        assert (v['diameter_mm'],v['drill_mm'])==(nominal['via_diameter'],nominal['via_drill'])
    assert route_bundle(board,spec,kernel)==(candidate,report)


def test_bundle_rolls_back_and_validates_every_member():
    b=bundle_board();s=request(b);s['bundle']['max_search_states']=1
    out,r=route_bundle(b,s,load_kernel(prefer='python'))
    assert out==b and r['status']=='blocked' and r['rolled_back']
    assert r['maximum_completed_members']==1 and r['search_states']==1
    s=request(b);s['protected_nets']=['P2']
    with pytest.raises(ValueError,match='protected bundle net'):route_bundle(b,s)
    s=request(b);s['protected_layers']=['lower']
    with pytest.raises(ValueError,match='protected layers'):route_bundle(b,s)
    s=request(b);del b['constraints']['net_nominal']['P2']['track_width'];s['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='missing approved track_width'):route_bundle(b,s)
    s['baseline_digest']='stale'
    with pytest.raises(ValueError,match='stale'):route_bundle(b,s)


def test_bundle_backtracks_when_shared_via_budget_is_insufficient():
    # Both nets need a crossing, but the shared budget is insufficient.
    b=bundle_board();b['nets']=['P0','P1'];b['pads']=[p for p in b['pads'] if p['net'] in b['nets']]
    # No single-layer path is available: backtrack without publishing copper.
    b['keepouts']=[{'id':'wall','layers':['upper'],'shape':rect([204.8,300,205.2,306])}]
    s=request(b);s['bundle']['max_added_vias']=2
    out,r=route_bundle(b,s,load_kernel(prefer='python'))
    assert out==b and r['rolled_back'] and r['maximum_completed_members']==1
    assert any(a.get('backtracked') for a in r['attempts'])
    assert any('aggregate via budget' in (a.get('reason') or '') for a in r['attempts'])


def test_bundle_guard_rejects_general_before_m4(tmp_path):
    path,board,critical=ledger(tmp_path)
    s=request(board);s['bundle']['members']=s['bundle']['members'][1:]
    s['protected_nets']=['P0'];s['baseline_digest']=digest(critical)
    with pytest.raises(ValueError,match='ordinary routing'):routing_guard(path,'critical',board,s)
    guard=routing_guard(path,'general',critical,s)
    out,r=route_bundle(critical,s,load_kernel(prefer='python'))
    assert r['status']=='accepted';guard(out)
    assert out['tracks'][0]==critical['tracks'][0]


def test_explicit_preflight_bundle_reserves_complete_route():
    from kicad_scene.routing.preflight import evaluate
    from test_placement_preflight import policy
    b=bundle_board();b['constraints']['net_nominal']['P1']['track_width']=.2
    b['keepouts']=[{'id':'wall','layers':['upper'],'shape':rect([204.8,300,205.2,306])}]
    p=policy(b);p['explicit_bundles']=[request(b)['bundle']]
    out,r=evaluate(b,p,load_kernel(prefer='python'))
    assert r['status']=='candidate_connected',r
    assert len(r['groups'])==1 and r['groups'][0]['strategy']=='explicit-coordinated-bundle'
    assert r['draft_group_intents'][0]['schema']=='pcb-route-bundle/1'
    assert audit(out)['joined_links']==3
    p['explicit_bundles'][0]['reference']={'net':'P0'}
    with pytest.raises(ValueError,match='unsupported bundle constraint'):evaluate(b,p)


def test_backtracking_reallocates_first_member_to_another_layer():
    from test_routing_transaction import fixture
    b=fixture();b['keepouts']=[];b['nets']=['P0','P1'];b['parts']=[];b['pads']=[]
    for ref,net,xy,plated in [('A','P0',[205,301],True),('B','P0',[205,305],True),
                              ('C','P1',[201,303],False),('D','P1',[209,303],False)]:
        x,y=xy
        b['parts'].append({'id':ref,'origin':xy,'fixed':True,'envelope':rect([x-.3,y-.3,x+.3,y+.3])})
        b['pads'].append({'id':ref+':1','part':ref,'pin':'1','at':xy,'net':net,
                          'shape':rect([x-.3,y-.3,x+.3,y+.3]),'drill_mm':.2 if plated else 0,
                          'plated':plated,'layers':['upper','lower'] if plated else ['upper']})
    b['constraints']={'net_nominal':{n:{'track_width':.2,'via_diameter':.6,'via_drill':.3} for n in b['nets']}}
    s=request(b);s['bundle']['members']=[{'net':'P0','terminals':['A:1','B:1'],'layer_options':[['upper'],['lower']],
                                           'max_vias':0,'max_length_mm':4.1},
                                          {'net':'P1','terminals':['C:1','D:1'],'layer_options':[['upper']],
                                           'max_vias':0,'max_length_mm':8.1}]
    out,r=route_bundle(b,s,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    assert r['attempts'][0]['backtracked']
    assert {t['layer'] for t in out['tracks'] if t['net']=='P0'}=={'lower'}
    assert {t['layer'] for t in out['tracks'] if t['net']=='P1'}=={'upper'}
    assert audit(out)['joined_links']==2


def test_multi_terminal_bundle_routes_auxiliary_and_respects_net_budget():
    board=bundle_board()
    board['parts'].append({'id':'R','origin':[205,301],'fixed':True,'envelope':rect([204.7,300.7,205.3,301.3])})
    board['pads'].append({'id':'R:1','part':'R','pin':'1','at':[205,301],'net':'P0',
                         'shape':rect([204.8,300.8,205.2,301.2]),'drill_mm':0,'plated':False,'layers':['upper']})
    s=request(board); s['bundle']['members'][0]['auxiliary']=[['X0:0','R:1']]
    k=load_kernel(prefer='python')
    out,r=route_bundle(board,s,k)
    assert r['status']=='accepted',r
    assert audit(out)['nets']['P0']['components']==1
    assert audit(out)['joined_links']==4 and len(r['members'])==4
    assert r['maximum_completed_members']==3 and r['maximum_completed_branches']==4
    s['bundle']['members'][0]['max_length_mm']=8
    out,r=route_bundle(board,s,k)
    assert out==board and r['rolled_back']
    assert any(a.get('reason')=='aggregate member length or via budget' for a in r['attempts'])
    s['bundle']['members'][0]['auxiliary']=[['X0:0','X1:0']]
    with pytest.raises(ValueError,match='duplicate bundle terminal pair'):route_bundle(board,s,k)
