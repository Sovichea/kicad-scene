import json
import tempfile
import unittest
from pathlib import Path

from kicad_scene import sch

LIB = """
    (symbol "Test:R"
      (property "Reference" "R" (at 0 0 0) (effects (font (size 1 1))))
      (property "Value" "R" (at 0 0 0) (effects (font (size 1 1))))
      (symbol "R_0_1"
        (rectangle (start -1.016 -2.54) (end 1.016 2.54) (stroke (width 0.254)) (fill (type none))))
      (symbol "R_1_1"
        (pin passive line (at 0 3.81 270) (length 1.27)
          (name "1" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))
        (pin passive line (at 0 -3.81 90) (length 1.27)
          (name "2" (effects (font (size 1 1)))) (number "2" (effects (font (size 1 1)))))))
"""

SHEET = """(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0")
  (uuid "11111111-1111-4111-8111-111111111111") (paper "A4")
  (lib_symbols
{LIB}
  )
  (symbol (lib_id "Test:R") (at 100 100 0) (unit 1) (body_style 1)
    (uuid "22222222-2222-4222-8222-222222222222")
    (property "Reference" "R1" (at 103 98 0) (effects (font (size 1 1)) (justify left)))
    (property "Value" "10k" (at 103 100 0) (effects (font (size 1 1)) (justify left)))
    (property "Footprint" "Resistor_SMD:R_0402_1005Metric" (at 0 0 0) (hide yes) (effects (font (size 1 1)))))
  (wire (pts (xy 100 96.19) (xy 100 90)) (stroke (width 0) (type default))
    (uuid "33333333-3333-4333-8333-333333333333"))
  (wire (pts (xy 120 96.19) (xy 120 90)) (stroke (width 0) (type default))
    (uuid "44444444-4444-4444-8444-444444444444"))
  (label "NET" (at 100 90 0) (effects (font (size 1 1)) (justify left bottom))
    (uuid "55555555-5555-4555-8555-555555555555"))
  (text "A note" (at 50 50 0) (effects (font (size 1 1)) (justify left))
    (uuid "66666666-6666-4666-8666-666666666666"))
  (rectangle (start 40 40) (end 80 60) (stroke (width 0.2) (type dash)) (fill (type none))
    (uuid "77777777-7777-4777-8777-777777777777"))
  (sheet_instances (path "/" (page "1")))
  (embedded_fonts no)
)
""".format(LIB=LIB)


class SchematicTests(unittest.TestCase):
    def load(self):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "root.kicad_sch"
        path.write_text(SHEET, encoding="utf-8")
        scene = sch.load(path)
        directory.cleanup()
        return scene

    def test_drawing_defaults_and_explicit_overrides(self):
        extra = """
          (bus (pts (xy 10 10) (xy 20 10)) (stroke (width 0) (type default)))
          (junction (at 20 10) (diameter 0))
          (wire (pts (xy 10 20) (xy 20 20)) (stroke (width 0.25) (type default)))
          (junction (at 20 20) (diameter 0.7))
        """
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "root.kicad_sch"
            path.write_text(SHEET.replace("(embedded_fonts no)", extra + "(embedded_fonts no)"), encoding="utf-8")
            scene = sch.load(path)
            self.assertAlmostEqual(scene.by_kind("wire")[0].meta["width"], 0.1524)
            self.assertAlmostEqual(scene.by_kind("bus")[0].meta["width"], 0.3048)
            self.assertAlmostEqual(scene.by_kind("junction")[0].meta["radius"], 0.508)
            self.assertAlmostEqual(scene.by_kind("wire")[-1].meta["width"], 0.25)
            self.assertAlmostEqual(scene.by_kind("junction")[-1].meta["radius"], 0.35)
            path.with_suffix(".kicad_pro").write_text(json.dumps({"schematic": {"drawing": {
                "default_wire_thickness": 8, "default_bus_thickness": 16,
                "default_junction_size": 50,
            }}}), encoding="utf-8")
            scene = sch.load(path)
            self.assertAlmostEqual(scene.by_kind("wire")[0].meta["width"], 0.2032)
            self.assertAlmostEqual(scene.by_kind("bus")[0].meta["width"], 0.4064)
            self.assertAlmostEqual(scene.by_kind("junction")[0].meta["radius"], 0.635)
            self.assertAlmostEqual(scene.by_kind("wire")[-1].meta["width"], 0.25)
            self.assertAlmostEqual(scene.by_kind("junction")[-1].meta["radius"], 0.35)

    def test_documents(self):
        scene = self.load()
        self.assertEqual(len(scene.docs), 1)
        self.assertEqual(scene.docs[0].name, "root")
        self.assertEqual(scene.errors, [])

    def test_pin_transform(self):
        scene = self.load()
        pins = {item.pin: item for item in scene.by_kind("pin")}
        self.assertEqual(len(pins), 2)
        self.assertAlmostEqual(pins["1"].meta["endpoint"][0], 100.0, places=6)
        self.assertAlmostEqual(pins["1"].meta["endpoint"][1], 96.19, places=6)
        self.assertAlmostEqual(pins["2"].meta["endpoint"][1], 103.81, places=6)
        self.assertEqual(scene.meta["pin_match_ratio"], 0.5)

    def test_text_and_columns(self):
        scene = self.load()
        texts = [item for item in scene.by_kind("text") if item.meta.get("field") == "Reference"]
        self.assertTrue(texts)
        reference = texts[0]
        self.assertAlmostEqual(reference.box.y0, 97.35, delta=0.05)
        note = [item for item in scene.by_kind("text") if item.text == "A note"][0]
        self.assertAlmostEqual(note.box.height, 1.0, delta=0.2)
        self.assertEqual(note.kind, "text")

    def test_graphics_and_labels(self):
        scene = self.load()
        self.assertEqual(len(scene.by_kind("graphic")), 2)
        label = scene.by_kind("label")[0]
        self.assertEqual(label.text, "NET")
        self.assertLess(label.box.y1, 90.0)


if __name__ == "__main__":
    unittest.main()
