"""Regression tests for V9 negotiation, including measured CT200h input."""
import copy,json,unittest
from unittest.mock import patch
from pathlib import Path
from negotiation import validate, select_spur, apply_moves, gate, run, digest
D=Path(__file__).resolve().parent
class NegotiationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((D/'v8_candidate.json').read_text());cls.cfg=json.loads((D/'negotiation_intent.json').read_text());cls.c=json.loads((D/'v9_candidate.json').read_text());cls.a=json.loads((D/'v9_audit.json').read_text());cls.r=json.loads((D/'negotiation_report.json').read_text())
    def test_exact_spur_selection(self):
        validate(self.base,self.cfg);self.assertEqual(len(select_spur(self.base,self.cfg['spur'])),4)
    def test_stale_baseline(self):
        b=copy.deepcopy(self.base);b['traces'].pop()
        with self.assertRaisesRegex(ValueError,'stale baseline'):validate(b,self.cfg)
    def test_unauthorized_ripup(self):
        cfg=copy.deepcopy(self.cfg);cfg['trials'][0]['ripup_nets']=['+3V3_AON']
        with self.assertRaisesRegex(ValueError,'unauthorized'):validate(self.base,cfg)
    def test_locked_anchor(self):
        c=copy.deepcopy(self.base);cfg=copy.deepcopy(self.cfg);f=next(p for p in c['parts'] if p['ref']=='U9');cfg['mobility']['U9']={'state':'flexible'}
        with self.assertRaisesRegex(ValueError,'protected'):apply_moves(c,self.base,{'moves':[{'ref':'U9','origin':f['origin'],'turn':0}],'ripup_nets':[]},cfg)
        self.assertEqual(c,self.base)
    def test_incomplete_incident_nets(self):
        c=copy.deepcopy(self.base);cfg=copy.deepcopy(self.cfg);f=next(p for p in c['parts'] if p['ref']=='R24');cfg['mobility']['R24']=dict(state='flexible',sheet_instance=f['sheet_instance'],max_displacement_mm=2,region_mm=[79.5,78.5,99.5,95])
        with self.assertRaisesRegex(ValueError,'incident net'):apply_moves(c,self.base,{'moves':[dict(ref='R24',origin=[80.5,83.2],turn=0)],'ripup_nets':[]},cfg)
    def test_legal_move_only_as_trial(self):
        c=copy.deepcopy(self.base);cfg=copy.deepcopy(self.cfg);f=next(p for p in c['parts'] if p['ref']=='R24');cfg['mobility']['R24']=dict(state='flexible',sheet_instance=f['sheet_instance'],max_displacement_mm=1,region_mm=[79.5,78.5,99.5,95])
        trial={'moves':[dict(ref='R24',origin=[80.6,83.2],turn=0)],'ripup_nets':['/ESP32-H2 and BLE/USB_D-']}
        self.assertEqual(apply_moves(c,self.base,trial,cfg),{'R24'});self.assertEqual(next(p for p in c['parts'] if p['ref']=='R24')['origin'],[80.6,83.2]);self.assertEqual(next(p for p in self.base['parts'] if p['ref']=='R24')['origin'],[80.3,83.2])
    def test_blocked_rolls_back(self):
        cfg=copy.deepcopy(self.cfg);cfg['trials']=cfg['trials'][:1];b=copy.deepcopy(self.base)
        with patch('negotiation.search',return_value=(b,{'status':'blocked_test'})),patch('negotiation.audit',return_value=self.a):
            c,a,r=run(b,cfg)
        self.assertEqual(r['status'],'rolled_back');self.assertEqual(c,self.base);self.assertEqual(b,self.base)
    def test_audit_and_preservation(self):
        trial=self.cfg['trials'][1];self.assertTrue(gate(self.base,self.c,self.cfg,trial,self.a,self.a));self.assertEqual(self.base['parts'],self.c['parts']);self.assertEqual(self.base['power_polygons'],self.c['power_polygons'])
        c=copy.deepcopy(self.c);next(t for t in c['traces'] if t['net']==1)['width']+=.01
        with self.assertRaisesRegex(ValueError,'foreign copper'):gate(self.base,c,self.cfg,trial,self.a,self.a)
    def test_measured_improvement(self):
        self.assertEqual(self.r['status'],'accepted');self.assertEqual(self.r['selected'],'spur_and_irq');self.assertEqual(self.r['trials'][0]['status'],'rejected');u=self.r['trials'][1]['usb'];self.assertLess(max(abs(x['signed_planar_mismatch_mm']) for x in u.values()),1.2)
        self.assertTrue(all(v['layer_transitions']==2 for o in u.values() for v in o['lanes'].values()))
if __name__=='__main__':unittest.main()
