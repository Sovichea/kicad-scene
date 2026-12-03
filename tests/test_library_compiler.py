import json
import tempfile
import unittest
from pathlib import Path

from kicad_scene import catalog_package, library

HEADER = '(kicad_symbol_lib (version 20251024) (generator "kicad_symbol_editor") '
BASE = '''(symbol "Base" (pin_names (offset 0.508))
  (property "Reference" "U") (property "Value" "Base")
  (property "Footprint" "Test:Part") (property "Description" "A base part")
  (property "ki_keywords" "test device") (property "ki_fp_filters" "Part* Other*")
  (symbol "Base_0_1" (rectangle (start -1 1) (end 1 -1) (stroke (width 0.1)) (fill (type background))))
  (symbol "Base_1_1" (pin input line (at -2.54 0 0) (length 1.27) (name "IN") (number "1")))
  (symbol "Base_1_2" (pin input inverted (at -2.54 0 0) (length 1.27) (name "IN") (number "1")))
  (symbol "Base_2_1" (pin output line (at 2.54 0 180) (length 1.27) (name "OUT") (number "2"))))'''
ALIAS = '''(symbol "Alias" (extends "Base") (property "Value" "Alias")
  (property "Description" "Derived (with \\"quotes\\")") (property "Footprint" ""))'''
FOOTPRINT = '''(footprint "Part" (version 20260206) (generator "pcbnew") (layer "F.Cu")
  (descr "Custom pad test") (tags "test package")
  (fp_rect (start -1 -1) (end 1 1) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))
  (pad "1" smd custom (at 0 0 90) (size 0.5 0.6) (layers "F.Cu" "F.Mask")
    (options (clearance outline) (anchor rect)) (primitives (gr_poly (pts (xy 0 0) (xy 1 0) (xy 0 1)) (width 0) (fill yes))))
  (pad "2" thru_hole oval (at 2 0) (size 1 2) (drill oval 0.5 0.7) (layers "*.Cu" "*.Mask"))
  (pad "" np_thru_hole circle (at 3 0) (size 1 1) (drill 1) (layers "*.Cu" "*.Mask"))
  (pad "" smd rect (at 0 0) (size 0.2 0.2) (layers "F.Paste"))
  (model "${KICAD10_3DMODEL_DIR}/Test.3dshapes/Part.step" (offset (xyz 0 0 0)) (scale (xyz 1 1 1)) (rotate (xyz 0 0 0))))'''


class CompilerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sym = self.root / 'symbols'
        self.fp = self.root / 'footprints'
        self.sym.mkdir()
        (self.fp / 'Test.pretty').mkdir(parents=True)
        (self.sym / 'Packed.kicad_sym').write_bytes((HEADER + BASE + ALIAS + ')').encode())
        unpacked = self.sym / 'Unpacked.kicad_symdir'
        unpacked.mkdir()
        (unpacked / 'Base.kicad_sym').write_bytes((HEADER + BASE + ')').encode())
        (unpacked / 'Alias.kicad_sym').write_bytes((HEADER + ALIAS + ')').encode())
        (self.fp / 'Test.pretty' / 'Part.kicad_mod').write_bytes(FOOTPRINT.encode())
        self.out = self.root / 'output'

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, **kw):
        result = library.build(self.sym, self.fp, self.out, **kw)
        self.assertEqual(result['status'], 'complete', result)
        return result

    def obj(self, kind, lib, name):
        return json.loads((self.out / 'api/v1' / library.item_path(kind, lib, name)).read_bytes())

    def test_native_pose_and_flag_variants(self):
        old, _ = library.parse('(pin input line (at 1 2 90) (length 1) hide (name "IN") (number "1"))')
        self.assertTrue(library.pin_record(old)["hidden"])
        modern, _ = library.parse('(pin input line (at 1 2 90) (hide no))')
        self.assertFalse(library.flag(modern, "hide"))
        pad, _ = library.parse('(pad "1" smd rect (at 1 2 90 unlocked) (size 1 1) (layers "F.Cu"))')
        self.assertEqual(library.pad_record(pad)["at"], [1, 2, 90])
        with self.assertRaises(library.CatalogError):
            library.pose(["pad", ["at", "1"]])

    def test_packed_unpacked_and_verify(self):
        r = self.build()
        self.assertEqual(r['counts']['symbols'], {'libraries': 2, 'objects': 4})
        self.assertEqual(r['counts']['footprints']['objects'], 1)
        self.assertEqual(library.verify(self.out)['objects'], {'symbols': 4, 'footprints': 1})

    def test_compressed_package_roundtrip_and_integrity(self):
        self.build()
        package = self.root / 'package'
        result = catalog_package.build_package(self.out, package, quality=9, shard_bytes=512, shard_min_bytes=0)
        self.assertEqual(result['counts']['symbols'], 4)
        self.assertEqual(result['counts']['footprints'], 1)
        self.assertEqual(result['compression']['shard_bytes'], 512)
        verified = catalog_package.verify_package(package, self.out)
        self.assertEqual(verified['counts'], {'symbols': 4, 'footprints': 1, 'libraries': 3})
        manifest = json.loads((package / 'manifest.json').read_text(encoding='utf-8'))
        search = json.loads(catalog_package.decompress((package / manifest['search']['path']).read_bytes()))
        self.assertEqual(len(search['records']), 5)
        self.assertEqual(search['fields'], ['id', 'kind', 'description', 'keywords', 'pin_count', 'footprint', 'library', 'locator', 'name'])
        payload = bytearray((package / 'search.json.br').read_bytes())
        payload[0] ^= 0xFF
        (package / 'search.json.br').write_bytes(payload)
        with self.assertRaises(catalog_package.PackageError):
            catalog_package.verify_package(package, self.out)

    def test_inheritance_and_all_units(self):
        self.build()
        base = self.obj('symbols', 'Packed', 'Base')
        alias = self.obj('symbols', 'Unpacked', 'Alias')
        self.assertEqual(alias['geometry']['groups'], base['geometry']['groups'])
        self.assertEqual(alias['metadata']['pin_count'], 2)
        self.assertEqual(alias['metadata']['unit_count'], 2)
        self.assertEqual(alias['metadata']['body_styles'], [1, 2])
        self.assertEqual(alias['metadata']['footprint'], '')
        self.assertEqual(alias['metadata']['keywords'], 'test device')
        self.assertEqual(alias['metadata']['extends'], 'Unpacked:Base')
        self.assertEqual(alias['native']['text'], ALIAS)
        self.assertEqual(base['native']['text'], BASE)

    def test_footprint_and_association(self):
        self.build()
        p = self.obj('footprints', 'Test', 'Part')
        self.assertEqual(p['native']['text'], FOOTPRINT)
        self.assertEqual(p['metadata']['pad_count'], 4)
        self.assertEqual(p['metadata']['electrical_pad_count'], 2)
        self.assertEqual(p['geometry']['pads'][1]['drill'], ['oval', '0.5', '0.7'])
        self.assertEqual(p['geometry']['pads'][0]['geometry_options'][1][0], 'primitives')
        self.assertEqual(p['geometry']['models'][0][0], 'model')
        base = self.obj('symbols', 'Packed', 'Base')
        self.assertEqual(base['metadata']['footprint_scene'], library.item_path('footprints', 'Test', 'Part'))

    def test_repeatability(self):
        self.build(source_version='10.0')
        other = self.root / 'other'
        result = library.build(self.sym, self.fp, other, source_version='10.0')
        self.assertEqual(result['status'], 'complete')
        a = {p.relative_to(self.out): p.read_bytes() for p in self.out.rglob('*.json')}
        b = {p.relative_to(other): p.read_bytes() for p in other.rglob('*.json')}
        self.assertEqual(a, b)
        self.assertNotIn(str(self.root), (self.out / 'api/v1/manifest.json').read_text())

    def test_filter(self):
        self.build(symbol_libraries=['Packed'], footprint_libraries=['Test'])
        m = json.loads((self.out / 'api/v1/manifest.json').read_bytes())
        self.assertEqual(m['scope'], 'filtered')
        self.assertEqual(m['counts']['symbols']['objects'], 2)

    def test_missing_base_fails_closed(self):
        (self.sym / 'Broken.kicad_sym').write_bytes((HEADER + '(symbol "A" (extends "NoBase")))').encode())
        r = library.build(self.sym, self.fp, self.out)
        self.assertEqual(r['status'], 'incomplete')
        self.assertFalse((self.out / 'api/v1/manifest.json').exists())
        self.assertTrue(any('missing base' in e['error'] for e in r['errors']))

    def test_cycle_fails_closed(self):
        (self.sym / 'Cycle.kicad_sym').write_bytes((HEADER + '(symbol "A" (extends "B")) (symbol "B" (extends "A")))').encode())
        r = library.build(self.sym, self.fp, self.out)
        self.assertEqual(r['status'], 'incomplete')
        self.assertTrue(any('cycle' in e['error'] for e in r['errors']))

    def test_duplicate_library_fails_closed(self):
        (self.sym / 'Unpacked.kicad_sym').write_bytes((HEADER + BASE + ')').encode())
        r = library.build(self.sym, self.fp, self.out)
        self.assertEqual(r['status'], 'incomplete')
        self.assertTrue(any('duplicate library' in e['error'] for e in r['errors']))

    def test_tamper(self):
        self.build()
        p = self.out / 'api/v1' / library.item_path('symbols', 'Packed', 'Base')
        p.write_bytes(p.read_bytes() + b' ')
        with self.assertRaisesRegex(library.CatalogError, 'hash/size mismatch'):
            library.verify(self.out)

    def test_output_no_overwrite(self):
        self.build()
        with self.assertRaisesRegex(library.CatalogError, 'already exists'):
            library.build(self.sym, self.fp, self.out)

    def test_parser_and_path_keys(self):
        root, spans = library.parse('\ufeff(root (text "a\\\\b \\"c\\" (d)"))')
        self.assertEqual(root[1][1], 'a\\b "c" (d)')
        self.assertEqual(len(spans), 1)
        with self.assertRaises(library.CatalogError):
            library.parse('(root (text "unterminated))')
        names = ['index', 'INDEX', 'CON', 'a/b', 'a:b', 'a?b', 'Ω', 'a b']
        self.assertEqual(len({library.key(n).casefold() for n in names}), len(names))
        for n in names:
            self.assertRegex(library.key(n), r'^x-[A-Za-z0-9_.+-]+--[a-f0-9]{16}$')

    def test_output_inside_input_refused(self):
        with self.assertRaisesRegex(library.CatalogError, 'separate from source'):
            library.build(self.sym, self.fp, self.sym / 'out')


if __name__ == '__main__':
    unittest.main()
