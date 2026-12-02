"""V10 contract, preservation and measured-candidate regression tests."""
import copy,json,unittest
from pathlib import Path
from unittest.mock import patch
from refine_routes import validate,improves,metrics,gate,run
from negotiation import digest,audit
from layer_policy import LayerPolicy
D=Path(__file__).resolve().parent
class RefinementTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base=json.loads((D/'v9_candidate.json').read_text())
        cls.cfg=json.loads((D/'refinement_intent.json').read_text())
        cls.c=json.loads((D/'v10_candidate.json').read_text())
        cls.report=json.loads((D/'refinement_report.json').read_text())
        cls.before=json.loads((D/'v9_audit.json').read_text())
        cls.after=json.loads((D/'v10_audit.json').read_text())
        cls.n=cls.base['nets'].index('/ESP32-H2 and BLE/JTAG_STRAP')
    def test_valid_intent(self):
        self.assertTrue(validate(self.base,self.cfg))
    def test_stale_baseline(self):
        c=copy.deepcopy(self.base);c['traces'].pop()
        with self.assertRaisesRegex(ValueError,'stale'):validate(c,self.cfg)
    def test_protected_net(self):
        c=copy.deepcopy(self.cfg);c['protected_nets'].append(next(iter(c['nets'])))
        with self.assertRaisesRegex(ValueError,'protected'):validate(self.base,c)
    def test_trial_budget(self):
        c=copy.deepcopy(self.cfg);c['max_trials']=23
        with self.assertRaisesRegex(ValueError,'budget'):validate(self.base,c)
    def test_terminal_mismatch(self):
        c=copy.deepcopy(self.cfg);next(iter(c['nets'].values()))['terminals'][0]=['U9','bogus']
        with self.assertRaisesRegex(ValueError,'terminal identity'):validate(self.base,c)
    def test_tradeoff_not_silent(self):
        old=dict(length_mm=10,vias=3,bends=4,cost=100)
        self.assertTrue(improves(old,dict(length_mm=9,vias=3,bends=4,cost=99)))
        for change in (dict(length_mm=10.01),dict(vias=4),dict(bends=5),dict(cost=100)):
            self.assertFalse(improves(old,{**old,'cost':99,**change}))
    def test_all_blocked_rolls_back(self):
        with patch('refine_routes.reroute',return_value=None),patch('refine_routes.audit',return_value=self.before),patch('refine_routes.bind',return_value=None):
            c,a,r=run(self.base,self.cfg)
        self.assertEqual(c,self.base);self.assertTrue(all(t['status']=='unchanged' for t in r['trials']));self.assertEqual(r['baseline_digest'],r['candidate_digest'])
    def test_preservation_and_regression(self):
        gate(self.base,self.c,self.n,self.before,self.after)
        c=copy.deepcopy(self.c);next(t for t in c['traces'] if t['net']==1)['width']+=.01
        with self.assertRaisesRegex(ValueError,'foreign copper'):gate(self.base,c,self.n,self.before,self.after)
        a=copy.deepcopy(self.after);a['summary']['new_copper_clearance_pairs']=1
        with self.assertRaisesRegex(ValueError,'geometry violation'):gate(self.base,self.c,self.n,self.before,a)
    def test_measured_result(self):
        r=self.report;self.assertEqual(r['baseline_digest'],digest(self.base));self.assertEqual(r['candidate_digest'],digest(self.c));self.assertEqual(r['intent_digest'],digest(self.cfg))
        self.assertEqual(sum(len(t['trials']) for t in r['trials']),24)
        self.assertEqual([t['net'] for t in r['trials'] if t['status']=='accepted'],['/ESP32-H2 and BLE/JTAG_STRAP'])
        self.assertAlmostEqual(r['baseline']['route_length_mm']-r['final']['route_length_mm'],.10,places=3)
        p=LayerPolicy(self.cfg['layer_policy']);self.assertTrue(improves(metrics(self.base,self.n,p,.05),metrics(self.c,self.n,p,.05)))
        self.assertEqual(self.after['summary']['non_ground_geometric_links_connected'],134)
        self.assertEqual(self.after['summary']['ground']['attached'],103)
if __name__=='__main__':unittest.main()
