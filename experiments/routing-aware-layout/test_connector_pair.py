import copy,json,unittest
from pathlib import Path
from connector_pair import run
from usb_chain import report
D=Path(__file__).resolve().parent
class ConnectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((D/'v7_candidate.json').read_text());cls.cfg=json.loads((D/'connector_intent.json').read_text());cls.c,cls.r=run(cls.base,cls.cfg)
    def test_actual_trunk(self):
        a=self.r['after'];self.assertGreaterEqual(a['parallel_target_gap_overlap_mm'],.99);self.assertGreaterEqual(a['minimum_trace_edge_gap_mm'],.16);self.assertLessEqual(a['skew_mm'],.1);self.assertEqual(a['right_angle_bends'],0)
    def test_protection(self):
        for k in ('parts','power_polygons','plane_fills','vias'):self.assertEqual(self.base[k],self.c[k])
        self.assertEqual([t for t in self.base['traces'] if t['net'] not in (27,28)],[t for t in self.c['traces'] if t['net'] not in (27,28)])
        for m,n in zip(self.cfg['members'],(28,27)):
            removed=[{tuple(a),tuple(b)} for a,b in zip(m['old_trunk'],m['old_trunk'][1:])]
            for t in self.base['traces']:
                if t['net']==n and {tuple(t['a']),tuple(t['b'])} not in removed:self.assertIn(t,self.c['traces'])
    def test_both_connector_orientations(self):
        a,b=report(self.base),report(self.c)
        for side in ('A','B'):
            for lane in ('+','-'):self.assertEqual(len(b[side]['lanes'][lane]['sections']),3);self.assertEqual(a[side]['lanes'][lane]['layer_transitions'],b[side]['lanes'][lane]['layer_transitions'])
            self.assertLess(abs(b[side]['signed_planar_mismatch_mm']-a[side]['signed_planar_mismatch_mm']),.001)
    def test_mismatched_trunk_rejected(self):
        q=copy.deepcopy(self.cfg);q['members'][0]['old_trunk'][0][0]+=1
        with self.assertRaises(ValueError):run(self.base,q)
    def test_unreachable_target_rolls_back(self):
        q=copy.deepcopy(self.cfg);q['min_parallel_mm']=8;old=copy.deepcopy(self.base);c,r=run(self.base,q);self.assertTrue(r['status'].startswith('blocked'));self.assertEqual(old,c);self.assertEqual(old,self.base)
if __name__=='__main__':unittest.main()
