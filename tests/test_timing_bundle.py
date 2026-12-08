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
