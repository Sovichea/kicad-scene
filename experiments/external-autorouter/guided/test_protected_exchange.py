import json, tempfile, unittest
from pathlib import Path
from protected_exchange import coverage,merge,prepare
class FixedExchangeTest(unittest.TestCase):
    def track(self,a=(0,0),b=(10,0),w=.5):return {'id':'t','net':'P','layer':'F.Cu','a':a,'b':b,'width_mm':w}
    def test_merged_collinear_path(self):
        self.assertTrue(coverage({'tracks':[self.track()],'vias':[]},{'tracks':[self.track(b=(4,0)),self.track(a=(4,0))],'vias':[]})['passed'])
    def test_width_and_gap_rejected(self):
        for t in ([self.track(w=.2)],[self.track(b=(4,0)),self.track(a=(4.1,0))],[self.track(a=(0,.01),b=(10,.01))]):self.assertFalse(coverage({'tracks':[self.track()],'vias':[]},{'tracks':t,'vias':[]})['passed'])
    def test_merge_restores_exact_objects_and_rejects_duplicates(self):
        with tempfile.TemporaryDirectory() as t:
            a,b,c=(Path(t)/x for x in ['seed','ses','merged'])
            a.write_text('(kicad_pcb (segment (start 0 0) (end 10 0) (width .5) (layer F.Cu) (net P) (uuid t)))');b.write_text('(kicad_pcb)')
            self.assertTrue(merge(a,b,c)['merged_coverage']['passed']);self.assertIn('(uuid t)',c.read_text())
            with self.assertRaises(ValueError):merge(a,c,b)
            b.write_text('(kicad_pcb (segment (start 0 0) (end 4 0) (width .5) (layer F.Cu) (net P) (uuid partial)))')
            with self.assertRaises(ValueError):merge(a,b,c)
if __name__=='__main__':unittest.main()
