import json, math, unittest
from pathlib import Path
from escape_placement import aligned, pin, pose, simplify, trial, load_fixture
D=Path(__file__).resolve().parent
class EscapeTests(unittest.TestCase):
    def setUp(self):self.parts={p['ref']:p for p in load_fixture(D/'local_fixture.txt')['parts']}
    def test_fixed_anchor(self):
        with self.assertRaises(ValueError):pose(self.parts['U8'],63,84,0)
    def test_pad_alignment(self):
        c=aligned(self.parts['C21'],1,pin(self.parts['U8'],8),64,80.2,1)
        self.assertEqual(pin(c,1)['x'],pin(self.parts['U8'],8)['x'])
    def test_simplify(self):
        self.assertEqual(simplify([[0,0],[1,1],[2,2],[2,3]]),[[0,0],[2,2],[2,3]])
    def test_local_escape(self):
        before=trial(self.parts);self.assertIn('U8.8-C21.1',before['failures'])
        for r,v in {'Y1':(62.6,75.5,0),'C21':(63.98,80.2,1),'C22':(61.4,79.6,1),'C26':(63,78.3,2)}.items():self.parts[r]=pose(self.parts[r],*v)
        after=trial(self.parts);self.assertEqual(after['failures'],[]);self.assertEqual(len(after['escape_sites']),5);self.assertLess(after['alignment_error_mm'],before['alignment_error_mm'])
        self.assertEqual(len({tuple(e['at']) for e in after['escape_sites']}),5)
        self.assertTrue(all(math.dist(a['at'],b['at'])>=.45 for i,a in enumerate(after['escape_sites']) for b in after['escape_sites'][i+1:]))
if __name__=='__main__':unittest.main()
