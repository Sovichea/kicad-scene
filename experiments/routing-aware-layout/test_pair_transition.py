import copy,json,unittest
from pathlib import Path
from shapely.geometry import Polygon,LineString,Point
from pair_transition import search,options
from shapely.prepared import prep
D=Path(__file__).resolve().parent

def fixture():
    # Constructed positive-control board in the CT200h coordinate system.
    # A top-only obstacle forces the experiment onto the other outer layer.
    parts=[]
    for ref,n,x,y in [('P0',1,74,83.5),('N0',2,74,82.5),('P1',1,80,83.5),('N1',2,80,82.5)]:
        parts.append(dict(ref=ref,world_pads=[dict(pin='1',x=x,y=y,w=.3,h=.3,net=n,shape='r',drill=0)]))
    c=dict(nets=['','P','N','BLOCK'],parts=parts,traces=[],vias=[],power_polygons=[dict(net=3,layer='F.Cu',outer=[[76,81],[78,81],[78,85],[76,85],[76,81]],holes=[])])
    cfg=dict(members=[dict(net='P',start=['P0','1'],end=['P1','1']),dict(net='N',start=['N0','1'],end=['N1','1'])],width_mm=.13,gap_mm=.16,via_diameter_mm=.45,via_drill_mm=.2,via_gap_mm_assumed=.25,search_box_mm=[73,81,81,85],via_bank_boxes_mm=[[75,82.4,75,83.6],[79,82.4,79,83.6]],via_step_mm=.2,via_center_spacings_mm=[.8,1.0],bank_x_staggers_mm=[[0],[0]],max_fanout_distance_mm=2.6,bank_candidate_limit=4,min_parallel_mm=1.5,max_skew_mm_assumed=.25,max_pair_trials=200,max_corridors=400,lane_signs=[1,-1])
    return c,cfg
class TransitionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.base,cls.cfg=fixture();cls.c,cls.r=search(cls.base,cls.cfg)
    def test_positive_control(self):
        r=self.r;self.assertEqual(r['status'],'geometric_candidate');self.assertEqual(len(self.c['vias']),4);self.assertGreaterEqual(r['bottom_metrics']['parallel_target_gap_overlap_mm'],1.5);self.assertLessEqual(r['skew_mm'],.25);self.assertTrue(all(g>=.25-1e-8 for g in r['via_edge_gaps_mm']))
        self.assertEqual(self.c['parts'],self.base['parts']);self.assertEqual(self.c['power_polygons'],self.base['power_polygons'])
    def test_pair_clearance(self):
        for layer in ('F.Cu','B.Cu'):
            a=[LineString([t['a'],t['b']]).buffer(t['width']/2) for t in self.c['traces'] if t['layer']==layer and t['net']==1]
            b=[LineString([t['a'],t['b']]).buffer(t['width']/2) for t in self.c['traces'] if t['layer']==layer and t['net']==2]
            self.assertGreaterEqual(min(p.distance(q) for p in a for q in b),.16-1e-6)
    def test_blocked_rollback(self):
        b=copy.deepcopy(self.base);b['power_polygons'].append(dict(net=3,layer='B.Cu',outer=[[74.7,81],[75.3,81],[75.3,85],[74.7,85],[74.7,81]],holes=[]));saved=copy.deepcopy(b);c,r=search(b,self.cfg);self.assertTrue(r['status'].startswith('blocked'));self.assertEqual(c,saved);self.assertEqual(b,saved)
    def test_invalid_order(self):
        cfg=copy.deepcopy(self.cfg);cfg['lane_signs']=[1,1]
        with self.assertRaises(ValueError):search(self.base,cfg)
    def test_branch_rejected(self):
        b=copy.deepcopy(self.base);p=copy.deepcopy(b['parts'][0]);p['ref']='P2';b['parts'].append(p)
        with self.assertRaises(ValueError):search(b,self.cfg)
if __name__=='__main__':unittest.main()
