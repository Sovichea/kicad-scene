import copy,json,unittest
from pathlib import Path
from pair_route import optimize,pair_metrics,clean,accept
D=Path(__file__).resolve().parent
class PairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((D/'pair_fixture.json').read_text());cls.cfg=json.loads((D/'pair_intent.json').read_text());cls.c,cls.r=optimize(cls.base,cls.cfg)
    def test_real_local_pair(self):
        self.assertEqual(self.r['status'],'geometric_candidate');a=self.r['after'];self.assertGreaterEqual(a['minimum_trace_edge_gap_mm'],.16);self.assertLessEqual(a['skew_mm'],.1);self.assertGreaterEqual(a['parallel_target_gap_overlap_mm'],2.19)
        self.assertEqual([t for t in self.base['traces'] if t['net'] not in (13,14)],[t for t in self.c['traces'] if t['net'] not in (13,14)])
        self.assertEqual(self.c['parts'],self.base['parts']);self.assertEqual(self.c['vias'],self.base['vias'])
    def test_parallel_measurement(self):
        m=pair_metrics([[(0,0),(2,0)],[(1,.29),(3,.29)]],.13,.16)
        self.assertAlmostEqual(m['parallel_target_gap_overlap_mm'],1);self.assertAlmostEqual(m['minimum_trace_edge_gap_mm'],.16);self.assertAlmostEqual(m['skew_mm'],0)
    def test_clean_collinear(self):
        self.assertEqual(clean([(0,0),(1,1),(2,2),(2,2),(3,2)]),[(0.,0.),(2.,2.),(3.,2.)])
    def test_polygon_obstacle_rollback(self):
        b=copy.deepcopy(self.base);b['power_polygons'].append(dict(net=1,layer='F.Cu',outer=[[81.1,82.5],[83.5,82.5],[83.5,87.5],[81.1,87.5],[81.1,82.5]],holes=[]));old=copy.deepcopy(b);c,r=optimize(b,self.cfg)
        self.assertEqual(r['status'],'blocked_no_legal_pair');self.assertEqual(c,old);self.assertEqual(b,old)
    def test_existing_pair_via_rejected(self):
        b=copy.deepcopy(self.base);b['vias'].append(dict(net=13,at=[82,84],diameter=.45,drill=.2))
        with self.assertRaises(ValueError):optimize(b,self.cfg)
    def test_protected_geometry_regression(self):
        c=copy.deepcopy(self.c);c['power_polygons'].append({'net':1})
        with self.assertRaises(ValueError):accept(self.base,c,{})
if __name__=='__main__':unittest.main()
