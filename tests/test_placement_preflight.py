from copy import deepcopy
import json
import xml.etree.ElementTree as ET

import pytest

from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.planning import main
from kicad_scene.routing.preflight import evaluate, outline_options, compare_outlines
from test_routing_transaction import fixture, rect


def bundle_board():
    board=fixture()
    board['nets']=['P0','P1','P2']
    board['pads']=[]
    board['keepouts']=[]
    for part,x in zip(board['parts'], (201,209)):
        part.update(layer='F.Cu', envelope=rect([x-.3,301.8,x+.3,304.2]))
        for i in range(3):
            y=302+i
            board['pads'].append({'id':f"{part['id']}:{i}",'part':part['id'],'pin':str(i+1),
                'at':[x,y],'net':f'P{i}','shape':rect([x-.2,y-.2,x+.2,y+.2]),
                'drill_mm':0,'plated':False,'layers':['upper']})
    board['constraints']={'net_nominal':{n:{'track_width':.25,'via_diameter':.6,'via_drill':.3} for n in board['nets']}}
    return board


def policy(board):
    return {'schema':'pcb-placement-preflight/1','baseline_digest':digest(board),
            'allowed_layers':['upper','lower'],'protected_nets':[], 'protected_layers':[],
            'ordinary_nets':list(board['nets']),'max_trials':8,'max_group_length_mm':30,
            'minimum_group_gap_mm':.15,'outline':{'mode':'fixed','margin_mm':.5,'growth_mm':2}}


def test_trial_group_intent_and_no_mutation(tmp_path):
    board=bundle_board(); before=deepcopy(board); p=policy(board)
    candidate, report=evaluate(board,p,load_kernel(prefer='python'))
    assert report['status']=='candidate_connected', report
    assert report['groups'][0]['status']=='candidate'
    assert report['draft_group_intents'][0]['baseline_digest']==digest(board)
    assert len(report['draft_group_intents'][0]['group']['members'])==3
    assert report['joined_links_trial']==3
    assert audit(candidate)['findings']==[] and board==before
    assert not report['production_approved']
    source=tmp_path/'placed.json'; source.write_text(json.dumps(board))
    rules=tmp_path/'policy.json'; rules.write_text(json.dumps(p))
    output=tmp_path/'report.json'; svg=tmp_path/'placement.svg'; trial=tmp_path/'trial.svg'
    assert main([str(source),'--policy',str(rules),'--output',str(output),'--svg',str(svg),'--trial-svg',str(trial)])==0
    assert json.loads(output.read_text())['preflight']['status']=='candidate_connected'
    assert 'Private placement trial' in trial.read_text()
    ET.parse(trial)
    assert json.loads(source.read_text())==before


def test_obstacle_and_missing_nominal_fail_closed():
    board=bundle_board();board['keepouts']=[{'id':'wall','layers':['upper'], 'shape':rect([204.8,300,205.2,306])}]
    candidate, report=evaluate(board,policy(board))
    assert report['status']=='marginal_or_untested'
    assert report['groups'][0]['status']=='blocked' and candidate==board
    del board['constraints']['net_nominal']['P1']['track_width']
    _, report=evaluate(board,policy(board))
    assert 'missing approved track_width' in report['groups'][0]['attempts'][0]['reason']
    p=policy(board);p['protected_layers']=['upper']
    with pytest.raises(ValueError,match='protected'):
        evaluate(board,p)


def test_order_conflict_not_silently_remapped():
    board=bundle_board();board['pads'][-1]['net'],board['pads'][-2]['net']=board['pads'][-2]['net'],board['pads'][-1]['net']
    candidate,report=evaluate(board,policy(board))
    assert candidate==board and report['groups'][0]['reason']=='resolve pad order before routing'


def test_fanout_allocates_real_vias_from_nominals():
    board=bundle_board()
    p=policy(board);p['fanout']=[{'pads':['X0:0','X0:1','X0:2'],'layer':'upper','target_layer':'lower',
                                'directions':{f'X0:{i}':'right' for i in range(3)},'start_mm':.6}]
    candidate,report=evaluate(board,p)
    assert report['fanout'][0]['status']=='accepted', report
    assert len(candidate['vias'])==3 and all(v['diameter_mm']==.6 for v in candidate['vias'])
    assert not audit(candidate)['findings']
    assert board['vias']==[]


def test_outline_policy_preserves_fixed_geometry():
    board=bundle_board();p=policy(board)
    assert len(outline_options(board,p['outline'])['options'])==1
    p['outline']['mode']='unconstrained'
    options=outline_options(board,p['outline'])['options']
    assert all(o['dimensions_mm'][0]>=10 and o['dimensions_mm'][1]>=6 for o in options)
    assert all(o['requires_outline_approval'] for o in options[1:])
    _, report=compare_outlines(board,p)
    assert report['outline']['best_tested_option']=='existing'
    p['baseline_digest']='wrong'
    with pytest.raises(ValueError,match='stale'):
        evaluate(board,p)
