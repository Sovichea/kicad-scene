from copy import deepcopy
import math

import pytest

from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.timing import audit_timing, route_timing
from kicad_scene.routing.tuning_windows import review
from kicad_scene.track_geometry import track_length
from test_routing_groups import rect, fixture


def timing_fixture(count=2):
    board,_=fixture(); board.update(outline=rect([0,0,30,10*count+3]),nets=['GND'],parts=[],pads=[],tuning_windows=[])
    pairs=[]
    for i in range(count):
        y=5+10*i; end=22-3*i; names=[f'D{i}P',f'D{i}N']
        board['nets'].extend(names)
        for n,dy in zip(names,(-.25,.25)):
            for j,x in enumerate((2,end)):
                ref=n+str(j);at=[x,y+dy]
                board['parts'].append({'id':ref,'origin':at,'fixed':True,'envelope':rect([x-.15,y+dy-.15,x+.15,y+dy+.15])})
                board['pads'].append({'id':ref+':pad','part':ref,'pin':'1','at':at,'net':n,'shape':rect([x-.125,y+dy-.125,x+.125,y+dy+.125]),'layers':['F.Cu'],'drill_mm':0,'plated':False})
        g={'id':f'D{i}','members':[{'net':n,'from':n+'0:pad','to':n+'1:pad'} for n in names],
           'width_mm':.15,'gap_mm':.35,'max_skew_mm':.01,'pair_spacing':{'max_gap_mm':.36,'max_separated_mm':.01},
           'allowed_layers':['F.Cu'],'sections':[{'layer':'F.Cu','points':[[2,y],[end,y]]}]}
        if i:
            w=dict(id=f'W{i}',net=names[0],partner_net=names[1],pair_gap_mm=.35,layer='F.Cu',bounds_mm=[3,y-3, end-1,y+3],axis='x',width_mm=.15,amplitude_mm=2.2,leg_separation_mm=1.4,min_radius_mm=.15,min_leg_mm=.3,self_gap_mm=.15,guard_mm=.15,required_extra_mm=3*i)
            board['tuning_windows'].append(w)
            g['tuning']={'reservation_ids':[w['id']],'max_amplitude_mm':2.2,'max_attempts':6,'min_radius_mm':.15,'min_leg_mm':.3,'layer':'F.Cu'}
        pairs.append({'group':g})
    request={'schema':'pcb-route-timing/1','baseline_digest':digest(board),'timing':{'id':'lvds','pairs':pairs,'max_inter_skew_mm':.01,'max_search_states':64}}
    return board,request


def test_coupled_timing_aligns_three_pairs_with_native_arcs():
    b,s=timing_fixture(3);original=deepcopy(b)
    out,r=route_timing(b,s,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    assert r['inter_skew_mm']<1e-5
    assert all(v==pytest.approx(20,abs=1e-5) for v in r['adjusted_lengths_mm'].values())
    for pair in r['pairs'].values():
        assert pair['skew_mm']<1e-5 and pair['pair_spacing']['pass']
    assert r['pairs']['D1']['coupled_tuning']['cells']>=1
    assert r['pairs']['D2']['coupled_tuning']['cells']>=2
    assert audit(out)['joined_links']==6 and not audit(out)['findings'] and b==original
    assert any('mid' in t for t in out['tracks'])
    assert audit_timing(out,s['timing'],r['pairs'])['status']=='accepted'
    # Reported lengths are not trusted by the independent audit.
    forged=deepcopy(r['pairs']);forged['D1']['lengths_mm']={'D1P':1,'D1N':1}
    assert audit_timing(out,s['timing'],forged)['adjusted_lengths_mm']['D1']==pytest.approx(20,abs=1e-5)


def test_timing_rolls_back_when_budget_or_window_missing():
    b,s=timing_fixture(3);s['timing']['max_search_states']=1
    out,r=route_timing(b,s,load_kernel(prefer='python'))
    assert out==b and r['status']=='blocked' and r['rolled_back']
    s['timing']['max_search_states']=64
    del s['timing']['pairs'][2]['group']['tuning']
    out,r=route_timing(b,s,load_kernel(prefer='python'))
    assert out==b and r['status']=='blocked'


def test_timing_offsets_and_scope():
    b,s=timing_fixture();s['timing']['pairs'][1]['offset_mm']=-3
    out,r=route_timing(b,s,load_kernel(prefer='python'))
    assert r['status']=='accepted' and r['search_states']==0
    assert r['pairs']['D1']['lengths_mm']['D1P']==pytest.approx(17)
    s['protected_nets']=['D1P']
    with pytest.raises(ValueError,match='protected group net'):route_timing(b,s)
    del s['protected_nets'];s['timing']['pairs'][1]['group']['allowed_layers']=['B.Cu']
    with pytest.raises(ValueError):route_timing(b,s)


def test_paired_window_protects_both_members():
    b,s=timing_fixture()
    assert review(b)[0]['partner_net']=='D1N'
    b['tracks']=[{'id':'foreign','net':'D0P','layer':'F.Cu','a':[5,14],'b':[7,14],'width_mm':.15},
                 {'id':'partner','net':'D1N','layer':'F.Cu','a':[5,16],'b':[7,16],'width_mm':.15}]
    findings=audit(b)['findings']
    assert ['tuning_window_copper','W1','foreign'] in findings
    assert ['tuning_window_copper','W1','partner'] not in findings


def test_preflight_timing_and_reference_pending():
    from kicad_scene.routing.preflight import evaluate
    from test_placement_preflight import policy
    b,s=timing_fixture();p=policy(b);p.update(allowed_layers=['F.Cu','B.Cu'],protected_layers=['In1.Cu','In2.Cu'],protected_nets=['GND'],ordinary_nets=[],critical_timing_trials=[s['timing']])
    out,r=evaluate(b,p,load_kernel(prefer='python'))
    assert r['status']=='candidate_connected',r
    assert r['draft_group_intents'][0]['schema']=='pcb-route-timing/1'
    assert r['groups'][0]['route']['inter_skew_mm']<1e-5
    s['timing']['pairs'][0]['group']['reference']={'net':'GND','layers':{'F.Cu':'In1.Cu'},'max_uncovered_mm':0}
    out,r=evaluate(b,p,load_kernel(prefer='python'))
    assert r['status']=='marginal_or_untested' and r['groups'][0]['status']=='reference_pending',r
    assert audit(out)['joined_links']==4
    p['ordinary_nets']=['D1N']
    with pytest.raises(ValueError,match='reservation owners'):evaluate(b,p)


def test_four_channel_native_roundtrip(tmp_path):
    import json
    from kicad_scene import pcb_export, pcb_model
    from kicad_scene.routing.native_input import prepare_native
    from test_arc_tuning import native_ready
    b,s=timing_fixture(4)
    # Provide a wider last lane and enough height for the 9 mm correction.
    w=b['tuning_windows'][-1];w.update(amplitude_mm=3.8,bounds_mm=[3,30,12,40])
    s['timing']['pairs'][-1]['group']['tuning']['max_amplitude_mm']=3.8
    native_ready(b);s['baseline_digest']=digest(b)
    c,r=route_timing(b,s,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    assert len(r['pairs'])==4 and audit(c)['joined_links']==8
    src=tmp_path/'timing.json';src.write_text(json.dumps(c));dst=tmp_path/'timing.kicad_pcb'
    pcb_export.write_native(src,pcb_model.load(src),dst,project=dst.with_suffix('.kicad_pro'),project_rules={'min_track_width':.15,'min_clearance':.15})
    native=prepare_native(dst)
    assert not audit(native)['findings'] and audit(native)['joined_links']==8
    for n in b['nets']:
        expected=sum(track_length(t) for t in c['tracks'] if t['net']==n)
        actual=sum(track_length(t) for t in native['tracks'] if t['net']==n)
        assert actual==pytest.approx(expected,abs=1e-6)


def test_intraskew_then_coupled_tuning_same_pair():
    from test_tuning_windows import pair
    b,s=pair();b['outline']=rect([0,0,30,24])
    s['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':5}
    s['sections'][0]['points']=[[2,5],[18,5],[18,10]]
    for net,x in [('P',18.25),('N',17.75)]:
        p=next(p for p in b['pads'] if p['id']==net+'1:pad')
        p['at']=[x,10];p['shape']=rect([x-.125,9.875,x+.125,10.125])
        part=next(p for p in b['parts'] if p['id']==net+'1')
        part['origin']=[x,10];part['envelope']=rect([x-.15,9.85,x+.15,10.15])
    b['tuning_windows'][0]['bounds_mm']=[3,5,8,9]
    b['tuning_windows'].append(dict(b['tuning_windows'][0],id='paired',net='P',partner_net='N',pair_gap_mm=.35,
          bounds_mm=[9,2,16.5,9],amplitude_mm=2.2,leg_separation_mm=1.4,required_extra_mm=2))
    s['tuning']['reservation_ids'].append('paired');s['tuning']['max_amplitude_mm']=2.2
    other,request=timing_fixture()
    g=request['timing']['pairs'][0]['group'];g['sections'][0]['points']=[[2,15],[26,15]]
    # Copy the straight pair and move it above the turned pair.
    for pad in other['pads'][:4]:
        x=2 if pad['at'][0]==2 else 26;y=pad['at'][1]+10
        pad['at']=[x,y];pad['shape']=rect([x-.125,y-.125,x+.125,y+.125]);b['pads'].append(pad)
        part=next(p for p in other['parts'] if p['id']==pad['part']);part['origin']=[x,y];part['envelope']=rect([x-.15,y-.15,x+.15,y+.15]);b['parts'].append(part)
    b['nets']+=['D0P','D0N']
    request={'schema':'pcb-route-timing/1','baseline_digest':digest(b),'timing':{'id':'both','pairs':[{'group':g},{'group':s}],'max_inter_skew_mm':.01,'max_search_states':64}}
    c,r=route_timing(b,request,load_kernel(prefer='python'))
    assert r['status']=='accepted',r
    tuned=r['pairs'][s['id']];assert tuned['tuning'] and tuned['coupled_tuning']
    assert tuned['skew_mm']<=s['max_skew_mm'] and r['inter_skew_mm']<1e-5
    forged=deepcopy(r['pairs']);del forged[s['id']]['tracks']
    assert audit_timing(c,request['timing'],forged)['status']=='blocked'


def test_timing_final_audit_cli_and_guard(tmp_path):
    import json
    from hashlib import sha256
    from kicad_scene.milestones import REQUIRED, STAGES, revision, routing_guard
    from kicad_scene.routing.timing import main
    b,s=timing_fixture()
    placed=tmp_path/'placed.json';placed.write_text(json.dumps(b))
    ledger=tmp_path/'ledger.json';entries=[]
    for stage in STAGES[:4]:
        entry={'stage':stage,'previous_revision':entries[-1]['revision'] if entries else None,
               'artifacts':{placed.name:sha256(placed.read_bytes()).hexdigest()},
               'checks':{name:{'status':'PASS','evidence':[placed.name]} for name in REQUIRED[stage]}}
        if stage=='M3':
            from test_fanout_audit import write_evidence
            _,plan,report=write_evidence(tmp_path,'timing-m3',b, critical_nets=[n for n in b['nets'] if n!='GND'])
            entry.update(board=placed.name,critical_nets=[n for n in b['nets'] if n!='GND'],protected_layers=[],
                         fanout_plan=plan.name,fanout_report=report.name)
            for file in (plan,report,report.with_suffix('.svg')):
                entry['artifacts'][file.name]=sha256(file.read_bytes()).hexdigest()
        entry['revision']=revision(entry);entry['approval']={'decision':'APPROVED','revision':entry['revision'],'approver':'fixture only','response_source':'test fixture','quote':'synthetic approval'};entries.append(entry)
    ledger.write_text(json.dumps({'schema':'kicad-scene-milestones/1','entries':entries}))
    guard=routing_guard(ledger,'critical',b,s)
    c,r=route_timing(b,s,load_kernel(prefer='python'));assert r['status']=='accepted';guard(c)
    # The paired reservation binds both members to the critical scope.
    entries[-1]['critical_nets'].remove('D1N');entries[-1]['revision']=revision(entries[-1]);entries[-1]['approval']['revision']=entries[-1]['revision']
    ledger.write_text(json.dumps({'schema':'kicad-scene-milestones/1','entries':entries}))
    with pytest.raises(ValueError,match='reservation owners'):routing_guard(ledger,'critical',b,s)
    paths=[tmp_path/f'{name}.json' for name in ('routed','intent','report','audit')]
    for path,data in zip(paths,(c,s,r)):path.write_text(json.dumps(data))
    args=[str(paths[0]),'--intent',str(paths[1]),'--report',str(paths[2]),'--output',str(paths[3])]
    assert main(args)==0
    assert json.loads(paths[3].read_text())['inter_skew_mm']<1e-5
    del r['pairs']['D1']['tracks'];paths[2].write_text(json.dumps(r))
    assert main(args)==2
