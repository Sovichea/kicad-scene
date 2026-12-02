import json,unittest
from pathlib import Path
from shapely.geometry import Point,box,LineString
from shapely.ops import unary_union
from power_regions import envelope,expand_regions,vertex_count,bad_edges
from power_shape import mesh,geom,accept
from test_power_shape import pad,line,CFG
D=Path(__file__).resolve().parent
class RegionTests(unittest.TestCase):
    def test_circumscribed_obstacle(self):
        for g in [Point(60,60).buffer(.225),box(59,60,60,61),LineString([(60,60),(61,60.4)]).buffer(.1)]:
            h=envelope(g,.2)
            self.assertTrue(h.buffer(1e-8).covers(g.buffer(.2)))
            self.assertFalse(bad_edges(h))
    def test_narrow_pad_and_region_clearance(self):
        c=dict(parts=[pad('S',60,60,1,.2,.2),pad('L',65,60,1,.5,.5),pad('N',60,60.6,2,1,.5)],traces=[line([60,60],[65,60],.13)],vias=[])
        i=dict(net=1,source=['S','1'],pins={'L':['1']},cases={'test':{'L':200}})
        _,f=mesh(c,CFG,i,.025);p,d=expand_regions(c,CFG,{1:f});self.assertTrue(p)
        g=unary_union([geom(x) for x in p]);self.assertGreaterEqual(g.distance(box(59.5,60.35,60.5,60.85)),.15-1e-6)
        self.assertGreater(g.area,.13*5);self.assertFalse(bad_edges(g))
    def test_actual_candidate(self):
        b=json.loads((D/'v5_candidate.json').read_text());c=json.loads((D/'candidate.json').read_text());r=json.loads((D/'power_report.json').read_text());a=json.loads((D/'audit.json').read_text())
        accept(b,c,r,a);self.assertEqual({p['net'] for p in c['power_polygons']},{1,7})
        self.assertEqual(sum(len(bad_edges(geom(x))) for x in c['power_polygons']),0)
        self.assertEqual(sum(vertex_count(geom(x)) for x in c['power_polygons']),r['outline_vertices'])
if __name__=='__main__':unittest.main()
