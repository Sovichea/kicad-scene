"""Ratsnest lookahead must preserve real copper and hard route constraints."""
import copy

import pytest

from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.lookahead import remaining_vectors, options, route_with_lookahead
from kicad_scene.routing.transaction import run
from kicad_scene.routing.planner import route_board
from kicad_scene.routing.intent import normalize_board_intent


def fixture():
    b={'schema':'pcb-geometry/1','units':'mm',
       'outline':{'kind':'rect','bounds':[0,0,10,8]},'layers':['F.Cu','B.Cu'],
       'nets':['A','B','C'],'rules':{'clearance_mm':.15,'hole_clearance_mm':.25,
       'edge_clearance_mm':.2,'net_clearance_mm':{},'strict_pad_checks':True},
       'keepouts':[],'parts':[],'pads':[],'tracks':[],'vias':[],'regions':[]}
    for net,pts in {'A':[(.6,4),(9.4,4)],'B':[(3,.6),(3,7.4)],'C':[(7,.6),(7,7.4)]}.items():
        for j,(x,y) in enumerate(pts):
            ref=f'{net}{j}'; env={'kind':'rect','bounds':[x-.3,y-.3,x+.3,y+.3]}
            b['parts'].append({'id':ref,'origin':[x,y],'fixed':True,'envelope':env})
            b['pads'].append({'id':ref+':1','part':ref,'pin':'1','at':[x,y],'net':net,
                            'shape':env,'drill_mm':0,'plated':False,'layers':['F.Cu']})
    defaults={'active_layers':['F.Cu','B.Cu'],'width_mm':.2,'grid_mm':.1,
              'max_length_mm':80,'via_diameter_mm':.6,'via_drill_mm':.3,
              'max_vias':4,'max_cells':500000,'margins_mm':[30],
              'costs':{'layer_weights':[1,1],'via':28,'secondary_via_extra':12,
                       'bend':5,'extra_turn':3}}
    return b,defaults


def test_current_branch_reserves_future_feasibility_without_committing_witnesses():
    board,defaults=fixture()
    baseline=copy.deepcopy(board)
    def settings(n):
        return defaults if n=='A' else {**defaults,'active_layers':['F.Cu'],'max_vias':0,
                                        'costs':{**defaults['costs'],'layer_weights':[1]}}
    i={**defaults,'schema':'pcb-route-branch/1','baseline_digest':digest(board),
       'net':'A','terminals':['A0:1','A1:1'],'region_mm':[0,0,10,8],
       'protected_nets':[],'protected_layers':[]}
    cand,r=route_with_lookahead(board,i,load_kernel(),settings,(),options({'margin_mm':30}))
    assert board==baseline
    assert r['lookahead']['selected']=='future-first-witness'
    assert r['lookahead']['branch_calls']<=8
    assert {x['net'] for x in cand['tracks']+cand['vias']}=={'A'}
    assert len(cand['vias'])==2
    assert {v['net'] for v in remaining_vectors(cand)}=={'B','C'}
    assert not audit(cand)['findings']
    for n in ('B','C'):
        j={**i,**settings(n),'net':n,'terminals':[n+'0:1',n+'1:1'],
           'baseline_digest':digest(cand)}
        cand,report=run(cand,j,load_kernel())
        assert report['status']=='accepted'
    assert audit(cand)['joined_links']==audit(cand)['required_links']==3


def test_board_intent_opt_in():
    board,defaults=fixture()
    raw={'schema':'pcb-route-board/1','defaults':defaults,'priority':['A','B','C'],
         'max_passes':1,'repair_budget':0,'nets':{
             n:{'active_layers':['F.Cu'],'max_vias':0} for n in ('B','C')}}
    base=normalize_board_intent(board,raw,{}, {})
    old,old_report=route_board(board,base,load_kernel())
    new,new_report=route_board(board,normalize_board_intent(board,
        {**raw,'lookahead':{'margin_mm':30}}, {}, {}),load_kernel())
    assert audit(old)['joined_links']==1
    assert audit(new)['joined_links']==3
    assert new_report['status']=='accepted'
    assert any(x.get('lookahead',{}).get('selected')=='future-first-witness'
               for x in new_report['attempts'])


@pytest.mark.parametrize('value',[False,{'max_neighbors':0},{'max_neighbors':5},{'margin_mm':0},{'unexpected':1}])
def test_reject_bad_lookahead_policy(value):
    with pytest.raises(ValueError):
        options(value)

def test_checkpoint_and_lookahead_share_audited_ratsnest():
    from kicad_scene.routing.checkpoint import checkpoint_state

    board, defaults = fixture()
    state = audit(board)
    raw = remaining_vectors(board, state=state)
    review = checkpoint_state(board, board)["ratsnest"]
    assert review == [
        {**v, "length_mm": round(v["length_mm"], 6),
         "endpoint_layers": [["F.Cu"], ["F.Cu"]],
         "sheet_instances": [None, None]}
        for v in raw
    ]
    assert remaining_vectors(board, {"B"}, state=state) == [
        v for v in raw if v["net"] != "B"
    ]
    intent = {**defaults, "schema": "pcb-route-branch/1",
              "baseline_digest": digest(board), "net": "A",
              "terminals": ["A0:1", "A1:1"], "region_mm": [0, 0, 10, 8],
              "protected_nets": [], "protected_layers": []}
    candidate, report = run(board, intent, load_kernel())
    assert report["status"] == "accepted"
    assert {v["net"] for v in remaining_vectors(candidate)} == {"B", "C"}
    assert {v["net"] for v in checkpoint_state(board, candidate)["ratsnest"]} == {"B", "C"}
