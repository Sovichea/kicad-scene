import copy, unittest
import numpy as np
from corridor_repair import D, bind, search, gate
from layer_policy import LayerPolicy

class CorridorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.f=bind(D/'corridor.so');cls.p=LayerPolicy.load()

    def run_grid(self,b,v,a,z,allow):
        return search(self.f,b,v,b.shape[2],b.shape[1],a,z,allow,self.p,.5)

    def test_equal_outer_costs(self):
        b=np.zeros((3,20,20),np.uint8);v=np.zeros((20,20),np.uint8)
        a=self.run_grid(b,v,(2,3,0),(17,14,0),1)
        q=self.run_grid(b,v,(2,3,1),(17,14,1),1)
        self.assertAlmostEqual(self.p.score(a),self.p.score(q))
        self.assertEqual([x[:2] for x in a],[x[:2] for x in q])

    def test_detour_and_no_corner_cut(self):
        b=np.zeros((3,30,40),np.uint8);v=np.zeros((30,40),np.uint8)
        b[0,:26,19]=1
        p=self.run_grid(b,v,(3,4,0),(36,4,0),0)
        self.assertIsNotNone(p);self.assertGreaterEqual(max(y for x,y,l in p),26)
        for a,z in zip(p,p[1:]):
            self.assertFalse(b[z[2],z[1],z[0]])
            if a[0]!=z[0] and a[1]!=z[1]:
                self.assertFalse(b[0,a[1],z[0]] or b[0,z[1],a[0]])

    def test_secondary_layer_only_if_permitted(self):
        b=np.zeros((3,20,30),np.uint8);v=np.ones((20,30),np.uint8)
        b[:2,:,14]=1
        self.assertIsNone(self.run_grid(b,v,(3,10,0),(26,10,0),1))
        p=self.run_grid(b,v,(3,10,0),(26,10,0),2)
        self.assertIsNotNone(p);self.assertTrue(any(x[2]==2 for x in p))

    def test_outer_preferred_for_open_grid(self):
        b=np.zeros((3,20,30),np.uint8);v=np.ones((20,30),np.uint8)
        p=self.run_grid(b,v,(3,10,0),(26,10,0),2)
        self.assertEqual({x[2] for x in p},{0})

    def test_blocked_endpoint(self):
        b=np.zeros((3,10,10),np.uint8);v=np.ones((10,10),np.uint8);b[0,7,7]=1
        self.assertIsNone(self.run_grid(b,v,(2,2,0),(7,7,0),2))

    def gate_fixture(self):
        base={'parts':[{'ref':'U1'}],'traces':[{'net':3}],'vias':[]}
        s={k:0 for k in ('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs','native_pad_envelope_clearance_pairs')}
        s.update(movable_courtyard_overlaps=[],fixed_bbox_overlaps=[],non_ground_geometric_links_required=2,non_ground_geometric_links_connected=1,ground={'attached':3,'model_connected_groups':1})
        p={'layers':{l:{'components':1,'removed_floating_islands':0} for l in ('In1.Cu','In2.Cu')},'critical_reference_projection':[{'coverage_fraction':.8}], 'inner2_new_track_void_crossing_by_critical_bottom_centerline_mm':0}
        new=copy.deepcopy(base);new['traces'].append({'net':8});a={'summary':s};b=copy.deepcopy(a);b['summary']['non_ground_geometric_links_connected']=2
        return base,a,p,new,b,copy.deepcopy(p)

    def test_gate_accepts_improvement(self):
        self.assertEqual(gate(*self.gate_fixture(),[8]),[])

    def test_gate_rejects_regressions(self):
        base,a,p,new,b,q=self.gate_fixture();new['traces'][0]['net']=4;b['summary']['new_copper_clearance_pairs']=1;q['layers']['In2.Cu']['components']=2;q['critical_reference_projection'][0]['coverage_fraction']=.7
        e=gate(base,a,p,new,b,q,[8]);self.assertIn('protected traces changed',e);self.assertIn('new geometric findings',e);self.assertIn('In2.Cu plane fragmentation',e);self.assertIn('critical reference projection regressed',e)

if __name__=='__main__':unittest.main()
