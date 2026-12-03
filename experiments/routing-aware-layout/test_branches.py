import unittest
from test_geometry_v11 import fixture,intent,rect
from geometry_model import audit,digest
from geometry_route import bind,run,D
class BranchTests(unittest.TestCase):
 def test_preserve_prior_branch(self):
    b=fixture();b['keepouts']=[]
    b['parts'].append(dict(id='X2',origin=[209,305],fixed=True,sheet_instance='/example',envelope=rect([208.6,304.6,209.4,305.4])))
    b['pads'].append(dict(id='X2:pad',part='X2',pin='A',at=[209,305],net='data',shape=rect([208.7,304.7,209.3,305.3]),drill_mm=0,plated=False,layers=['upper']))
    i=intent(b);i['schema']='pcb-route-branch/1';k=bind(D/'corridor.so')
    a,r=run(b,i,k);self.assertEqual(r['status'],'accepted');self.assertEqual(audit(a)['joined_links'],1)
    j={**i,'baseline_digest':digest(a),'terminals':['X1:pad','X2:pad']}
    c,r=run(a,j,k);self.assertEqual(r['status'],'accepted');self.assertEqual(audit(c)['joined_links'],2);self.assertEqual(c['tracks'][:len(a['tracks'])],a['tracks'])
 def test_strict_pad_edge(self):
    b=fixture();b['rules']['strict_pad_checks']=True;b['pads'][0]['shape']=rect([199.9,302.7,201.3,303.3]);self.assertTrue(any(x[0]=='edge_or_keepout' for x in audit(b)['findings']))
 def test_plane_cutouts(self):
    from route_board import build_plane
    from geometry_model import shape
    from shapely.geometry import Point
    b=fixture();b['rules']['strict_pad_checks']=True
    b['pads'][0].update(net=None,drill_mm=.4,plated=False)
    build_plane(b,'other','upper')
    self.assertTrue(b['regions'])
    for r in b['regions']:
        self.assertFalse(shape(r['shape']).intersects(shape(b['keepouts'][0]['shape'])))
        self.assertGreaterEqual(shape(r['shape']).distance(Point(201,303).buffer(.2)),.25)
    self.assertFalse(audit(b)['findings'])
 def test_nonplated_hole_clearance(self):
    b=fixture();b['keepouts']=[];b['rules']['strict_pad_checks']=True
    b['pads'][0].update(net=None,drill_mm=.4,plated=False)
    b['tracks']=[dict(id='near',net='other',layer='lower',a=[201.3,303],b=[202,303],width_mm=.1)]
    self.assertTrue(any(x[0]=='hole_copper' for x in audit(b)['findings']))
if __name__=='__main__':unittest.main()
