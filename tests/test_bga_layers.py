"""Real interstitial vias and layer fallback, not synthetic pin aliases."""
from copy import deepcopy
import pytest
from kicad_scene.routing.bga_layers import route_bga_bundle,dogbone
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.track_geometry import track_length

def fixture():
    layers=['F.Cu','In1.Cu','In2.Cu','In3.Cu','In4.Cu','B.Cu']
    b={'schema':'pcb-geometry/1','units':'mm','layers':layers,'outline':{'kind':'rect','bounds':[0,0,30,15]},'nets':['GND'],'rules':{'clearance_mm':.1,'hole_clearance_mm':.2,'edge_clearance_mm':.2,'net_clearance_mm':{},'smd_drill_clearance_mm':.08},'parts':[],'pads':[],'tracks':[],'vias':[],'regions':[],'keepouts':[{'id':'wall','layers':['F.Cu'],'shape':{'kind':'rect','bounds':[14,0,16,15]}}]}
    pairs=[]
    for i in range(4):
        n=f'D{i}';b['nets'].append(n)
        for j,x in enumerate((4,26)):
            ref=f'X{i}_{j}';at=[x,6+i*.8];b['parts'].append({'id':ref,'origin':at,'fixed':True,'envelope':{'kind':'rect','bounds':[x-.2,at[1]-.2,x+.2,at[1]+.2]}});b['pads'].append({'id':ref+':1','part':ref,'pin':'1','at':at,'net':n,'shape':{'kind':'circle','at':at,'diameter':.38},'layers':['F.Cu'],'drill_mm':0,'plated':False})
    for k in range(2):
        g={'id':f'P{k}','members':[{'net':f'D{i}','from':f'X{i}_0:1','to':f'X{i}_1:1'} for i in (2*k,2*k+1)],'width_mm':.15,'gap_mm':.65,'allowed_layers':['F.Cu'],'max_skew_mm':.01,'pair_spacing':{'max_gap_mm':.67,'max_separated_mm':3.}}
        pairs.append({'group':g})
    s={'schema':'pcb-route-timing/1','baseline_digest':digest(b),'protected_layers':['In1.Cu','In3.Cu','In4.Cu'],'protected_nets':['GND'],'timing':{'id':'group','pairs':pairs,'max_inter_skew_mm':.01},'bundle_routing':{'grid_mm':.4,'max_layouts':2,'max_tuning_trials':20,'max_partition_states':0,'routing_region':{'kind':'rect','bounds':[1,3,29,12]},'region_guard_mm':.1,'min_inter_pair_gap_mm':.15}}
    return b,s

def test_interstitial_escape_real_through_vias():
    b,s=fixture();original=deepcopy(b);ids=[m['from'] for p in s['timing']['pairs'] for m in p['group']['members']]
    c,launch=dogbone(b,ids,width=.15)
    assert launch and b==original
    assert len(c['tracks'])==len(c['vias'])==4
    assert all(v['layers']==b['layers'] for v in c['vias'])
    assert all(track_length(t)==pytest.approx(.8/2*2**.5) for t in c['tracks'])
    assert not audit(c)['findings']

def test_automatic_layer_fallback_atomic():
    b,s=fixture();original=deepcopy(b)
    c,r=route_bga_bundle(b,s,['F.Cu','In2.Cu','B.Cu'])
    assert r['status']=='accepted',r
    assert r['trunk_layer']=='In2.Cu' and r['layer_attempts'][0]['status']=='blocked'
    assert b==original and audit(c)['joined_links']==4 and not audit(c)['findings']
    assert all(sum(v['net']==n for v in c['vias'])==2 for n in b['nets'] if n!='GND')
    assert max(r['physical_lengths_mm'].values())-min(r['physical_lengths_mm'].values())<1e-5
    assert not any(t['layer'] in s['protected_layers'] for t in c['tracks'])
    c,r=route_bga_bundle(b,s,['F.Cu']);assert c==b and r['status']=='blocked'


def test_physical_audit_rejects_missing_via_and_forged_target():
    from kicad_scene.routing.bga_layers import audit_bga_bundle
    b,s=fixture();c,r=route_bga_bundle(b,s,['In2.Cu'])
    assert r['status']=='accepted'
    assert audit_bga_bundle(c,s,r['target_length_mm'],expected_vias=2)['status']=='accepted'
    forged=audit_bga_bundle(c,s,r['target_length_mm']+1,expected_vias=2)
    assert forged['status']=='blocked'
    bad=deepcopy(c);bad['vias'].remove(next(v for v in bad['vias'] if v['net']=='D0'))
    assert audit_bga_bundle(bad,s,r['target_length_mm'],expected_vias=2)['status']=='blocked'


def test_bank_offset_search_skips_occupied_first_site():
    b,s=fixture()
    # The outward preferred lower-offset site is already a legal ground via.
    # A second bank offset must be discovered, even with one routing trial.
    b['vias'].append({'id':'existing-ground','net':'GND','at':[4.4,5.6],'diameter_mm':.48,'drill_mm':.25,'layers':b['layers']})
    assert not audit(b)['findings']
    s['baseline_digest']=digest(b);original=deepcopy(b)
    c,r=route_bga_bundle(b,s,['In2.Cu'],escape_width=.1,max_launch_trials=1)
    assert r['status']=='accepted',r
    assert b==original and not audit(c)['findings']
    assert audit(c)['joined_links']==4
    assert r['layer_attempts'][-1]['source_shift']==(.4,.4)
    assert all(x['track']['width_mm']==.1 for x in r['launches'].values())
    assert all(t['width_mm']==.15 for t in c['tracks'] if t['layer']=='In2.Cu')
    assert all(v['via'] for v in r['return_vias'])


def test_channel_escape_neckdown_restores_nominal_trunk():
    from kicad_scene.routing.bga_layers import audit_bga_bundle
    b,s=fixture();b['vias'].append({'id':'channel-obstacle','net':'GND','at':[5.2,6.0],'diameter_mm':.48,'drill_mm':.25,'layers':b['layers']});s['baseline_digest']=digest(b);original=deepcopy(b)
    kwargs=dict(force_escape=True,escape_width=.1,allocated_shifts=[[.4,-.4],[-.4,-.4]])
    c,r=route_bga_bundle(b,s,['In2.Cu'],**kwargs)
    assert c==b and r['status']=='blocked'
    c,r=route_bga_bundle(b,s,['In2.Cu'],channel_escape=True,max_channel_trials=8,**kwargs)
    assert r['status']=='accepted',r
    assert b==original and audit(c)['joined_links']==4 and not audit(c)['findings']
    assert r['channel_escape'][0]['neckdown_mm']==pytest.approx(.8)
    assert r['channel_escape'][1]['neckdown_mm']==0
    assert all(t['width_mm']==.15 for t in c['tracks'] if ':bundle:' in t['id'])
    assert audit_bga_bundle(c,s,r['target_length_mm'],expected_vias=2)['status']=='accepted'
    # A narrower-than-authorized track cannot pass the physical geometry gate.
    bad=deepcopy(c);next(t for t in bad['tracks'] if 'bga:channel:' in t['id'])['width_mm']=.05
    bad['constraints']={'track_width_mm':.1}
    with pytest.raises(ValueError,match='width'):audit(bad)
