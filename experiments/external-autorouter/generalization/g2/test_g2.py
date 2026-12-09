import unittest,tempfile,copy
from pathlib import Path
from plan_placement import audit,boxes
from resolve_placement import resolve
from verify_partial import verify,grouped_opens

class PlacementTests(unittest.TestCase):
 def setUp(self):
  self.g={'A':{'at':[2,2,0],'locked':True,'bbox':[-1,-1,1,1]},'B':{'at':[20,20,0],'locked':False,'bbox':[-1,-.5,1,.5]}}
 def test_legal(self):self.assertFalse(audit(self.g,{'B':[6,6,0]},[0,0,10,10]))
 def test_overlap(self):self.assertEqual(audit(self.g,{'B':[2,2,0]},[0,0,10,10]),[['overlap','A','B']])
 def test_edge(self):self.assertIn(['edge','B'],audit(self.g,{'B':[.5,5,0]},[0,0,10,10]))
 def test_rotated_bounds(self):self.assertAlmostEqual(boxes(self.g,{'B':[6,6,90]})['B'][0],5.5)
 def test_locked_inventory(self):
  with self.assertRaises(ValueError):audit(self.g,{'A':[3,3,0],'B':[6,6,0]},[0,0,10,10])
 def test_resolve(self):
  plan={'B':[2,2,0]};one=resolve(self.g,plan,[0,0,10,10]);self.assertEqual(one,resolve(self.g,plan,[0,0,10,10]));self.assertFalse(audit(self.g,one,[0,0,10,10],.24999))
 def test_impossible(self):
  with self.assertRaises(ValueError):resolve(self.g,{'B':[2,2,0]},[1,1,3,3],radius=1)

TRACK='(segment (start 1 1) (end 2 1) (width 0.2) (layer "F.Cu") (net "N") (uuid "a"))'
SET='(general (thickness 1.6))'
PLAN={'tracks':[{'net':'N','layer':'F.Cu','width':.2,'points':[[1,1],[2,1]]}]}
def opens(net):return {'items':[{'description':f'Pad 1 [{net}] of A'},{'description':f'Pad 1 [{net}] of B'}]}
def drc(*nets):return {'unconnected_items':[opens(n) for n in nets],'violations':[],'schematic_parity':[],'ignored_checks':[]}
class PartialTests(unittest.TestCase):
 def case(self,track=TRACK,setting=SET,final=None,changed=False):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);a=root/'a';b=root/'b';a.mkdir();b.mkdir();s=a/'pcb';d=b/'pcb';s.write_text(f'(kicad_pcb {SET})');d.write_text(f'(kicad_pcb {setting} {track})');(a/'sch').write_text('approved');(b/'sch').write_text('changed' if changed else 'approved')
   return verify(s,d,drc('N','OTHER'),drc('OTHER') if final is None else final,PLAN,['N'])
 def test_accept(self):self.assertTrue(self.case()['partial_pass']);self.assertFalse(self.case()['final_acceptance'])
 def test_wrong_net(self):self.assertFalse(self.case(track=TRACK.replace('(net "N")','(net "X")'))['partial_pass'])
 def test_wrong_width(self):self.assertFalse(self.case(track=TRACK.replace('width 0.2','width 0.3'))['partial_pass'])
 def test_selected_open(self):self.assertFalse(self.case(final=drc('N','OTHER'))['partial_pass'])
 def test_regression_open(self):self.assertFalse(self.case(final=drc('OTHER','OTHER'))['partial_pass'])
 def test_settings(self):self.assertFalse(self.case(setting='(general (thickness 1.2))')['partial_pass'])
 def test_changed_schematic(self):self.assertFalse(self.case(changed=True)['partial_pass'])
if __name__=='__main__':unittest.main()
