import copy
from hashlib import sha256
import json

import pytest

from kicad_scene.milestones import REQUIRED, STAGES, revision, routing_guard, verify
from test_placement_preflight import bundle_board


def ledger(tmp_path, through='M4'):
    board=bundle_board()
    # These are synthetic test records, not real approvals.
    evidence=tmp_path/'evidence.txt';evidence.write_text('synthetic fixture evidence')
    placed=tmp_path/'placed.json';placed.write_text(json.dumps(board))
    critical=copy.deepcopy(board)
    critical['tracks']=[{'id':'critical','net':'P0','layer':'upper','a':[201,302],'b':[209,302],'width_mm':.25}]
    routed=tmp_path/'critical.json';routed.write_text(json.dumps(critical))
    entries=[]
    for stage in STAGES[:STAGES.index(through)+1]:
        entry={'stage':stage,'previous_revision':entries[-1]['revision'] if entries else None,
               'artifacts':{'evidence.txt':sha256(evidence.read_bytes()).hexdigest()},
               'checks':{name:{'status':'PASS','evidence':['evidence.txt']} for name in REQUIRED[stage]}}
        if stage in ('M3','M4'):
            artifact=placed if stage=='M3' else routed
            entry.update(board=artifact.name,critical_nets=['P0'],protected_layers=[])
            entry['artifacts'][artifact.name]=sha256(artifact.read_bytes()).hexdigest()
            from test_fanout_audit import write_evidence
            _, plan, report=write_evidence(tmp_path, stage, board if stage=='M3' else critical, critical_nets=['P0'])
            entry.update(fanout_plan=plan.name,fanout_report=report.name)
            for file in (plan, report, report.with_suffix('.svg')):
                entry['artifacts'][file.name]=sha256(file.read_bytes()).hexdigest()
        entry['revision']=revision(entry)
        entry['approval']={'decision':'APPROVED','revision':entry['revision'],'approver':'fixture only',
                           'response_source':'test fixture','quote':'synthetic approval'}
        entries.append(entry)
    path=tmp_path/'ledger.json';path.write_text(json.dumps({'schema':'kicad-scene-milestones/1','entries':entries}))
    return path, board, critical


def request(net,protected=()):
    return {'schema':'pcb-route-branch/1','net':net,'protected_nets':list(protected),'protected_layers':[]}


def test_approval_chain_and_frozen_artifacts(tmp_path):
    path,_,_=ledger(tmp_path)
    assert list(verify(path,'M4')[1])==['G0','M1','M2','M3','M4']
    with pytest.raises(ValueError,match='missing approval'):
        verify(path,'M5')
    (tmp_path/'evidence.txt').write_text('changed')
    with pytest.raises(ValueError,match='artifact changed'):
        verify(path,'M4')


def test_phase_and_critical_copper_guard(tmp_path):
    path,board,critical=ledger(tmp_path)
    with pytest.raises(ValueError,match='ordinary routing'):
        routing_guard(path,'critical',board,request('P1'))
    guard=routing_guard(path,'critical',board,request('P0'));guard(critical)
    with pytest.raises(ValueError,match='critical copper has changed'):
        routing_guard(path,'general',board,request('P1',['P0']))
    with pytest.raises(ValueError,match='touches or omits'):
        routing_guard(path,'general',critical,request('P0',['P0']))
    guard=routing_guard(path,'general',critical,request('P1',['P0']))
    candidate=copy.deepcopy(critical);candidate['tracks'][0]['width_mm']=.3
    with pytest.raises(ValueError,match='protected copper'):
        guard(candidate)
    candidate=copy.deepcopy(critical);candidate['parts'][0]['origin'][0]+=.1
    with pytest.raises(ValueError,match='placement'):
        guard(candidate)
    guard(critical)


def test_rejected_record_not_accepted(tmp_path):
    path,_,_=ledger(tmp_path,'M1');data=json.loads(path.read_text())
    data['entries'][-1]['approval']['decision']='REJECTED';path.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='recorded human approval'):
        verify(path,'M1')
