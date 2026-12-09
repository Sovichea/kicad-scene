import tempfile, unittest
from pathlib import Path
from audit_inventory import audit

ANCHOR='(footprint "Lib:Anchor" (locked yes) (at 0 0) (property "Reference" "J1") (pad "1" smd rect (net "N")))'
PART='(footprint "Lib:Part" (at 20 0) (property "Reference" "R1") (pad "1" smd rect (net "N")))'
NET='(export (components (comp (ref "J1")) (comp (ref "R1"))) (nets (net (name "N") (node (ref "J1") (pin "1")) (node (ref "R1") (pin "1")))))'
class InventoryAuditTests(unittest.TestCase):
 def run_case(self,anchor=ANCHOR,part=PART,setting='(general (thickness 1.6))',change=False):
  with tempfile.TemporaryDirectory() as t:
   root=Path(t);a=root/'a';b=root/'b';a.mkdir();b.mkdir();s=a/'board.kicad_pcb';d=b/s.name;n=root/'source.net'
   s.write_text('(kicad_pcb (general (thickness 1.6)) '+ANCHOR+')');d.write_text('(kicad_pcb '+setting+' '+anchor+' '+part+')');n.write_text(NET);(a/'schematic.kicad_sch').write_text('approved');(b/'schematic.kicad_sch').write_text('modified' if change else 'approved')
   return audit(s,d,n)
 def test_pass(self): self.assertTrue(self.run_case()['pass'])
 def test_anchor_changed(self): self.assertFalse(self.run_case(anchor=ANCHOR.replace('(at 0 0)','(at 1 0)'))['pass'])
 def test_wrong_net(self): self.assertFalse(self.run_case(part=PART.replace('(net "N")','(net "X")'))['pass'])
 def test_missing_component(self): self.assertFalse(self.run_case(part='')['pass'])
 def test_changed_settings(self): self.assertFalse(self.run_case(setting='(general (thickness 1.2))')['pass'])
 def test_changed_schematic(self): self.assertFalse(self.run_case(change=True)['pass'])
if __name__=='__main__':unittest.main()
