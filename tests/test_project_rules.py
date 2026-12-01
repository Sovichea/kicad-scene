import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from kicad_scene import cli, project


def args(**overrides):
    values = {
        "clearance": None,
        "copper_edge": None,
        "hole_clearance": None,
        "hole_to_hole": None,
        "min_drill": None,
        "min_silk_text": None,
        "ignore": [],
        "ignore_uid": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


PROJECT = {
    "board": {
        "design_settings": {
            "rules": {
                "min_clearance": 0.16,
                "min_copper_edge_clearance": 0.3,
                "min_hole_clearance": 0.2,
                "min_hole_to_hole": 0.25,
                "min_through_hole_diameter": 0.3,
                "min_text_height": 0.9,
                "min_text_thickness": 0.12,
                "min_track_width": 0.12,
            }
        }
    },
    "net_settings": {
        "classes": [
            {"name": "Default", "clearance": 0.16},
            {"name": "RF", "clearance": 0.2},
        ]
    },
}


class ProjectRuleTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def write_project(self, payload=PROJECT, name="alpha.kicad_pro"):
        path = self.root / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_project_values_are_applied(self):
        pro = self.write_project()
        options = cli.options_from(args(), pro)
        self.assertAlmostEqual(options.clearance, 0.16)
        self.assertAlmostEqual(options.copper_edge, 0.3)
        self.assertAlmostEqual(options.hole_clearance, 0.2)
        self.assertAlmostEqual(options.hole_to_hole, 0.25)
        self.assertAlmostEqual(options.min_drill, 0.3)
        self.assertAlmostEqual(options.min_silk_text, 0.9)
        self.assertIn("netclass Default", options.sources["clearance"])
        self.assertIn("netclass:RF", " ".join(options.unsupported))

    def test_cli_override_wins(self):
        pro = self.write_project()
        options = cli.options_from(args(clearance=0.1), pro)
        self.assertAlmostEqual(options.clearance, 0.1)
        self.assertEqual(options.sources["clearance"], "cli")

    def test_no_project_uses_defaults(self):
        options = cli.options_from(args())
        self.assertEqual(options.sources, {})
        self.assertAlmostEqual(options.clearance, 0.2)

    def test_malformed_project_warns(self):
        path = self.root / "alpha.kicad_pro"
        path.write_text("{bad", encoding="utf-8")
        options = cli.options_from(args(), path)
        self.assertTrue(options.warnings)
        self.assertAlmostEqual(options.clearance, 0.2)

    def test_direct_board_uses_sibling_project(self):
        self.write_project()
        board = self.root / "alpha.kicad_pcb"
        board.write_text("", encoding="utf-8")
        values, sources, warnings, unsupported = project.design_rules(board)
        self.assertAlmostEqual(values["clearance"], 0.16)
        self.assertIn("alpha.kicad_pro", sources["clearance"])

    def test_demo_project_maps_supported_rules(self):
        demo = Path(__file__).parents[1] / "demo" / "brd4270b" / "brd4270b.kicad_pro"
        if not demo.exists():
            self.skipTest("demo project unavailable")
        values, _, warnings, _ = project.design_rules(demo)
        self.assertAlmostEqual(values["clearance"], 0.1)
        self.assertAlmostEqual(values["copper_edge"], 0.3)
        self.assertAlmostEqual(values["hole_clearance"], 0.2)
        self.assertAlmostEqual(values["min_drill"], 0.2)
        self.assertAlmostEqual(values["min_silk_text"], 0.8)


if __name__ == "__main__":
    unittest.main()
