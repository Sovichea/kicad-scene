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
