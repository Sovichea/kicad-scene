"""Regression tests for the CT200h hierarchy-aware planning prototype."""
import copy, json, math, unittest
from pathlib import Path
from shapely.geometry import box
from group_plan import membership, validate_intent, plan, report
from block_route import schedule
from restore_baseline import restore
D=Path(__file__).resolve().parent

class GroupPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.parts=restore();cls.h=json.loads((D/'hierarchy.json').read_text());cls.c=json.loads((D/'group_intent.json').read_text());cls.out,cls.moves=plan(cls.parts,cls.h,cls.c)
    def test_native_instance_membership(self):
        owners,names=membership(self.h,self.parts)
        self.assertEqual(len(names),6);self.assertEqual(len(owners),93)
        self.assertEqual(sum(v=='board-only' for v in owners.values()),2)
        self.assertEqual(owners['R20'],owners['U9']);self.assertNotEqual(owners['R20'],owners['U8'])
    def test_unmapped_footprint_rejected(self):
        with self.assertRaises(ValueError):membership(self.h,self.parts[:-1])
    def test_duplicate_reference_rejected(self):
        h=copy.deepcopy(self.h);h['sheets'][0]['refs']+=' R20'
        with self.assertRaises(ValueError):membership(h,self.parts)
    def test_locked_anchor_and_cross_group_intent_rejected(self):
        for ref in ('U9','U8'):
            c=copy.deepcopy(self.c);c['groups']['ESP32-H2 and BLE']['flexible'].append(ref)
            with self.assertRaises(ValueError):validate_intent(self.parts,self.h,c)
    def test_group_cohesion_and_fanout(self):
        after=report(self.out,self.h,self.c);g=self.c['groups']['ESP32-H2 and BLE'];self.assertEqual(after['ESP32-H2 and BLE']['flexible_distance_outside_mm'],0)
        for p in self.out:
            if p['ref'] in g['flexible']:
                self.assertTrue(box(*g['region']).covers(box(*p['world_box'])))
                self.assertFalse(any(box(*p['world_box']).intersects(box(*r)) for r in g['fanout_keepclear']))
        self.assertEqual({m['ref'] for m in self.moves},set(g['flexible']))
    def test_fixed_and_protected_geometry(self):
        moved={m['ref'] for m in self.moves}
        for a,b in zip(self.parts,self.out):
            if a['ref'] not in moved:self.assertEqual(a,{k:v for k,v in b.items() if k!='sheet_instance'})
        self.assertEqual(sum(p['fixed'] for p in self.out),8)
    def test_schedule_local_before_cross(self):
        owners,names=membership(self.h,self.out);priority={names[n]:g['priority'] for n,g in self.c['groups'].items()};npads={}
        for p in self.out:
            for a in p['world_pads']:
                if not 0<a['net']<56 or a['net']==39 or a['shape'] in ('p','n','b'):continue
                q={**a,'ref':p['ref']};npads.setdefault(a['net'],{})[(p['ref'],a['x'],a['y'])]=q
        npads={n:list(p.values()) for n,p in npads.items()};local,cross=schedule(npads,owners,priority,[5,6,52]);self.assertEqual([priority[g] for g,_ in local],sorted(priority.values()))
        self.assertEqual(sum(len(links) for _,links in local)+len(cross),sum(len(p)-1 for p in npads.values()))
        self.assertEqual((sum(len(links) for _,links in local),len(cross)),(112,22))
        for g,links in local:
            for n,a,b in links:self.assertEqual((owners[a['ref']],owners[b['ref']]),(g,g));self.assertEqual((a['net'],b['net']),(n,n))
        for n,a,b in cross:self.assertNotEqual(owners[a['ref']],owners[b['ref']]);self.assertEqual((a['net'],b['net']),(n,n))

if __name__=='__main__':unittest.main()
