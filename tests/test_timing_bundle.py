"""Ordered four-pair bundle with perpendicular dense pin banks and obstacles."""
from copy import deepcopy
import pytest
from test_routing_groups import fixture, rect
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.timing import audit_timing
from kicad_scene.routing.timing_bundle import route_timing_bundle,_angular


def bundle_fixture():
    b,_=fixture();b.update(outline=rect([0,0,64,45]),nets=['GND'],parts=[],pads=[],tuning_windows=[],keepouts=[])
    for name,bounds in [('U3',[18,12,35,25]),('U4',[38,10,45,18]),('U5',[38,37,48,42]),('C1',[10,20,14,25]),('C2',[13,37,16,40]),('R1',[36,22,39,25]),('C3',[46,28,49,31]),('R2',[56,18,59,20]),('C4',[48,9,50,11]),('C5',[29,39,32,41])]:
        b['keepouts'].append({'id':name,'layers':['F.Cu'],'shape':rect(bounds)})
    pairs=[]
    for i,label in enumerate(('CLK','D0','D1','D2')):
        names=[label+'P',label+'N'];b['nets']+=names
        members=[]
        for j,n in enumerate(names):
            d=(i-1.5)*1.25+(j-.5)*.5;pin=str(2*i+j+1)
            for ref,at in [('U1',[6,32+d]),('U2',[54+d,6])]:
                x,y=at;b['pads'].append({'id':ref+':'+pin,'part':ref,'pin':pin,'at':at,'net':n,'shape':rect([x-.125,y-.125,x+.125,y+.125]),'layers':['F.Cu'],'drill_mm':0,'plated':False})
            members.append({'net':n,'from':'U1:'+pin,'to':'U2:'+pin})
        pairs.append({'group':{'id':label,'members':members,'width_mm':.15,'gap_mm':.35,'max_skew_mm':.01,'pair_spacing':{'max_gap_mm':.36,'max_separated_mm':3.},'allowed_layers':['F.Cu']}})
    for ref,origin,env,fpname in [('U1',[6,32],[5.65,29.5,6.35,34.5],'BankV'),('U2',[54,6],[51.5,5.65,56.5,6.35],'BankH')]:
        x,y=origin;X,Y,U,V=env
        fp=[f'(footprint "{fpname}" (layer "F.Cu") (fp_rect (start {X-x} {Y-y}) (end {U-x} {V-y}) (stroke (width .05) (type default)) (fill none) (layer "F.CrtYd"))']
        for p in b['pads']:
            if p['part']==ref:fp.append(f'(pad "{p["pin"]}" smd rect (at {p["at"][0]-x:.6f} {p["at"][1]-y:.6f}) (size .25 .25) (layers "F.Cu" "F.Paste" "F.Mask"))')
        fp.append(')');b['parts'].append({'id':ref,'origin':origin,'fixed':True,'envelope':rect(env),'layer':'F.Cu','angle':0,'footprint':'Test:'+fpname,'footprint_native':' '.join(fp)})
    b['native_source']={'name':'bundle-fixture.kicad_pcb'}
    b['constraints']={'track_width_mm':.15,'net_nominal':{n:{'track_width':.15,'diff_pair_width':.15,'diff_pair_gap':.35} for n in b['nets'] if n!='GND'}}
    s={'schema':'pcb-route-timing/1','baseline_digest':digest(b),'timing':{'id':'lvds','pairs':pairs,'max_inter_skew_mm':.01},'bundle_routing':{'grid_mm':1.,'min_inter_pair_gap_mm':.2,'max_layouts':30,'max_tuning_trials':10000,'min_radius_mm':.45,'min_edge_radius_mm':.375,'min_straight_mm':.15,'self_gap_mm':.15,'max_cells':12}}
    return b,s


def test_bundle_both_tunings():
    b,s=bundle_fixture();original=deepcopy(b)
    c,r=route_timing_bundle(b,s)
    assert r['status']=='accepted',r
    assert b==original and audit(c)['joined_links']==8 and not audit(c)['findings']
    assert r['proposed_reservations'] and not b['tuning_windows']
    assert audit_timing(c,r['resolved_timing'],r['pairs'])['status']=='accepted'
    assert all(p['tuning'] for p in r['pairs'].values())
    assert any(p.get('coupled_tuning') for p in r['pairs'].values())
    assert not _angular(c,set(b['nets']))['violations']
    assert not r['quality']['violations']
    assert all(q['min_conductor_radius_mm']>=.45-1e-5 for q in r['quality']['nets'].values() if q['min_conductor_radius_mm'] is not None)
    assert any(w.get('sweep_radius_mm') for w in c['tuning_windows'])


def test_bundle_rolls_back_on_wall():
    b,s=bundle_fixture();b['keepouts'].append({'id':'wall','layers':['F.Cu'],'shape':rect([32,0,33,45])});s['baseline_digest']=digest(b)
    c,r=route_timing_bundle(b,s)
    assert c==b and r['status']=='blocked' and r['rolled_back']


@pytest.mark.parametrize('count',[1,3,6])
@pytest.mark.parametrize('sign',[-1,1])
def test_sweep_train_offsets(count,sign):
    import math
    from kicad_scene.track_geometry import sweep_train_dimensions,sweep_meander,track_length,arc_parameters,track_tangent,sweep_angle
    from kicad_scene.routing.timing import _offset_piece
    R=.70005;theta=sweep_angle(.9*count,R,count)
    amp,span,extra=sweep_train_dimensions(R,theta,count)
    p=sweep_meander([2.,4.],[1.,0.],sign,R,theta,count)
    assert len(p)==2*count+1 and p[-1]['b']==pytest.approx([2+span,4],abs=1e-6)
    for d in (-.25,.25):
        q=[_offset_piece(t,d) for t in p]
        assert sum(map(track_length,q))-span==pytest.approx(extra,abs=1e-5)
        assert min(arc_parameters(t['a'],t['mid'],t['b'])[1] for t in q)>=.45
        assert q[0]['a']==pytest.approx([2,4+d],abs=1e-6)
        assert q[-1]['b']==pytest.approx([2+span,4+d],abs=1e-6)
        for a,b in zip(q,q[1:]):
            assert a['b']==pytest.approx(b['a'],abs=2e-6)
            assert track_tangent(a,False)==pytest.approx([-x for x in track_tangent(b)],abs=2e-5)


def test_quality_rejects_tight_arc_short_leg_and_nonlocal_return():
    from kicad_scene.routing.timing_bundle import audit_bundle_quality
    def t(a,b,mid=None):
        return dict(id=str(a),net='P',a=a,b=b,width_mm=.15,**({'mid':mid} if mid else {}))
    arc=t([0.,0.],[.4,0.],[.2,.2]);line=t([.4,0.],[.4,-.05])
    r=audit_bundle_quality({'tracks':[arc,line]},{'P'},{})
    assert any(v[2]=='radius' for v in r['violations']) and any(v[2]=='short straight' for v in r['violations'])
    path=[[0.,0.],[3.,0.],[3.,.2],[0.,.2]]
    r=audit_bundle_quality({'tracks':[t(a,b) for a,b in zip(path,path[1:])]},{'P'},{})
    assert any(v[1]=='nonlocal self clearance' for v in r['violations'])


def test_region_audit_copper_guard_holes_and_reservation():
    from kicad_scene.routing.timing_bundle import audit_bundle_region
    b,_=fixture();nets={'P','N'}
    p={'routing_region':rect([1,3,19,7])}
    b['tracks']=[dict(id='p',net='P',layer='F.Cu',width_mm=.15,a=[2,3.24],b=[18,3.24])]
    assert audit_bundle_region(b,nets,'F.Cu',p)['status']=='accepted'
    b['tracks'][0].update(a=[2,3.20],b=[18,3.20])
    assert audit_bundle_region(b,nets,'F.Cu',p)['status']=='blocked'
    b['tracks'][0].update(a=[2,5],b=[18,5])
    p={'routing_region':{'kind':'polygon','outer':[[1,3],[19,3],[19,7],[1,7]],'holes':[[[8,4],[10,4],[10,6],[8,6]]]}}
    assert audit_bundle_region(b,nets,'F.Cu',p)['status']=='blocked'
    b['tracks']=[];b['tuning_windows']=[{'id':'outside','net':'P','layer':'F.Cu','bounds_mm':[2,2,4,4]}]
    assert audit_bundle_region(b,nets,'F.Cu',p)['violations']==[['outside','reservation outside routing region']]
    with pytest.raises(ValueError,match='below effective clearance'):
        audit_bundle_region(b,nets,'F.Cu',{**p,'region_guard_mm':.1})


def test_fixed_region_atomic_rollback():
    b,s=bundle_fixture();s['bundle_routing']['routing_region']=rect([3,29,20,35])
    c,r=route_timing_bundle(b,s)
    assert c==b and r['status']=='blocked' and r['rolled_back']


def test_two_coupled_tuning_sections_inside_region():
    from kicad_scene.routing.timing_bundle import _tune_options,_routing_region,audit_bundle_region
    from kicad_scene.routing.group import route_group,audit_group
    b,g=fixture();g['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':.01}
    b['outline']=rect([0,0,40,12]);g['sections'][0]['points'][-1][0]=38
    for part in b['parts']:
        if part['id'].endswith('1'):
            part['origin'][0]+=20
            part['envelope']['bounds'][0]+=20;part['envelope']['bounds'][2]+=20
    for pad in b['pads']:
        if pad['part'].endswith('1'):
            # fixture uses a shared at/origin list for each part and pad.
            pad['shape']['bounds'][0]+=20;pad['shape']['bounds'][2]+=20
    c,r=route_group(b,g)
    assert r['status']=='accepted'
    policy={'routing_region':rect([1,3,39,8]),'max_cells':4,'min_inter_pair_gap_mm':.15}
    region,guard=_routing_region(c,{'P','N'},'F.Cu',policy)
    # Deliberately put two corrections on the same initially straight pair.
    # The second must discover an unused run, not overwrite the first.
    c,g,r=next(_tune_options(c,g,r,['P','N'],.8,policy,[1000],region,guard))
    c,g,r=next(_tune_options(c,g,r,['P','N'],.8,policy,[1000],region,guard))
    assert len(r['coupled_tuning_sections'])==2
    assert len({s['reservation_id'] for s in r['coupled_tuning_sections']})==2
    assert r['coupled_tuning']['added_mm']==pytest.approx({'P':1.6,'N':1.6},abs=2e-5)
    assert audit_group(c,g,r)['status']=='accepted'
    assert audit_bundle_region(c,{'P','N'},'F.Cu',policy)['status']=='accepted'
    assert not audit(c)['findings']


@pytest.mark.parametrize('angle',[45,-45])
def test_diagonal_coupled_tuning_with_real_oriented_reservation(angle):
    from math import cos,sin,radians
    from shapely.affinity import rotate,translate
    from kicad_scene.routing.geometry import shape
    from kicad_scene.routing.group import route_group,audit_group
    from kicad_scene.routing.timing_bundle import _tune_options,audit_bundle_region,_routing_region
    from kicad_scene.routing.tuning_windows import window_region,review
    b,g=fixture();g['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':.01}
    b['outline']=rect([0,0,40,40]);theta=radians(angle)
    def at(p):return [round(15+cos(theta)*p[0]-sin(theta)*p[1],6),round(15+sin(theta)*p[0]+cos(theta)*p[1],6)]
    def transformed(s):
        poly=translate(rotate(shape(s),angle,origin=(0,0)),15,15)
        return {'kind':'polygon','outer':[list(p) for p in poly.exterior.coords[:-1]]}
    for p in b['parts']:p['origin']=at(p['origin']);p['envelope']=transformed(p['envelope'])
    for p in b['pads']:p['at']=at(p['at']);p['shape']=transformed(p['shape'])
    g['sections'][0]['points']=[at(p) for p in g['sections'][0]['points']]
    from kicad_scene.routing.timing_bundle import _emit_layout
    c,rs=_emit_layout(b,[g],g['sections'][0]['points'],[-.25,.25]);r=rs[g['id']]
    assert audit_group(c,g,r)['status']=='accepted'
    # Narrow diagonal strip excludes the world-space AABB of a valid window.
    policy={'routing_region':transformed(rect([1,2,19,8])), 'max_cells':12}
    region,guard=_routing_region(c,{'P','N'},'F.Cu',policy)
    c,g,r=next(_tune_options(c,g,r,['P','N'],1.,policy,[1000],region,guard))
    w=c['tuning_windows'][0]
    assert w['axis']=='u' and w['angle_deg']==angle
    assert r['coupled_tuning']['cells']==1
    assert r['coupled_tuning']['added_mm']==pytest.approx({'P':1.,'N':1.},abs=1e-5)
    assert review(c)[0]['template_count']==1
    assert region.covers(window_region(w))
    assert audit_bundle_region(c,{'P','N'},'F.Cu',policy)['status']=='accepted'
    assert audit_group(c,g,r)['status']=='accepted' and not audit(c)['findings']
    assert not _angular(c,{'P','N'})['violations']


def test_adaptive_cells_and_late_pocket():
    from kicad_scene.routing.timing_bundle import _tune_options,_routing_region
    from kicad_scene.routing.group import route_group
    from kicad_scene.routing.tuning_windows import window_region
    b,g=fixture();g['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':.01}
    b['outline']=rect([0,0,40,12]);g['sections'][0]['points'][-1][0]=38
    for part in b['parts']:
        if part['id'].endswith('1'):
            part['origin'][0]+=20;part['envelope']['bounds'][0]+=20;part['envelope']['bounds'][2]+=20
    for pad in b['pads']:
        if pad['part'].endswith('1'):pad['shape']['bounds'][0]+=20;pad['shape']['bounds'][2]+=20
    c,r=route_group(b,g);assert r['status']=='accepted'
    # No room for tuning before x=20. Do not provide tuning waypoints.
    for id,bounds in [('above',[1,1,20,4.4]),('below',[1,5.6,20,10])]:
        c['keepouts'].append({'id':id,'layers':['F.Cu'],'shape':rect(bounds)})
    for max_amp,minimum_cells in [(3.,1),(.5,3)]:
        result,gg,rr=next(_tune_options(c,g,r,['P','N'],1.,{'max_amplitude_mm':max_amp,'max_cells':12},[1000]))
        detail=rr['coupled_tuning']; assert detail['amplitude_mm']<=max_amp+1e-6
        assert detail['cells']>=minimum_cells
        if max_amp==3.:assert detail['cells']==1
        assert window_region(result['tuning_windows'][0]).bounds[0]>=20
        assert not audit(result)['findings']


def test_joint_tuning_retries_skew_before_fragmenting(monkeypatch):
    """A centered skew edit must not force a split in the remaining run."""
    from collections import defaultdict
    from kicad_scene.routing import timing_bundle as tb
    g={'id':'P','members':[{'net':'P'},{'net':'N'}],'max_skew_mm':.01}
    report={'status':'accepted','lengths_mm':{'P':10.,'N':11.}}
    calls=[]
    def options(cur,g,r,names,delta,policy,budget,region,guard,*,pending_skew=False,preserve_run=False):
        calls.append((tuple(cur),tuple(names),round(delta,6)))
        budget[0]-=1
        if len(names)==2:
            if pending_skew or 'middle' in cur:return
            assert 'end' in cur
            yield cur+['train'],g,{**r,'status':'accepted','lengths_mm':{'P':13.,'N':13.},'coupled_tuning_sections':[{'cells':2}]}
        else:
            for loc in ('middle','end'):
                yield cur+[loc],g,{**r,'status':'accepted','lengths_mm':{'P':11.,'N':11.}}
    monkeypatch.setattr(tb,'_tune_options',options)
    stats=defaultdict(int);budget=[100]
    c,gs,rs=tb._joint_tuning([], [g], {'P':report}, {'pairs':[{'group':g}]}, {},budget,None,0.,.01,13.,2,stats)
    assert c==['end','train'] and gs==[g]
    assert len(rs['P']['coupled_tuning_sections'])==1
    assert stats['distributed_fallbacks']==0
    assert (('middle',),('P','N'),2.) in calls
    assert all(d in (1.,2.) for _,_,d in calls)


def test_joint_tuning_split_is_only_fallback(monkeypatch):
    from collections import defaultdict
    from kicad_scene.routing import timing_bundle as tb
    g={'id':'P','members':[{'net':'P'},{'net':'N'}],'max_skew_mm':.01}
    report={'status':'accepted','lengths_mm':{'P':10.,'N':10.}}
    calls=[]
    def options(cur,g,r,names,delta,policy,budget,region,guard,*,pending_skew=False,preserve_run=False):
        calls.append(delta);budget[0]-=1
        if delta>1.001:return
        sections=[*r.get('coupled_tuning_sections',[]),{'cells':1}]
        yield cur+[delta],g,{**r,'status':'incomplete' if pending_skew else 'accepted','lengths_mm':{n:v+delta for n,v in r['lengths_mm'].items()},'coupled_tuning_sections':sections}
    monkeypatch.setattr(tb,'_tune_options',options)
    monkeypatch.setattr(tb,'audit_group',lambda c,g,r:{**r,'status':'accepted'})
    stats=defaultdict(int)
    args=([],[g],{'P':report},{'pairs':[{'group':g}]},{})
    assert tb._joint_tuning(*args,[100],None,0.,.01,12.,1,stats) is None
    assert all(d==2. for d in calls)
    calls.clear();result=tb._joint_tuning(*args,[100],None,0.,.01,12.,2,stats)
    assert result[0]==[1.,1.] and stats['distributed_fallbacks']==1
    assert calls[0]==2. and len(result[2]['P']['coupled_tuning_sections'])==2


def test_pending_skew_audit_not_final_approval():
    # Construct one perpendicular pair using two legal 45-degree bends.
    # Exercise real geometry, not just the allocator control flow.
    from kicad_scene.routing.timing_bundle import _emit_layout,_tune_options,_joint_tuning
    from kicad_scene.routing.group import audit_group
    from collections import defaultdict
    b,g=fixture();b['outline']=rect([0,0,40,30]);g['pair_spacing']={'max_gap_mm':.36,'max_separated_mm':4.}
    g.pop('sections',None)
    for m,dy in zip(g['members'],(-.25,.25)):
        for key,at in [('from',[2.,15.+dy]),('to',[32.+dy,2.])]:
            pad=next(p for p in b['pads'] if p['id']==m[key]);p=next(p for p in b['parts'] if p['id']==pad['part']);x,y=at
            pad.update(at=at,shape=rect([x-.125,y-.125,x+.125,y+.125]));p.update(origin=at,envelope=rect([x-.15,y-.15,x+.15,y+.15]))
    raw,rs=_emit_layout(b,[g],[[2.,15.],[23.,15.],[32.,6.],[32.,2.]],[-.25,.25]);r=rs[g['id']]
    assert audit_group(raw,g,r)['status']=='blocked'
    policy={'max_cells':4,'max_amplitude_mm':3.,'min_inter_pair_gap_mm':.15}
    c,g2,r2=next(_tune_options(raw,g,r,[m['net'] for m in g['members']],2.,policy,[1000],pending_skew=True))
    assert r2['status']=='incomplete' and g2['max_skew_mm']==g['max_skew_mm']
    assert audit_group(c,g2,r2)['status']=='blocked'
    target=max(r['lengths_mm'].values())+2.
    c,gs,rs=_joint_tuning(raw,[g],rs,{'pairs':[{'group':g}]},policy,[1000],None,0.,.01,target,2,defaultdict(int))
    assert audit_group(c,gs[0],rs[g['id']])['status']=='accepted'
    assert len(rs[g['id']]['coupled_tuning_sections'])==1 and rs[g['id']]['tuning']
    assert rs[g['id']]['lengths_mm']==pytest.approx({m['net']:target for m in g['members']},abs=1e-5)
    assert not audit(c)['findings']


def staggered_partition_fixture():
    """Independent rectangular authorization, with staggered obstacle edges."""
    b,s=bundle_fixture()
    b['keepouts']=[{'id':ref,'layers':['F.Cu'],'shape':rect(bounds)} for ref,bounds in
                   [('U3',[18,30.5,33,31.25]),('U4',[32,31.1,43,32.25])]]
    for p in b['pads']:
        if p['part']=='U2':
            d=p['at'][0]-54;p['at']=[58,32+d];x,y=p['at'];p['shape']=rect([x-.125,y-.125,x+.125,y+.125])
    for p in b['parts']:
        if p['id']=='U2':p.update(origin=[58,32],envelope=rect([57.65,29.5,58.35,34.5]),footprint='Test:BankV',footprint_native=b['parts'][0]['footprint_native'])
    s['baseline_digest']=digest(b)
    s['bundle_routing'].update(grid_mm=.5,routing_region=rect([3,27.5,61,36.5]),region_guard_mm=.15,max_partition_states=64,max_layouts=10,max_tuning_trials=3000)
    return b,s


def test_staggered_ordered_partition_and_joint_timing():
    b,s=staggered_partition_fixture();before=deepcopy(b)
    disabled=deepcopy(s);disabled['bundle_routing']['max_partition_states']=0
    c,r=route_timing_bundle(b,disabled)
    assert c==b and r['status']=='blocked' and r['rolled_back']
    c,r=route_timing_bundle(b,s)
    assert b==before and r['status']=='accepted',r
    assert [q['pairs'] for q in r['sub_bundles']]==[['CLK','D0'],['D1','D2']]
    assert abs(r['sub_bundles'][0]['backbone'][1][0]-r['sub_bundles'][1]['backbone'][1][0])>10
    assert audit(c)['joined_links']==8 and not audit(c)['findings']
    assert r['inter_skew_mm']<.01 and r['routing_region_audit']['status']=='accepted'
    assert any(v.get('coupled_tuning') for v in r['pairs'].values())
    assert not r['quality']['violations'] and not r['angular']['violations']
    assert audit_timing(c,r['resolved_timing'],r['pairs'])['status']=='accepted'


def test_partition_budget_and_wall_rollback():
    b,s=staggered_partition_fixture();s['bundle_routing']['max_partition_states']=1
    c,r=route_timing_bundle(b,s)
    assert c==b and r['status']=='blocked' and r['search']['partition_states']<=1
    b['keepouts'].append({'id':'wall','layers':['F.Cu'],'shape':rect([45,0,46,45])})
    s['baseline_digest']=digest(b);s['bundle_routing']['max_partition_states']=12
    c,r=route_timing_bundle(b,s)
    assert c==b and r['status']=='blocked' and r['search']['partition_states']<=12


def test_straight_dense_bank_launch_respects_actual_copper():
    b,s=staggered_partition_fixture();b['keepouts']=[]
    for p in list(b['pads']):
        x,y=p['at'];x+=-.8 if p['part']=='U1' else .8
        q={**p,'id':p['id']+':inner','pin':p['pin']+'i','net':None,'at':[x,y],'shape':rect([x-.125,y-.125,x+.125,y+.125])}
        b['pads'].append(q)
    s['baseline_digest']=digest(b);s['bundle_routing'].update(max_partition_states=0,max_layouts=2,routing_region=rect([3,27,61,37]))
    c,r=route_timing_bundle(b,s)
    assert r['status']=='accepted',r
    assert len(r['sub_bundles'])==1 and audit(c)['joined_links']==8
    # Real copper in the outward launch direction must not be ignored.
    b['keepouts']=[{'id':'launch-wall','layers':['F.Cu'],'shape':rect([6.3,27,6.6,37])}];s['baseline_digest']=digest(b)
    c,r=route_timing_bundle(b,s)
    assert c==b and r['status']=='blocked'
