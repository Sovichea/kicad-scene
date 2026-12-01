import tempfile
import unittest
from pathlib import Path

from kicad_scene import libfp, libsym, rules_lib
from kicad_scene.part import check

SYMBOL = """(kicad_symbol_lib (version 20251024) (generator "kicad_symbol_editor") (generator_version "10.0")
  (symbol "Test:U"
    (pin_names (offset 0.8))
    (property "Reference" "U" (at 0 0 0) (effects (font (size 1 1))))
    (property "Value" "TEST" (at 0 0 0) (effects (font (size 1 1))))
    (property "Footprint" "Test:U" (at 0 0 0) (hide yes) (effects (font (size 1 1))))
    (property "Datasheet" "" (at 0 0 0) (hide yes) (effects (font (size 1 1))))
    (property "Description" "" (at 0 0 0) (hide yes) (effects (font (size 1 1))))
    (symbol "U_0_1"
      (rectangle (start -5.08 5.08) (end 5.08 -5.08) (stroke (width 0.254)) (fill (type background))))
    (symbol "U_1_1"
      (pin power_in line (at 0 7.62 270) (length 2.54)
        (name "GND" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))
      (pin input line (at -7.62 0 0) (length 2.54)
        (name "IN" (effects (font (size 1 1)))) (number "2" (effects (font (size 1 1))))))
  )
)
"""

FOOTPRINT = """(footprint "Test:U" (version 20240108) (generator "pcbnew") (generator_version "10.0")
  (layer "F.Cu")
  (property "Reference" "REF**" (at 0 -3 0) (layer "F.SilkS")
    (effects (font (size 1 1) (thickness 0.15))))
  (fp_rect (start -3 -2) (end 3 2) (stroke (width 0.05) (type solid))
    (fill no) (layer "F.CrtYd"))
  (pad "1" smd rect (at 0 1.5) (size 1 1) (layers "F.Cu" "F.Mask"))
  (pad "2" smd rect (at 0 -1.5) (size 1 1) (layers "F.Cu" "F.Mask"))
)
"""


class LibraryTests(unittest.TestCase):
    def workspace(self):
        directory = tempfile.TemporaryDirectory()
        root = Path(directory.name)
        (root / "test.kicad_sym").write_text(SYMBOL, encoding="utf-8")
        (root / "test.pretty").mkdir()
        (root / "test.pretty" / "U.kicad_mod").write_text(FOOTPRINT, encoding="utf-8")
        return directory, root

    def test_symbol_load(self):
        directory, root = self.workspace()
        scene = libsym.load(root / "test.kicad_sym")
        directory.cleanup()
        self.assertEqual(len(scene.errors), 0)
        self.assertEqual(len(scene.by_kind("symbol")), 1)
        pins = scene.by_kind("pin")
        self.assertEqual(len(pins), 2)
        self.assertAlmostEqual(pins[0].meta["endpoint"][0], 0.0)
        self.assertAlmostEqual(pins[0].meta["endpoint"][1], -7.62)
        self.assertEqual(len(scene.by_kind("pin_name")), 2)

    def test_symbol_rules(self):
        directory, root = self.workspace()
        scene = libsym.load(root / "test.kicad_sym")
        directory.cleanup()
        rules_lib.lint(scene)
        rules = {finding.rule for finding in scene.findings}
        self.assertIn("SYM-FIELD-STACK", rules)
        self.assertNotIn("SYM-FOOTPRINT-MISSING", rules)

    def test_footprint_load(self):
        directory, root = self.workspace()
        scene = libfp.load(root / "test.pretty")
        directory.cleanup()
        self.assertEqual(len(scene.errors), 0)
        self.assertEqual(len(scene.by_kind("footprint")), 1)
        self.assertEqual(len(scene.by_kind("pad")), 2)
        rules_lib.lint(scene)
        self.assertFalse([finding for finding in scene.findings if finding.rule == "FP-COURTYARD-MISSING"])

    def test_parity(self):
        directory, root = self.workspace()
        symbols = libsym.load(root / "test.kicad_sym")
        footprints = libfp.load(root / "test.pretty")
        result = check(symbols, "Test:U", footprints, "Test:U")
        directory.cleanup()
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(result.symbol_pins, ["1", "2"])
        self.assertEqual(result.footprint_pads, ["1", "2"])


if __name__ == "__main__":
    unittest.main()
