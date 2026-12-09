"""Actual-board acceptance and deliberately corrupted report negative controls."""
import json,os,tempfile,unittest
from pathlib import Path
from verify_group import audit
class Group(unittest.TestCase):
 def setUp(self):
  self.w=Path(os.environ['F2_RUN']);self.base=Path(os.environ['F2_BASELINE']);self.base_report=Path(os.environ['F2_BASELINE_DRC']);self.plan=self.w/'evidence/plan.json';self.report=self.w/'evidence/candidate-drc.json'
 def run_gate(self,plan=None,report=None):return audit(self.base,self.w/'seed/radio.kicad_pcb',self.w/'candidate/radio.kicad_pcb',plan or self.plan,self.base_report,report or self.report)
 def test_accepted(self):self.assertTrue(self.run_gate()['gate_passed'])
 def test_open_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'drc.json';r=json.loads(self.report.read_text());r['unconnected_items']=[{'type':'unconnected_items'}];p.write_text(json.dumps(r));self.assertFalse(self.run_gate(report=p)['gate_passed'])
 def test_wrong_guide_rejected(self):
  with tempfile.TemporaryDirectory() as d:
   p=Path(d)/'plan.json';r=json.loads(self.plan.read_text());r['authored_guides'][0]['width_mm']=.16;p.write_text(json.dumps(r));self.assertFalse(self.run_gate(plan=p)['gate_passed'])
if __name__=='__main__':unittest.main()
