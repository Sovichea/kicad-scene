"""Routing-aware placement and coupled trunk search acceptance."""
import pytest
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.placement import moved_board, optimize_placement, local_branch
from kicad_scene.routing.group_search import search_group
from kicad_scene.routing.group import audit_group
from kicad_scene.routing.kernel import load_kernel
from test_routing_groups import fixture, rect


def branch(net='P',width=.15):
    return {'net':net,'terminals':[net+'0:pad',net+'1:pad'],'active_layers':['F.Cu'],
            'width_mm':width,'grid_mm':.1,'max_length_mm':60,'via_diameter_mm':.45,
            'via_drill_mm':.2,'max_vias':0,'max_cells':40000,'protected_layers':[],
            'protected_nets':[],'margin_mm':3,
            'costs':{'layer_weights':[1],'via':30,'secondary_via_extra':12,'bend':5,'extra_turn':3}}


def test_placement_routing_control_and_grid_winner():
    board,_=fixture();board['parts'][1]['fixed']=False
    board['keepouts']=[{'id':'wall','layers':['F.Cu'],'shape':rect([9,0,11,12])}]
    intent={'schema':'pcb-placement-route/1','baseline_digest':digest(board),'movable':['P1'],
            'branches':[branch()],'max_trials':5,
            'search':[{'ref':'P1','region_mm':[6.8,4.6,7.2,4.9],'step_mm':.2,
                       'angles':[0],'max_options':4,'focus_nets':['P']}]}
    candidate,report=optimize_placement(board,intent,load_kernel(prefer='python'))
    assert report['status']=='accepted',report
    assert report['winner'].startswith('grid:P1:')
    assert report['trials'][0]['gained_target_links']==0
    assert audit(candidate)['nets']['P']['components']==1
    assert audit(candidate)['findings']==[]
    assert digest(board)==intent['baseline_digest']


def test_placement_preserves_existing_connections_and_fixed_parts():
    board,_=fixture();board['parts'][1]['fixed']=False
    board['tracks']=[{'id':'original','net':'P','layer':'F.Cu','a':[2,4.75],'b':[18,4.75],'width_mm':.15}]
    intent={'schema':'pcb-placement-route/1','baseline_digest':digest(board),'movable':['P1'],
            'branches':[branch('N')],'max_trials':2,
            'trials':[{'id':'bad','poses':{'P1':{'origin':[18,8]}}}]}
    candidate,report=optimize_placement(board,intent,load_kernel(prefer='python'))
    assert report['trials'][1]['reason']=='placement clearance or existing connectivity'
    assert candidate['tracks'][0]==board['tracks'][0]
    with pytest.raises(ValueError,match='fixed or unauthorized'):
        moved_board(board,{'P0':{'origin':[3,4.75]}},{'P0'})
    with pytest.raises(ValueError,match='protected net'):
        moved_board(board,{'P1':{'origin':[17,4.75]}},{'P1'},{'P'})


def test_trunk_search_resolves_intent_and_rejects_wall():
    board,spec=fixture();del spec['sections']
    spec['trunk_search']={'region_mm':[0,0,20,12],'grid_mm':.1,
                          'trunks':[[[4,5],[16,5]]],'max_trials':4}
    candidate,report=search_group(board,spec,load_kernel(prefer='python'))
    assert report['status']=='accepted',report
    assert audit_group(candidate,report['resolved_intent'],report)['status']=='accepted'
    assert audit(candidate)['joined_links']==2
    board['keepouts']=[{'id':'wall','layers':['F.Cu'],'shape':rect([9,0,11,12])}]
    result,report=search_group(board,spec,load_kernel(prefer='python'))
    assert report['status']=='blocked' and result==board


def test_connected_copper_access_does_not_need_pad_center():
    board,_=fixture();board['tracks']=[{'id':'launch','net':'P','layer':'F.Cu','a':[2,4.75],'b':[5,4.75],'width_mm':.15}]
    board['pads'].append({'id':'nearby','part':'P0','pin':'2','net':'GND','at':[1.875,4.385],
                          'shape':rect([1.7,4.3,2.05,4.47]),'layers':['F.Cu'],'drill_mm':0,'plated':False})
    a=audit(board);assert not a['findings'] and not a['baseline_pad_findings'],a
    request=branch(width=.3)
    blocked,control=local_branch(board,request,load_kernel(prefer='python'))
    assert control['status']=='blocked' and blocked==board
    request['connected_access']=True
    candidate,report=local_branch(board,request,load_kernel(prefer='python'))
    assert report['status']=='accepted',report
    assert audit(candidate)['nets']['P']['components']==1
    assert candidate['tracks'][0]==board['tracks'][0]
