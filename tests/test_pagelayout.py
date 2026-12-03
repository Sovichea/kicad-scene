import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from kicad_scene import cli, pagelayout
from kicad_scene.scene import Document, Scene, load_scene_json


class PageLayoutTests(unittest.TestCase):
    def test_stored_defaults_reserve_frame_and_title_block(self):
        expected = {
            "A4": ([10.0, 10.0, 287.0, 200.0], [12.0, 12.0, 285.0, 198.0], [177.0, 166.0, 285.0, 198.0]),
            "A3": ([10.0, 10.0, 410.0, 287.0], [12.0, 12.0, 408.0, 285.0], [300.0, 253.0, 408.0, 285.0]),
            "A2": ([10.0, 10.0, 584.0, 410.0], [12.0, 12.0, 582.0, 408.0], [474.0, 376.0, 582.0, 408.0]),
        }
        for paper, (frame, content, title) in expected.items():
            layout = pagelayout.default_layout(paper)
            self.assertEqual(layout["frame"], frame)
            self.assertEqual(layout["content"], content)
            self.assertEqual(layout["title_block"], title)
            self.assertEqual(layout["source"], "default")

    def test_default_layout_matches_paper_size(self):
        self.assertEqual(pagelayout.default_for_page((297.0, 210.0))["paper"], "A4")
        self.assertEqual(pagelayout.default_for_page((420.0, 297.0))["paper"], "A3")
        self.assertEqual(pagelayout.default_for_page((594.0, 420.0))["paper"], "A2")
        self.assertIsNone(pagelayout.default_for_page((100.0, 100.0)))

    def test_custom_worksheet_converter(self):
        text = """(page_layout
          (setup (textsize 1.5 1.5) (left_margin 8) (right_margin 9) (top_margin 7) (bottom_margin 11))
          (rect (comment "custom title block") (start 60 20) (end 2 2))
          (rect (start 0 0 ltcorner) (end 0 0 rbcorner) (repeat 2) (incrx 2) (incry 2))
          (line (start 0 0 ltcorner) (end 20 0 ltcorner))
          (tbtext "Title: %T" (pos 55 10))
        )"""
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "custom.kicad_wks"
            path.write_text(text, encoding="utf-8")
            layout = pagelayout.parse_wks(path, (200.0, 100.0), paper="custom")
        self.assertEqual(layout["frame"], [8.0, 7.0, 191.0, 89.0])
        self.assertEqual(layout["content"], [10.0, 9.0, 189.0, 87.0])
        self.assertEqual(layout["title_block"], [131.0, 69.0, 189.0, 87.0])
        self.assertEqual(layout["source"], str(path))
        self.assertTrue(any(primitive["kind"] == "line" for primitive in layout["primitives"]))
        self.assertTrue(any(primitive["kind"] == "text" for primitive in layout["primitives"]))

    def test_custom_missing_title_rect_falls_back_to_bottom_right(self):
        text = """(page_layout
          (setup (left_margin 10) (right_margin 10) (top_margin 10) (bottom_margin 10))
          (rect (start 0 0 ltcorner) (end 0 0 rbcorner))
        )"""
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "plain.kicad_wks"
            path.write_text(text, encoding="utf-8")
            layout = pagelayout.parse_wks(path, (297.0, 210.0))
        self.assertEqual(layout["title_block"], [177.0, 166.0, 285.0, 198.0])

    def test_custom_inner_frame_is_detected(self):
        text = """(page_layout
          (setup (left_margin 10) (right_margin 10) (top_margin 10) (bottom_margin 10))
          (rect (start 0 0 ltcorner) (end 0 0 rbcorner))
          (rect (start 4 4 ltcorner) (end 4 4 rbcorner))
        )"""
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "inner.kicad_wks"
            path.write_text(text, encoding="utf-8")
            layout = pagelayout.parse_wks(path, (200.0, 100.0))
        self.assertEqual(layout["frame"], [10.0, 10.0, 190.0, 90.0])
        self.assertEqual(layout["content"], [14.0, 14.0, 186.0, 86.0])

    def test_invalid_worksheet_is_rejected(self):
        cases = [
            ('(page_layout (setup) (rect (start 0 0 ltcorner) (end 0 0 rbcorner)))', (0.0, 100.0), "page size"),
            ('(page_layout (setup (left_margin 200)) (rect (start 0 0 ltcorner) (end 0 0 rbcorner)))', (200.0, 100.0), "horizontal margins"),
            ('(page_layout (setup) (rect (start 0 0 ltcorner) (end 0 0 rbcorner) (repeat 1001)))', (200.0, 100.0), "repeat"),
            ('(page_layout (setup) (rect (start 0 0 ltcorner) (end 0 0 rbcorner) (repeat 0)))', (200.0, 100.0), "repeat"),
        ]
        for text, page, message in cases:
            with self.subTest(message=message):
                with tempfile.TemporaryDirectory() as work:
                    path = Path(work) / "bad.kicad_wks"
                    path.write_text(text, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, message):
                        pagelayout.parse_wks(path, page)

    def test_unsupported_worksheet_features_are_recorded(self):
        text = """(page_layout
          (setup (left_margin 10) (right_margin 10) (top_margin 10) (bottom_margin 10))
          (rect (start 0 0 ltcorner) (end 0 0 rbcorner))
          (bitmap (pos 10 10))
        )"""
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "unsupported.kicad_wks"
            path.write_text(text, encoding="utf-8")
            layout = pagelayout.parse_wks(path, (297.0, 210.0))
        self.assertIn("bitmap", layout["unsupported"])

    def test_layout_command_outputs_stored_default(self):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = cli.main(["layout", "--paper", "A3"])
        self.assertEqual(code, 0)
        payload = json.loads(buffer.getvalue())
        self.assertEqual(payload["paper"], "A3")
        self.assertEqual(payload["title_block"], [300.0, 253.0, 408.0, 285.0])

    def test_scene_json_round_trip_keeps_layout(self):
        scene = Scene("p", docs=[Document("d", "sheet", paper=(297.0, 210.0), layout=pagelayout.default_layout("A4"))])
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "scene.json"
            scene.write_json(path)
            loaded = load_scene_json(path)
        self.assertEqual(loaded.docs[0].layout["title_block"], [177.0, 166.0, 285.0, 198.0])


if __name__ == "__main__":
    unittest.main()
