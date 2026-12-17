import tempfile
import unittest
from pathlib import Path

from kicad_scene import pcb

BOARD = """(kicad_pcb (version 20240108) (generator "pcbnew") (generator_version "10.0")
  (general (thickness 1.6)) (paper "A4")
  (net 0 "")
  (footprint "Test:R" (layer "F.Cu") (uuid "11111111-1111-4111-8111-111111111111")
    (at 10 10 90)
    (property "Reference" "R1" (at 0 0 0) (layer "F.SilkS")
      (uuid "22222222-2222-4222-8222-222222222222")
      (effects (font (size 1 1) (thickness 0.15))))
    (property "Value" "10k" (at 0 2 0) (layer "F.Fab") (hide yes)
      (uuid "33333333-3333-4333-8333-333333333333")
      (effects (font (size 1 1) (thickness 0.15))))
    (fp_rect (start -1.5 -1) (end 1.5 1) (stroke (width 0.12) (type solid))
      (fill no) (layer "F.CrtYd") (uuid "44444444-4444-4444-8444-444444444444"))
    (fp_line (start -1 -1) (end 1 -1) (stroke (width 0.12) (type solid))
      (layer "F.SilkS") (uuid "55555555-5555-4555-8555-555555555555"))
    (pad "1" smd rect (at -1 0 90) (size 1 1) (layers "F.Cu" "F.Mask")
      (net 0 "") (pintype "passive") (uuid "66666666-6666-4666-8666-666666666666"))
    (pad "2" smd rect (at 1 0 90) (size 1 1) (layers "F.Cu" "F.Mask")
      (net 0 "") (pintype "passive") (uuid "77777777-7777-4777-8777-777777777777"))
  )
  (gr_rect (start 0 0) (end 20 20) (stroke (width 0.05) (type solid))
    (fill no) (layer "Edge.Cuts") (uuid "88888888-8888-4888-8888-888888888888"))
  (gr_text "MARK" (at 5 5 0) (layer "Dwgs.User") (uuid "99999999-9999-4999-8999-999999999999")
    (effects (font (size 1 1) (thickness 0.13))))
)
"""


class BoardTests(unittest.TestCase):
    def load(self):
        directory = tempfile.TemporaryDirectory()
        path = Path(directory.name) / "test.kicad_pcb"
        path.write_text(BOARD, encoding="utf-8")
        scene = pcb.load(path)
        directory.cleanup()
        return scene

    def test_counts(self):
        scene = self.load()
        self.assertEqual(scene.errors, [])
        doc = scene.docs[0]
        counts = {}
        for item in doc.items:
            counts[item.kind] = counts.get(item.kind, 0) + 1
        self.assertEqual(counts["footprint"], 1)
        self.assertEqual(counts["pad"], 2)
        self.assertEqual(counts["silk"], 1)
        self.assertEqual(counts["courtyard"], 1)
        self.assertEqual(counts["edge"], 1)
        self.assertEqual(counts["text"], 3)

    def test_pad_transform(self):
        scene = self.load()
        pads = {item.pin: item for item in scene.by_kind("pad")}
        self.assertAlmostEqual(pads["1"].meta["center"][0], 10.0, places=6)
        self.assertAlmostEqual(pads["1"].meta["center"][1], 11.0, places=6)
        self.assertAlmostEqual(pads["2"].meta["center"][1], 9.0, places=6)

    def test_outline(self):
        scene = self.load()
        self.assertEqual(scene.docs[0].meta["size"], [20.05, 20.05])

    def test_text_box(self):
        scene = self.load()
        reference = [item for item in scene.by_kind("text") if item.meta.get("field") == "Reference"][0]
        self.assertFalse(reference.hidden)
        self.assertAlmostEqual(reference.box.center[0], 10.0, delta=0.05)
        self.assertAlmostEqual(reference.box.center[1], 10.0, delta=0.05)
        self.assertAlmostEqual(reference.box.height, 1.15, places=3)

    def test_board_silk_graphic_kind(self):
        scene = pcb.load(Path(__file__).parent / "fixtures" / "suggest" / "suggest.kicad_pcb")
        silk = [item for item in scene.by_kind("silk") if item.uid == "dddddddd-dddd-4ddd-8ddd-dddddddddddd"]
        self.assertEqual(len(silk), 1)

    def test_text_above_silk(self):
        scene = self.load()
        mark = [item for item in scene.by_kind("text") if item.text == "MARK"][0]
        self.assertLess(mark.box.y0, 5.0)


if __name__ == "__main__":
    unittest.main()


def test_legacy_footprint_text_identity_without_renaming():
    from kicad_scene import sexpr
    legacy = sexpr.parse('(footprint example (fp_text reference PWR1) (fp_text value K3-1270L-F1))')
    assert pcb._property(legacy, "Reference") == "PWR1"
    assert pcb._property(legacy, "Value") == "K3-1270L-F1"
    assert pcb._property(legacy, "User") == ""


def test_modern_footprint_identity_wins_and_legacy_ambiguity_fails_closed():
    from kicad_scene import sexpr
    both = sexpr.parse('(footprint example (property Reference R12) (fp_text reference R1))')
    duplicate = sexpr.parse('(footprint example (fp_text reference R1) (fp_text reference R2))')
    assert pcb._property(both, "Reference") == "R12"
    assert pcb._property(duplicate, "Reference") == ""
