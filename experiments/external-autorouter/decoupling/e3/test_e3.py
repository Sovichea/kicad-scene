import copy,json,math
from pathlib import Path
import pytest
from kicad_scene.pdn import load_board
from native_contacts import audit,build_fixture,SIGMA,THICKNESS

ROOT=Path(__file__).resolve().parent
@pytest.fixture(scope='module')
def coupon():
    b,*_=load_board(ROOT/'coupon.kicad_pcb',refill=False)
    n=json.loads((ROOT/'coupon-native.json').read_text());return b,n

def solve(coupon,net,refs,refinement=1,**kw):
    b,n=coupon
    return build_fixture(n,b,net,refs,[t['id'] for t in n['tracks'] if t['net']==net],[v['id'] for v in n['vias'] if v['net']==net],refinement,**kw)

def test_native_inventory(coupon):
    a=audit(*coupon);assert (a['pads'],a['tracks'],a['vias'])==(6,5,1)
    assert a['max_hausdorff_mm']<.001 and not a['partial_flashes']

@pytest.mark.parametrize('mode',[{}, {'grid_mm':1e-6},{'local_origin':True}])
def test_strip(coupon,mode):
    r=solve(coupon,'STRIP',[('P1','1'),('P2','1')],**mode)
    assert r['status']=='connected';assert r['resistance_mohm']==pytest.approx(1000*4/(SIGMA*(THICKNESS/1000)*.102),rel=1e-7)
    assert all(v['length_mm']==pytest.approx(.102,abs=1e-6) for v in r['contacts'].values())

@pytest.mark.parametrize('mode',[{}, {'grid_mm':1e-6},{'local_origin':True}])
def test_gap(coupon,mode):
    r=solve(coupon,'GAP',[('P5','1'),('P6','1')],**mode)
    assert r['status']=='disconnected'

def test_via_contacts(coupon):
    r=solve(coupon,'BARREL',[('P3','1'),('P4','1')],2)
    assert r['status']=='connected' and len(r['contacts'])==4
    assert r['barrels'][0]['resistance_mohm']==pytest.approx(1.5391695666,rel=1e-8)
    assert all(v['length_mm']==pytest.approx(math.pi*.2032,rel=.001) for k,v in r['contacts'].items() if not k.startswith('pad:'))
    assert r['resistance_mohm']>r['barrels'][0]['resistance_mohm']

def test_wrong_net_rejected(coupon):
    b,n=coupon
    with pytest.raises(ValueError,match='unsupported terminal'):build_fixture(n,b,'STRIP',[('P1','1'),('P4','1')],[],[],0)

def test_unflashed_via_rejected(coupon):
    b,n=coupon;n=copy.deepcopy(n);n['vias'][0]['flashed']=['F.Cu']
    with pytest.raises(ValueError,match='fixture selection mismatch'):solve((b,n),'BARREL',[('P3','1'),('P4','1')])

def test_inventory_mismatch_rejected(coupon):
    b,n=coupon;n=copy.deepcopy(n);n['vias'][0]['drill_mm']+=.01
    with pytest.raises(ValueError,match='via mismatch'):audit(b,n)

def test_missing_pad_overlap_rejected(coupon):
    b,n=coupon;n=copy.deepcopy(n);p=next(p for p in n['pads'] if p['ref']=='P1')
    for poly in p['polygons']['F.Cu']:
        poly['outer']=[[x,y+.3] for x,y in poly['outer']]
    with pytest.raises(ValueError,match='no positive area'):solve((b,n),'STRIP',[('P1','1'),('P2','1')])
