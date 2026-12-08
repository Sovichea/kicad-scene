from copy import deepcopy
import pytest
from test_bga_layers import fixture
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.bga_layers import route_allocated_bga_bundle
from kicad_scene.routing.geometry import audit,digest


def test_joint_bank_proposal_and_consumption():
    b,s=fixture();original=deepcopy(b)
    members=[m for p in s['timing']['pairs'] for m in p['group']['members']]
    req={'id':'group','banks':[[m[k] for m in members] for k in ('from','to')]}
    c,r=allocate_bga_sites(b,[req]);assert r['status']=='accepted' and r['assigned_pads']==8
    assert b==original and not audit(c)['findings'] and audit(c)['joined_links']==0
    s['baseline_digest']=digest(c);out,report=route_allocated_bga_bundle(c,s,['In2.Cu'],r['allocations']['group'])
    assert report['status']=='accepted',report
    assert audit(out)['joined_links']==4 and not audit(out)['findings']
    # A failed trunk cannot erase or modify the reservation.
    out,report=route_allocated_bga_bundle(c,s,['F.Cu'],r['allocations']['group'])
    assert out==c and report['status']=='blocked'


def test_competing_sites_and_atomic_banks():
    b,s=fixture();members=[m for p in s['timing']['pairs'] for m in p['group']['members']]
    # Adjacent banks on each side have common interstitial sites. Allocate
    # both simultaneously; a via must never be shared between different pads.
    req=[{'id':str(i),'banks':[[m[k] for m in members[2*i:2*i+2]] for k in ('from','to')]} for i in range(2)]
    c,r=allocate_bga_sites(b,req);assert r['status']=='accepted' and r['assigned_pads']==8 and r['conflicts']>0
    assert len({tuple(v['at']) for v in c['vias']})==8 and not audit(c)['findings']
    req[0]['region']={'kind':'rect','bounds':[1,1,5,3]}
    c,r=allocate_bga_sites(b,req);assert r['assigned_pads']==4 and r['unassigned']['0']=='no_legal_candidate'
    assert not any(v['net'] in ('D0','D1') for v in c['vias'])
    with pytest.raises(ValueError,match='pad requested twice'):allocate_bga_sites(b,[req[0],{**req[0],'id':'duplicate'}])


def test_exclude_complete_site_assignment_without_excluding_its_components():
    b,s=fixture();members=[m for p in s['timing']['pairs'] for m in p['group']['members']]
    req=[{'id':str(i),'banks':[[m[k] for m in members[2*i:2*i+2]] for k in ('from','to')]} for i in range(2)]
    c,r=allocate_bga_sites(b,req);assert r['assigned_requests']==2
    forbidden={k:v['shifts'] for k,v in r['allocations'].items()}
    c2,r2=allocate_bga_sites(b,req,excluded_assignments=[forbidden]);assert r2['assigned_requests']==2 and r2['excluded_assignments']==1
    assert {k:v['shifts'] for k,v in r2['allocations'].items()}!=forbidden
    assert not audit(c2)['findings']
    with pytest.raises(ValueError,match='complete excluded assignment'):allocate_bga_sites(b,req,excluded_assignments=[{'0':forbidden['0']}])
