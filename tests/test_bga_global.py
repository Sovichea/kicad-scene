from copy import deepcopy
from test_bga_layers import fixture
from kicad_scene.routing.bga_global import allocate_bga_channels,route_reserved_channels,release_bga_allocation
from kicad_scene.routing.geometry import audit,digest


def test_joint_channel_reservation_and_consumption():
    b,s=fixture();original=deepcopy(b)
    b['vias'].append({'id':'channel-obstacle','net':'GND','at':[5.2,6.0],'diameter_mm':.48,'drill_mm':.25,'layers':b['layers']})
    c,r=allocate_bga_channels(b,[s],layers=['In2.Cu'],bank_limit=1)
    assert r['status']=='accepted' and r['assigned_timing_groups']==1,r
    a=r['allocations']['group'];assert a['channels'] and audit(c)['joined_links']==0 and not audit(c)['findings']
    assert release_bga_allocation(c,a)==b
    s['baseline_digest']=digest(c);out,rep=route_reserved_channels(c,s,a)
    assert rep['status']=='accepted',rep
    assert audit(out)['joined_links']==4 and not audit(out)['findings']
    assert all(t in out['tracks'] for ch in a['channels'] for t in ch['tracks'])
    bad=deepcopy(s);bad['timing']['target_length_mm']=1
    out,rep=route_reserved_channels(c,bad,a)
    assert out==c and rep['status']=='blocked' and rep['reserved_channels_retained']


def test_competing_channel_options_are_jointly_allocated():
    b,s=fixture();b['outline']['bounds'][3]=20;s['bundle_routing']['routing_region']['bounds'][3]=18
    q=deepcopy(s);q['timing']['id']='second'
    for pair in q['timing']['pairs']:
        pair['group']['id']+='B'
        for m in pair['group']['members']:
            m['net']+='B';m['from']+='B';m['to']+='B';b['nets'].append(m['net'])
    for p in deepcopy(b['parts']):
        p['id']+='B';p['origin'][1]+=3.2;p['envelope']['bounds'][1]+=3.2;p['envelope']['bounds'][3]+=3.2;b['parts'].append(p)
    for p in deepcopy(b['pads']):
        p['id']+='B';p['part']+='B';p['net']+='B';p['at'][1]+=3.2
        # The source fixture aliases pad shape and pad coordinate.
        p['shape']['at']=p['at'].copy();b['pads'].append(p)
    c,r=allocate_bga_channels(b,[s,q],layers=['In2.Cu','B.Cu'],bank_limit=1)
    assert r['status']=='accepted' and r['assigned_timing_groups']==2 and r['conflicts']>0,r
    assert r['same_layer_overlap_score']==0 and r['allocations']['group']['layer']!=r['allocations']['second']['layer']
    assert len(c['vias'])==16 and len({tuple(v['at']) for v in c['vias']})==16
    assert not audit(c)['findings'] and audit(c)['joined_links']==0
    s['baseline_digest']=digest(c);a=r['allocations']['group']
    out,rep=route_reserved_channels(c,s,a)
    assert rep['status']=='accepted',rep
    assert all(t in out['tracks'] for ch in r['allocations']['second']['channels'] for t in ch['tracks'])
    import pytest
    with pytest.raises(ValueError,match='consumed'):release_bga_allocation(out,a)


def test_mixed_channel_allocation_and_physical_track_handoff():
    from kicad_scene.routing.transaction import route_two_terminal
    from kicad_scene.routing.timing_bundle import _angular
    import pytest
    b,s=fixture()
    b['nets'].append('ORD')
    for j,x in enumerate((4,26)):
        ref=f'O{j}';at=[x,2.8]
        b['parts'].append({'id':ref,'origin':at,'fixed':True,'envelope':{'kind':'rect','bounds':[x-.2,2.6,x+.2,3.]}})
        b['pads'].append({'id':ref+':1','part':ref,'pin':'1','at':at,'net':'ORD','shape':{'kind':'circle','at':at,'diameter':.38},'layers':['F.Cu'],'drill_mm':0,'plated':False})
    c,r=allocate_bga_channels(b,[s],ordinary_pads=['O0:1','O1:1'],layers=['In2.Cu'],bank_limit=1)
    assert r['status']=='accepted' and r['assigned_timing_groups']==1 and r['assigned_ordinary_channels']==2,r
    assert audit(c)['joined_links']==0 and not audit(c)['findings']
    access={p:next(t['id'] for ch in r['allocations'][p]['channels'] for t in ch['tracks'] if t['b']==ch['anchors'][p]) for p in ['O0:1','O1:1']}
    q={'schema':'pcb-route-branch/1','baseline_digest':digest(c),'net':'ORD','terminals':['O0:1','O1:1'],'active_layers':['In2.Cu'],'protected_layers':s['protected_layers'],'protected_nets':['GND'],'width_mm':.1,'grid_mm':.1,'max_length_mm':40.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':0,'max_cells':500000,'region_mm':[.2,.2,29.8,14.8],'connected_access':True,'access_tracks':access,'costs':{'layer_weights':[1.],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
    bad=deepcopy(q);bad['access_tracks']['O0:1']=access['O1:1']
    with pytest.raises(ValueError,match='physically attached'):route_two_terminal(c,bad)
    out,rep=route_two_terminal(c,q)
    assert rep['status']=='accepted',rep
    assert audit(out)['nets']['ORD']['components']==1 and not audit(out)['findings']
    s['baseline_digest']=digest(out);final,rep=route_reserved_channels(out,s,r['allocations']['group'])
    assert rep['status']=='accepted',rep
    assert audit(final)['joined_links']==5 and not audit(final)['findings']
    assert not _angular(final,{'ORD'})['violations']


def test_complete_net_allocation_does_not_reserve_orphan_terminal():
    import pytest
    b,_=fixture();b['nets']+=['ORD','OTHER']
    for n,y in [('ORD',2.8),('OTHER',12.8)]:
        for j,x in enumerate((4,26)):
            ref=f'{n}{j}';at=[x,y]
            b['parts'].append({'id':ref,'origin':at,'fixed':True,'envelope':{'kind':'rect','bounds':[x-.2,y-.2,x+.2,y+.2]}})
            b['pads'].append({'id':ref+':1','part':ref,'pin':'1','at':at,'net':n,'shape':{'kind':'circle','at':at,'diameter':.38},'layers':['F.Cu'],'drill_mm':0,'plated':False})
    # A real inner-layer keepout blocks all dogbone launches at ORD1.
    b['keepouts'].append({'id':'blocked-inner','layers':['In2.Cu','B.Cu'],'shape':{'kind':'rect','bounds':[24,1,28,4.6]}})
    ids=['ORD0:1','ORD1:1','OTHER0:1','OTHER1:1']
    original=deepcopy(b)
    _,legacy=allocate_bga_channels(b,[],ordinary_pads=ids,layers=['In2.Cu'],bank_limit=1)
    assert 'ORD' in legacy['partial_ordinary_nets'],legacy
    c,r=allocate_bga_channels(b,[],ordinary_pads=ids,layers=['In2.Cu'],bank_limit=1,complete_nets=True)
    assert r['status']=='accepted' and r['fully_reserved_ordinary_nets']==['OTHER'],r
    assert r['unreserved_ordinary_nets']==['ORD'] and not r['partial_ordinary_nets']
    assert set(r['allocations'])=={'OTHER0:1','OTHER1:1'} and not audit(c)['findings']
    assert b==original and audit(c)['joined_links']==0
    with pytest.raises(ValueError,match='every ordinary net terminal'):
        allocate_bga_channels(b,[],ordinary_pads=['ORD0:1'],complete_nets=True)


def test_static_trunk_reachability_excludes_layer_with_wall():
    b,s=fixture()
    b['keepouts'].append({'id':'inner-wall','layers':['In2.Cu'],'shape':{'kind':'rect','bounds':[14,0,16,15]}})
    _,old=allocate_bga_channels(b,[s],layers=['In2.Cu'],bank_limit=1)
    assert old['assigned_timing_groups']==1  # both launch banks are legal
    c,r=allocate_bga_channels(b,[s],layers=['In2.Cu','B.Cu'],bank_limit=1,trunk_reachability=True)
    assert r['status']=='accepted' and r['assigned_timing_groups']==1,r
    assert r['static_trunk_rejections']['group']['In2.Cu']>0
    assert r['allocations']['group']['layer']=='B.Cu'
    s['baseline_digest']=digest(c)
    out,rep=route_reserved_channels(c,s,r['allocations']['group'])
    assert rep['status']=='accepted',rep
    assert audit(out)['joined_links']==4 and not audit(out)['findings']
