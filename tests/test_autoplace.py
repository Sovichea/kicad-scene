from copy import deepcopy
import json
import math

import pytest

from kicad_scene.routing.autoplace import main, place
from kicad_scene.routing.geometry import audit, digest, shape
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.planning import analyze
from test_placement_preflight import bundle_board, policy as routing_policy
from test_routing_transaction import rect


def unplaced():
    board=bundle_board()
    # Unplaced header template overlaps the first component and has reversed
    # pad order. The engine must not treat its placeholder pose as an anchor.
    first,second=board['parts'];second['fixed']=False
    second['origin']=first['origin'][:]
    second['envelope']=deepcopy(first['envelope'])
    second['angle']=0
    for i,p in enumerate(board['pads'][3:]):
        x,y=201,304-i
        p['at']=[x,y];p['shape']=rect([x-.2,y-.2,x+.2,y+.2])
    return board


def placement_policy(board):
    pre=routing_policy(board);del pre['baseline_digest']
    return {'schema':'pcb-autoplace/1','baseline_digest':digest(board),
            'anchors':['X0'],'movable':{'X1':{'angles':[0,180],'region_mm':[207,303,209,303.5]}},
            'cluster_nets':list(board['nets']),'grid_mm':.5,'courtyard_gap_mm':.5,
            'outline_margin_mm':.3,'beam_width':4,'routing_candidates':2,'preflight':pre}


def test_unplaced_bundle_rotation_and_routing_feedback(tmp_path):
    b=unplaced(); before=deepcopy(b); p=placement_policy(b)
    result,report=place(b,p,load_kernel(prefer='python'))
    assert result is not None,report
    assert result['parts'][0]==before['parts'][0]
    assert result['parts'][1]['angle']==180
    assert analyze(result)['groups'][0]['order_inversions']==0
    assert report['cluster_candidates']==[['X0','X1']]
    assert report['candidate_trials'][0]['preflight']['joined_links_trial']==3
    assert report['candidate_digest']==digest(result)
    assert b==before and not result['tracks'] and not result['vias']
    assert not audit(result)['baseline_pad_findings'] and not report['production_approved']
    assert place(b,p,load_kernel(prefer='python'))[0]==result
    source=tmp_path/'inventory.json';source.write_text(json.dumps(b))
    rules=tmp_path/'policy.json';rules.write_text(json.dumps(p))
    output=tmp_path/'candidate.json';reportfile=tmp_path/'report.json';svg=tmp_path/'candidate.svg';trial=tmp_path/'trial.svg'
    assert main([str(source),'--policy',str(rules),'--candidate',str(output),'--report',str(reportfile),'--svg',str(svg),'--trial-svg',str(trial)])==0
    assert json.loads(output.read_text())==result
    assert '<svg' in svg.read_text()
    assert 'Private automatic placement trial' in trial.read_text()


def test_hard_mechanical_and_critical_limits():
    b=unplaced();p=placement_policy(b);del p['preflight']
    p['placement_keepouts']=[{'sides':['F.Cu'],'shape':rect([206.5,301,209.5,305])}]
    result,report=place(b,p)
    assert result is None and report['status']=='blocked'
    p['placement_keepouts']=[]
    p['critical_links']=[{'pads':['X0:0','X1:0'],'max_distance_mm':6.1,'weight':2}]
    result,report=place(b,p)
    assert result is not None
    a,q=result['pads'][0],result['pads'][3]
    assert math.dist(a['at'],q['at'])<=6.1
    p['critical_links'][0]['max_distance_mm']=1
    assert place(b,p)[0] is None
    p['baseline_digest']='stale'
    with pytest.raises(ValueError,match='stale'):
        place(b,p)


def test_multi_component_inventory_no_placeholder_obstacles():
    b=unplaced()
    for i in range(2,5):
        row=deepcopy(b['parts'][1]);row['id']=f'X{i}';b['parts'].append(row)
        pad=deepcopy(b['pads'][3]);pad.update(id=f'X{i}:0',part=f'X{i}',net=f'N{i}')
        b['pads'].append(pad);b['nets'].append(f'N{i}')
    b['outline']=rect([200,300,216,310]);p=placement_policy(b);del p['preflight']
    for i in range(2,5):
        p['movable'][f'X{i}']={'angles':[0,90],'region_mm':[210,302,215,308]}
    result,report=place(b,p)
    assert result is not None,report
    assert {r['id'] for r in result['parts']}=={r['id'] for r in b['parts']}
    assert not audit(result)['findings']
    assert all(shape(result['outline']).covers(shape(r['envelope'])) for r in result['parts'])
    p['max_pose_evaluations']=1
    assert place(b,p)[1]['status']=='blocked'


def test_unauthorized_moves_and_existing_copper():
    b=unplaced();p=placement_policy(b)
    p['anchors']=[]
    with pytest.raises(ValueError,match='classify every'):
        place(b,p)
    p=placement_policy(b);b['parts'][1]['fixed']=True;p['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='must be an anchor'):
        place(b,p)
    b=unplaced();p=placement_policy(b);b['tracks']=[{'id':'wire','net':'P0','layer':'upper','a':[201,302],'b':[202,302],'width_mm':.25}];p['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='unrouted'):
        place(b,p)


def test_drilled_rotation_and_cluster_region():
    b=unplaced();p=placement_policy(b);del p['preflight']
    q=b['pads'][3];q['drill_mm']=.12;q['plated']=True
    q['drill_slot']={'size_mm':[.12,.26],'angle_deg':0}
    q['angle_deg']=0
    b['parts'][1]['native_angle_deg']=0
    p['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='drilled component'):
        place(b,p)
    p['movable']['X1']['allow_drilled']=True
    p['movable']['X1']['angles']=[90]
    p['clusters']=[{'root':'X1','members':['X1'],'bounds_mm':[206,301.5,210,305]}]
    result,report=place(b,p)
    assert result is not None,report
    assert result['pads'][3]['drill_slot']['angle_deg']==90
    assert result['pads'][3]['angle_deg']==270
    assert result['parts'][1]['native_angle_deg']==270
    assert report['engineering_clusters']==p['clusters']


def test_named_anchor_overhang_does_not_waive_copper_edge_checks():
    b=unplaced();p=placement_policy(b)
    b['parts'][0]['envelope']=rect([199.5,301.8,201.3,304.2])
    p['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='anchor courtyard outside board'):
        place(b,p)
    p['anchor_overhangs']={'X0':rect([199.5,301.8,200,304.2])}
    result,report=place(b,p,load_kernel(prefer='python'))
    assert result is not None,report
    assert result['parts'][0]==b['parts'][0]
    assert report['authorized_courtyard_overhangs']==[{'ref':'X0','area_mm2':1.2}]
    evidence=next(r['preflight'] for r in report['candidate_trials'] if r['candidate_digest']==digest(result))
    assert evidence['status']=='candidate_connected' and evidence['outside_outline']==[]
    assert evidence['authorized_courtyard_overhangs']==report['authorized_courtyard_overhangs']
    p['anchor_overhangs']={'X0':rect([199.8,301.8,200,304.2])}
    with pytest.raises(ValueError,match='anchor courtyard outside board'):
        place(b,p)
    p['anchor_overhangs']={'X1':rect([199.5,301.8,200,304.2])}
    with pytest.raises(ValueError,match='approved anchors'):
        place(b,p)
    p['anchor_overhangs']={'X0':rect([199.5,301.8,200,304.2])}
    b['pads'][0]['at']=[199.8,302];b['pads'][0]['shape']=rect([199.6,301.8,200,302.2])
    p['baseline_digest']=digest(b)
    with pytest.raises(ValueError,match='anchor geometry has unresolved conflicts'):
        place(b,p)
