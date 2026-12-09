import json,tempfile,unittest
from pathlib import Path
from strip_nc_dsn import normalize
from quality import load,summarize

class ReferenceAdapterTests(unittest.TestCase):
    def test_nc_filter_preserves_raw_pin_token_spelling(self):
        src='''(pcb test
  (parser (string_quote "))
  (placement (component SW (place SW2 1 2 front 0)))
  (network
    (net SIG (pins SW2-1@1 U1-2))
    (net "unconnected-(U1-Pad1)" (pins U1-1))
    (class kicad_default SIG "unconnected-(U1-Pad1)" (rule (width 102) (clearance 102)))
  )
  (wiring
  )
)
'''
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); a,b,c=[root/x for x in ['input.dsn','output.dsn','ledger.json']];a.write_text(src);normalize(a,b,c);s=b.read_text()
            self.assertIn('(net SIG (pins SW2-1@1 U1-2))',s)
            self.assertNotIn('unconnected-(',s)
            self.assertEqual(s[:s.index('  (network\n')],src[:src.index('  (network\n')])
            self.assertEqual(json.loads(c.read_text())['preserved_non_nc_nets'],1)
    def test_nc_filter_rejects_multi_pad_net(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); a,b,c=[root/x for x in ['input.dsn','output.dsn','ledger.json']];a.write_text('(pcb test\n  (network\n (net "unconnected-(X)" (pins U1-1 U2-1))\n)\n  (wiring\n)\n)')
            with self.assertRaises(AssertionError):normalize(a,b,c)
            self.assertFalse(b.exists())
    def test_quality_counts_bends_not_collinear_fragments(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t); g,r=root/'geometry.json',root/'drc.json'
            g.write_text(json.dumps({'pads':[{'net':'SIG','at':[0,0]},{'net':'SIG','at':[2,1]},{'net':'OPEN','at':[0,2]},{'net':'OPEN','at':[2,2]}], 'tracks':[{'net':'SIG','layer':'F.Cu','a':[0,0],'b':[1,0]},{'net':'SIG','layer':'F.Cu','a':[1,0],'b':[2,0]},{'net':'SIG','layer':'F.Cu','a':[2,0],'b':[2,1]},{'net':'OPEN','layer':'F.Cu','a':[0,2],'b':[1,2]}], 'vias':[]}));r.write_text(json.dumps({'unconnected_items':[{'items':[{'description':'Pad [OPEN]'}]}]}))
            d=load(g,r); self.assertEqual(set(d),{'SIG'});self.assertEqual(d['SIG']['length_mm'],3);self.assertEqual(d['SIG']['bends_degree2'],1);self.assertEqual(d['SIG']['collinear_degree2'],1);self.assertEqual(summarize(list(d.values()))['nets'],1)
if __name__=='__main__':unittest.main()
