"""Fast regression checks; native exchange control is documented in README.md."""
import unittest
from benchmark import strip_routes, exchange_board, immutable_diff, metrics
from kicad_scene.sexpr import parse


class ExchangeTests(unittest.TestCase):
    def test_strip_preserves_escaped_strings_and_zone_outline(self):
        src = r'''(kicad_pcb (footprint "A(\"x)" (at 1 2))
        (segment (start 1 2) (end 4 6) (width 0.102) (layer F.Cu) (net X))
        (via (at 4 6) (size 0.4064) (drill 0.2032) (layers F.Cu B.Cu) (net X))
        (zone (net X) (layer In1.Cu) (polygon (pts (xy 1 2)))
        (filled_polygon (layer In1.Cu) (pts (xy 1 2)))))'''
        out = strip_routes(src)
        self.assertEqual(immutable_diff(parse(src), parse(out)), {'removed': {}, 'added': {}})
        self.assertEqual(metrics(parse(out))['segments'], 0)
        self.assertEqual(metrics(parse(out))['via_count'], 0)
        self.assertEqual(metrics(parse(src))['straight_track_length_mm'], 5)

    def test_only_fully_permissive_rule_area_removed(self):
        z = '''(zone (name BGA_ESCAPE) (uuid test) (keepout (tracks allowed)
            (vias allowed) (pads allowed) (copperpour allowed) (footprints allowed))
            (placement (enabled no)) (polygon (pts (xy 1 2))))'''
        restrictive = z.replace('(tracks allowed)', '(tracks not_allowed)')
        placed = z.replace('(enabled no)', '(enabled yes)')
        board = '(kicad_pcb ' + z + restrictive + placed + ')'
        out, removed = exchange_board(board)
        self.assertEqual(removed, [{'name':'BGA_ESCAPE','uuid':'test'}])
        self.assertEqual(len(parse(out)), 3)
        self.assertIn(restrictive, out)
        self.assertIn(placed, out)

    def test_moved_component_is_detected(self):
        a = parse('(kicad_pcb (footprint A (at 1 2)))')
        b = parse('(kicad_pcb (footprint A (at 2 2)))')
        self.assertEqual(immutable_diff(a, b), {'removed':{'footprint':1},'added':{'footprint':1}})


if __name__ == '__main__':
    unittest.main()
