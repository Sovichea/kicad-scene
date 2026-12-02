import copy,json,unittest
from pathlib import Path
from geometry_model import audit,digest,validate
from geometry_route import bind,run
from ct200h_adapter import convert
D=Path(__file__).resolve().parent

def rect(x):return {'kind':'rect','bounds':x}
def fixture():
    # Deliberately unrelated layer/net names, translated non-CT board coordinates.
    layers=['upper','lower'];parts=[];pads=[]
    for i,(x,y) in enumerate([(201,303),(209,303)]):
        ref=f'X{i}';parts.append(dict(id=ref,origin=[x,y],fixed=True,sheet_instance='/example',envelope=rect([x-.4,y-.4,x+.4,y+.4])))
        pads.append(dict(id=ref+':pad',part=ref,pin='A',at=[x,y],net='data',shape=rect([x-.3,y-.3,x+.3,y+.3]),drill_mm=0,plated=False,layers=['upper']))
    return dict(schema='pcb-geometry/1',units='mm',source_revision='constructed-test-fixture',outline=rect([200,300,210,306]),layers=layers,nets=['data','other'],rules={'clearance_mm':.15,'hole_clearance_mm':.25,'edge_clearance_mm':.2,'net_clearance_mm':{}},keepouts=[{'id':'barrier','layers':['upper'],'shape':rect([204.8,300,205.2,306])}],parts=parts,pads=pads,tracks=[],vias=[],regions=[])
def intent(b):
    return dict(schema='pcb-route-intent/1',baseline_digest=digest(b),net='data',terminals=['X0:pad','X1:pad'],active_layers=['upper','lower'],protected_layers=[],protected_nets=['other'],width_mm=.2,grid_mm=.1,max_length_mm=20,via_diameter_mm=.5,via_drill_mm=.25,max_vias=2,max_cells=10000,region_mm=[200,300,210,306],costs=dict(layer_weights=[1,1],via=30,secondary_via_extra=12,bend=5,extra_turn=3))
class GeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.kernel=staticmethod(bind(D/'corridor.so'))
    def test_generic_route(self):
        b=fixture();old=digest(b);c,r=run(b,intent(b),self.kernel);self.assertEqual(r['status'],'accepted');self.assertEqual(len(c['vias']),2);self.assertEqual(audit(c)['joined_links'],1);self.assertEqual(audit(c)['findings'],[]);self.assertEqual(digest(b),old);self.assertEqual(c['parts'],b['parts']);self.assertEqual(c['regions'],b['regions'])
    def test_budget_rollback(self):
        b=fixture();i=intent(b);i['max_vias']=0;c,r=run(b,i,self.kernel);self.assertEqual(r['status'],'blocked');self.assertEqual(c,b)
    def test_stale(self):
        b=fixture();i=intent(b);b['rules']['clearance_mm']=.16
        with self.assertRaises(ValueError):run(b,i,self.kernel)
    def test_protected(self):
        b=fixture();i=intent(b);i['protected_nets']=['data'];
        with self.assertRaises(ValueError):run(b,i,self.kernel)
    def test_bad_terminal(self):
        b=fixture();i=intent(b);i['terminals']=['X0:pad','X0:pad'];
        with self.assertRaises(ValueError):run(b,i,self.kernel)
    def test_region_preserved(self):
        b=fixture();b['regions']=[dict(id='fixed-plane',net='other',layer='lower',shape=rect([200,300,210,306]))];c,r=run(b,intent(b),self.kernel);self.assertEqual(r['status'],'blocked');self.assertEqual(c,b)
    def test_arbitrary_layer_count_audit(self):
        b=fixture();b['layers']=['upper','innerA','innerB','lower'];self.assertEqual(audit(b)['required_links'],1)
    def test_cross_net_short(self):
        b=fixture();b['tracks']=[dict(id='bad',net='other',layer='upper',a=[201,303],b=[202,303],width_mm=.2)];self.assertTrue(any(x[0]=='short' for x in audit(b)['findings']))
    def test_invalid_id(self):
        b=fixture();b['pads'][1]['id']=b['pads'][0]['id'];
        with self.assertRaises(ValueError):validate(b)
    def test_invalid_number(self):
        b=fixture();b['pads'][0]['drill_mm']=float('nan');
        with self.assertRaises(ValueError):validate(b)
    def test_layer_specific_keepout(self):
        b=fixture();b['tracks']=[dict(id='t',net='data',layer='lower',a=[204,303],b=[206,303],width_mm=.2)];self.assertFalse(audit(b)['findings']);b['tracks'][0]['layer']='upper';self.assertTrue(audit(b)['findings'])
    def test_ct200h_snapshot(self):
        if not (D/'v10_candidate.json').is_file():self.skipTest('Requires measured V10 candidate from experiment archive')
        b=convert(json.loads((D/'v10_candidate.json').read_text()),json.loads((D/'ct200h_geometry_profile.json').read_text()));r=audit(b);self.assertEqual(r['joined_links'],r['required_links']);self.assertEqual(r['findings'],[]);self.assertEqual(len(r['baseline_pad_findings']),5);self.assertEqual(len(r['fixed_overlap']),1);self.assertEqual(len(b['tracks']),598);self.assertEqual(len(b['vias']),174)
if __name__=='__main__':unittest.main()
