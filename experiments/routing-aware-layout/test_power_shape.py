import unittest,json,math
from pathlib import Path
from power_shape import mesh,rho,geom,copper,expand,BOARD
from shapely.ops import unary_union
D=Path(__file__).resolve().parent
CFG=json.loads((D/'power_intent.json').read_text())
def pad(ref,x,y,net,w=.1,h=1):return dict(ref=ref,world_pads=[dict(pin='1',x=x,y=y,w=w,h=h,net=net,drill=0,shape='r')])
def line(a,b,w=1,net=1):return dict(net=net,layer='F.Cu',a=a,b=b,width=w)
class PowerTests(unittest.TestCase):
    def test_uniform_strip(self):
        c=dict(parts=[pad('S',60,60,1),pad('L',70,60,1)],traces=[],vias=[],power_polygons=[dict(net=1,layer='F.Cu',outer=[[60,59.5],[70,59.5],[70,60.5],[60,60.5]],holes=[])])
        i=dict(net=1,source=['S','1'],pins={'L':['1']},cases={'test':{'L':100}})
        m,_=mesh(c,CFG,i,.025);r=m['cases']['test'];expected=rho(CFG)*9.9/.035*.1*1000
        self.assertAlmostEqual(r['worst_load_drop_mv'],expected,delta=expected*.04)
        self.assertAlmostEqual(r['source_current_ma'],100,places=4)
    def test_branch_and_superposition(self):
        c=dict(parts=[pad('S',60,60,1),pad('A',70,60,1),pad('B',65,65,1)],traces=[line([60,60],[70,60]),line([65,60],[65,65])],vias=[])
        i=dict(net=1,source=['S','1'],pins={'A':['1'],'B':['1']},cases={'a':{'A':100,'B':0},'b':{'A':0,'B':100},'both':{'A':100,'B':100}})
        m,_=mesh(c,CFG,i,.05);r=m['cases'];self.assertAlmostEqual(r['both']['load_drop_mv']['A.1'],r['a']['load_drop_mv']['A.1']+r['b']['load_drop_mv']['A.1'],places=7);self.assertGreater(r['both']['load_drop_mv']['A.1'],r['a']['load_drop_mv']['A.1']);self.assertAlmostEqual(r['both']['source_current_ma'],200,places=4)
    def test_taper_obstacle(self):
        c=dict(parts=[pad('S',60,60,1,.3,.3),pad('L',65,60,1,.5,.5),pad('N',60,60.6,2,1,.5)],traces=[line([60,60],[65,60],.2)],vias=[])
        i=dict(net=1,source=['S','1'],pins={'L':['1']},cases={'test':{'L':200}});_,field=mesh(c,CFG,i,.025);p,d=expand(c,CFG,{1:field});self.assertTrue(p);self.assertGreater(d[0]['max_local_width_mm'],d[0]['min_local_width_mm']);g=unary_union([geom(z) for z in p]);out,_,_=copper(c);self.assertGreaterEqual(g.distance(out[2,'F.Cu'][0]),.15-1e-6);self.assertTrue(BOARD.covers(g))
    def test_disconnected_load_rejected(self):
        c=dict(parts=[pad('S',60,60,1),pad('L',70,60,1)],traces=[line([60,60],[61,60])],vias=[]);i=dict(net=1,source=['S','1'],pins={'L':['1']},cases={'test':{'L':100}})
        with self.assertRaisesRegex(ValueError,'disconnected'):mesh(c,CFG,i,.05)
    def test_actual_candidate(self):
        b=json.loads((D/'v5_candidate.json').read_text());c=json.loads((D/'candidate.json').read_text());r=json.loads((D/'power_report.json').read_text());a=json.loads((D/'audit.json').read_text())['summary']
        for k in ('parts','traces','vias','plane_fills','unrouted'):self.assertEqual(b[k],c[k])
        self.assertEqual({p['net'] for p in c['power_polygons']},{1,7})
        for k in ('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs'):self.assertEqual(a[k],0)
        self.assertEqual(a['non_ground_geometric_links_connected'],134);self.assertEqual(a['ground']['attached'],103)
        for n in r['before']:
            for case in r['before'][n][-1]['cases']:
                self.assertLess(r['after'][n][-1]['cases'][case]['worst_load_drop_mv'],r['before'][n][-1]['cases'][case]['worst_load_drop_mv'])
                for p in ('before','after'):
                    for m in r[p][n]:
                        z=m['cases'][case];self.assertEqual(m['disconnected_cells'],0);self.assertAlmostEqual(z['source_current_ma'],sum(z['loads_ma'].values()),places=3);self.assertLess(z['max_kcl_residual_a'],1e-7)
if __name__=='__main__':unittest.main()
