import unittest

from kicad_scene.font import layout_text, metrics, text_advance


class MetricsTests(unittest.TestCase):
    def test_table_loaded(self):
        table = metrics()
        self.assertGreater(len(table["normal"]["glyphs"]), 90)
        self.assertGreater(len(table["bold"]["glyphs"]), 90)
        self.assertIn("Ω", table["normal"]["glyphs"])
        self.assertIn("µ", table["normal"]["glyphs"])
        self.assertAlmostEqual(table["normal"]["line_pitch"], 1.6099, places=3)

    def test_advance(self):
        self.assertAlmostEqual(text_advance("H", 1.0), 1.0476, places=4)
        self.assertAlmostEqual(text_advance("I", 1.0), 0.4762, places=4)
        self.assertGreater(text_advance("WW", 1.0), text_advance("II", 1.0))


class LayoutTests(unittest.TestCase):
    def test_known_h_box(self):
        # Measured from KiCad: H at 1 mm, 0.12 mm stroke, V centre, left.
        box = layout_text(
            "H",
            (10.0, 10.0),
            1.0,
            horizontal="left",
            vertical="center",
            thickness=0.12,
        )
        self.assertAlmostEqual(box.box.x0, 10.2570, places=3)
        self.assertAlmostEqual(box.box.y0, 9.3964, places=3)
        self.assertAlmostEqual(box.box.x1, 10.9484, places=3)
        self.assertAlmostEqual(box.box.y1, 10.5164, places=3)

    def test_top_justified(self):
        box = layout_text("A", (10.0, 10.0), 1.0, horizontal="left", vertical="top", thickness=0.12)
        self.assertAlmostEqual(box.box.y0, 9.9814, places=3)

    def test_two_lines(self):
        one = layout_text("A", (10.0, 10.0), 1.0, horizontal="left", vertical="top", thickness=0.12)
        two = layout_text("A\nB", (10.0, 10.0), 1.0, horizontal="left", vertical="top", thickness=0.12)
        self.assertAlmostEqual(two.box.height - one.box.height, 1.6099, places=3)

    def test_rotation_90(self):
        box = layout_text("ABC", (10.0, 10.0), 1.0, angle=90, horizontal="left", vertical="center")
        self.assertLess(box.box.y1, 10.0 + 1.0)
        self.assertGreater(box.box.x1, 10.0)

    def test_center_justify(self):
        left = layout_text("ABC", (10.0, 10.0), 1.0, horizontal="left", vertical="center")
        center = layout_text("ABC", (10.0, 10.0), 1.0, horizontal="center", vertical="center")
        shift = (center.box.x0 + center.box.x1) / 2 - (left.box.x0 + left.box.x1) / 2
        self.assertAlmostEqual(shift, -text_advance("ABC", 1.0) / 2, places=3)


if __name__ == "__main__":
    unittest.main()
