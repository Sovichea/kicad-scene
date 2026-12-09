import copy, math, pytest
from trace_path_audit import audit
from access_probe import intent_for
from kicad_scene.pdn.intent import normalize_intent


def sample():
    layers=['F.Cu','In1.Cu','In2.Cu','In3.Cu','In4.Cu','B.Cu']
    def pad(r,p,n,x,y,l):return {'part':r,'pin':p,'net':n,'at':[x,y],'layers':[l]}
    def t(i,n,a,b,l):return {'id':i,'net':n,'layer':l,'a':a,'b':b,'width_mm':.102}
    def v(i,n,x,y):return {'id':i,'net':n,'at':[x,y],'layers':layers}
    return {'layers':layers,'pads':[pad('U1','C17','+3V3',3,0,'F.Cu'),pad('U1','E11','+3V3',3,2,'F.Cu'),pad('U1','C13','GND',3,1,'F.Cu'),pad('C16','1','+3V3',0,0,'B.Cu'),pad('C16','2','GND',0,1,'B.Cu'),pad('C19','1','+3V3',0,2,'B.Cu'),pad('C19','2','GND',1,1,'B.Cu')],
        'vias':[v('vp1','+3V3',2,0),v('vp2','+3V3',2,2),v('vg','GND',2,1)],
        'tracks':[t('p1','+3V3',[0,0],[2,0],'B.Cu'),t('p2','+3V3',[0,2],[2,2],'B.Cu'),t('g1','GND',[0,1],[2,1],'B.Cu'),t('e1','+3V3',[2,0],[3,0],'F.Cu'),t('e2','+3V3',[2,2],[3,2],'F.Cu'),t('eg','GND',[2,1],[3,1],'F.Cu')]}


def test_shared_return_and_midsegment_terminal():
    a=audit(sample(),('C16','C19'))
    assert a['paths']['C16']['GND']['u1_ball']=='C13'
    assert a['paths']['C16']['GND']['track_length_mm']==3
    assert a['paths']['C19']['GND']['track_length_mm']==2
    assert a['shared_objects']==[{'refs':['C16','C19'],'net':'GND','via_ids':['vg'],'track_ids':['eg','g1']}]


def test_missing_explicit_path_not_open():
    g=sample();g['vias']=[v for v in g['vias'] if v['id']!='vg']
    a=audit(g,('C16','C19'))
    assert 'planes excluded' in a['paths']['C16']['GND']['status']
    assert 'open' not in a['paths']['C16']['GND']['status']
    assert not a['shared_objects']


def test_no_wrong_net_via():
    g=sample();next(v for v in g['vias'] if v['id']=='vg')['net']='+3V3'
    a=audit(g,('C16','C19'))
    assert 'status' in a['paths']['C16']['GND']


def test_reordering_does_not_change_report():
    g=sample();a=audit(g,('C16','C19'))
    for k in ('pads','tracks','vias'):g[k].reverse()
    assert a==audit(g,('C16','C19'))


def test_assumptions_are_explicit_and_provisional():
    layers=sample()['layers'];i=intent_for(layers,.125);norm=normalize_intent(i)
    assert norm['stackup']['copper_thickness_mm']==dict.fromkeys(layers,.035)
    assert norm['stackup']['layer_z_mm']['B.Cu']==1.6
    rail=norm['scenarios'][0]['rails'][0]
    assert len(rail['sources'])==2
    assert {s['ground_pin'] for s in rail['sources']}=={'C13'}
    assert all(t['status']=='provisional' for t in rail['sources']+rail['loads'])
    assert all('synthetic' in t['provenance'] for t in rail['loads'])
