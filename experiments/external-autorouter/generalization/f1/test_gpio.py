"""Focused tests for the experiment's scoped exchange and via mapping."""
import json,tempfile,unittest
from pathlib import Path
from kicad_scene.sexpr import parse_file,value
from protected_exchange import prepare,items
from scope_gpio import scope

class GpioExchangeTest(unittest.TestCase):
    def test_conventional_second_via_size(self):
        with tempfile.TemporaryDirectory() as d:
            a,b,board,out=(Path(d)/x for x in ('blank.dsn','seed.dsn','seed.kicad_pcb','fixed.dsn'))
            a.write_text('(pcb test\n  (wiring\n  )\n)\n')
            b.write_text('(pcb test\n  (wiring\n    (via "Via[0-3]_500:200_um" 1000 -2000 (net P) (type route))\n  )\n)\n')
            board.write_text('(kicad_pcb (via (at 1 2) (size .5) (drill .2) (layers F.Cu B.Cu) (net P) (uuid v)))')
            with self.assertRaises(ValueError):prepare(a,b,board,out)
            mapping={'Via[0-3]_500:200_um':(.5,.2,['F.Cu','B.Cu'])}
            report=prepare(a,b,board,out,via_padstacks=mapping)
            self.assertTrue(report['native_to_dsn']['passed'] and report['dsn_to_native']['passed'])
            self.assertIn('(type fix)',out.read_text())
            with self.assertRaises(ValueError):prepare(a,b,board,out,via_padstacks={'Via[0-3]_500:200_um':(.5,.25,['F.Cu','B.Cu'])})
    def test_scope_preserves_native_and_filters_repairs(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d); (p/'seed').mkdir();seed=p/'seed'/'test.kicad_pcb';raw=p/'raw.kicad_pcb';plan=p/'plan.json';dest=p/'out';ledger=p/'scope.json'
            def segment(net,uid,y):return f'(segment (start 0 {y}) (end 10 {y}) (width .15) (layer F.Cu) (net {net}) (uuid {uid}))'
            fixed=segment('P','protected',0);selected=segment('GPIO','new',1);extra=segment('P','unexpected',2)
            seed.write_text(f'(kicad_pcb {fixed})');raw.write_text(f'(kicad_pcb {selected} {extra})');plan.write_text(json.dumps({'selected_nets':['GPIO']}))
            (seed.parent/'test.kicad_pro').write_text('immutable')
            report=scope(seed,raw,plan,dest,ledger)
            self.assertEqual(report['retained_objects'],1);self.assertEqual(report['discarded_objects'][0]['id'],'unexpected')
            self.assertEqual({value(n,'uuid') for n in items(parse_file(dest/seed.name))},{'protected','new'})
            self.assertEqual((dest/'test.kicad_pro').read_text(),'immutable')
if __name__=='__main__':unittest.main()
