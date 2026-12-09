"""Acceptance and negative controls on the F3 evidence; no new routing backend."""
import json,os,tempfile,unittest
from pathlib import Path
from verify_group import audit
class Group(unittest.TestCase):
 def setUp(self):
  self.w=Path(os.environ['F3_RUN']);self.base=Path(os.environ['F3_BASELINE']);self.base_report=Path(os.environ['F3_BASELINE_DRC']);self.plan=self.w/'evidence/plan.json';self.report=self.w/'evidence/candidate-drc.json'
 def gate(self,plan=None,report=None,layer='In2.Cu',root=None):
  return audit(self.base,self.w/'seed/radio.kicad_pcb',(root or self.w/'candidate')/'radio.kicad_pcb',plan or self.plan,self.base_report,report or self.report,layer=layer,preserve_other_fills=True)
 def test_accepted(self):
  r=self.gate();self.assertTrue(r['gate_passed']);self.assertTrue(r['fill_gate_passed'])
 def test_wrong_layer_rejected(self):self.assertFalse(self.gate(layer='B.Cu')['gate_passed'])
 def test_open_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'drc.json';r=json.loads(self.report.read_text());r['unconnected_items']=[{'type':'unconnected_items'}];p.write_text(json.dumps(r));self.assertFalse(self.gate(report=p)['gate_passed'])
 def test_dangling_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'drc.json';r=json.loads(self.report.read_text());r['violations'].append({'type':'track_dangling','severity':'warning','items':[{'uuid':'new-dangling'}]});p.write_text(json.dumps(r));self.assertFalse(self.gate(report=p)['gate_passed'])
 def test_wrong_guide_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'plan.json';r=json.loads(self.plan.read_text());r['authored_guides'][0]['width_mm']=.16;p.write_text(json.dumps(r));self.assertFalse(self.gate(plan=p)['gate_passed'])
if __name__=='__main__':unittest.main()
