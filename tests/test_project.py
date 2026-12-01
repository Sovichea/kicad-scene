import json
import tempfile
import unittest
from pathlib import Path

from kicad_scene import project


class ProjectResolutionTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def touch(self, name, content=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def project_file(self, name="alpha.kicad_pro", payload=None):
        if payload is None:
            payload = {}
        return self.touch(name, json.dumps(payload))

    def test_prefers_matching_stem(self):
        pro = self.project_file()
        self.touch("alpha.kicad_sch")
        self.touch("other.kicad_sch")
        self.touch("alpha.kicad_pcb")
        self.touch("other.kicad_pcb")
        resolution = project.resolve(pro)
        self.assertEqual(resolution.schematic.name, "alpha.kicad_sch")
        self.assertEqual(resolution.board.name, "alpha.kicad_pcb")

    def test_explicit_top_level_sheet_wins(self):
        pro = self.project_file(
            payload={"schematic": {"top_level_sheets": [{"filename": "root.kicad_sch"}]}}
        )
        self.touch("root.kicad_sch")
        self.touch("alpha.kicad_sch")
        resolution = project.resolve(pro)
        self.assertEqual(resolution.schematic.name, "root.kicad_sch")

    def test_multiple_explicit_sheets_are_ambiguous(self):
        pro = self.project_file(
            payload={
                "schematic": {
                    "top_level_sheets": [
                        {"filename": "a.kicad_sch"},
                        {"filename": "b.kicad_sch"},
                    ]
                }
            }
        )
        self.touch("a.kicad_sch")
        self.touch("b.kicad_sch")
        with self.assertRaises(project.AmbiguousProjectError):
            project.resolve(pro)

    def test_missing_explicit_sheet_is_an_error(self):
        pro = self.project_file(
            payload={"schematic": {"top_level_sheets": [{"filename": "missing.kicad_sch"}]}}
        )
        self.touch("alpha.kicad_sch")
        with self.assertRaises(project.ProjectError):
            project.resolve(pro)

    def test_schematic_only(self):
        pro = self.project_file()
        self.touch("alpha.kicad_sch")
        resolution = project.resolve(pro)
        self.assertIsNotNone(resolution.schematic)
        self.assertIsNone(resolution.board)

    def test_board_only(self):
        pro = self.project_file()
        self.touch("alpha.kicad_pcb")
        resolution = project.resolve(pro)
        self.assertIsNone(resolution.schematic)
        self.assertIsNotNone(resolution.board)

    def test_multiple_unrelated_schematics_are_ambiguous(self):
        pro = self.project_file()
        self.touch("first.kicad_sch")
        self.touch("second.kicad_sch")
        with self.assertRaises(project.AmbiguousProjectError) as ctx:
            project.resolve(pro)
        message = str(ctx.exception)
        self.assertIn("first.kicad_sch", message)
        self.assertIn("second.kicad_sch", message)

    def test_multiple_unrelated_boards_are_ambiguous(self):
        pro = self.project_file()
        self.touch("alpha.kicad_sch")
        self.touch("first.kicad_pcb")
        self.touch("second.kicad_pcb")
        with self.assertRaises(project.AmbiguousProjectError) as ctx:
            project.resolve(pro)
        self.assertIn("first.kicad_pcb", str(ctx.exception))
        self.assertIn("second.kicad_pcb", str(ctx.exception))

    def test_no_design_files_is_an_error(self):
        pro = self.project_file()
        with self.assertRaises(project.ProjectError):
            project.resolve(pro)

    def test_malformed_project_json_warns_and_falls_back(self):
        pro = self.touch("alpha.kicad_pro", "{not json")
        self.touch("alpha.kicad_sch")
        resolution = project.resolve(pro)
        self.assertEqual(resolution.schematic.name, "alpha.kicad_sch")
        self.assertTrue(resolution.warnings)
        self.assertIn("JSON", resolution.warnings[0])

    def test_missing_project_is_reported(self):
        with self.assertRaises(FileNotFoundError):
            project.resolve(self.root / "absent.kicad_pro")

    def test_project_load_records_resolution(self):
        demo = Path(__file__).parents[1] / "demo" / "brd4270b" / "brd4270b.kicad_pro"
        if not demo.exists():
            self.skipTest("demo project unavailable")
        scene = project.load(demo)
        resolution = scene.meta.get("resolution", {})
        self.assertTrue(resolution.get("schematic", "").endswith("brd4270b.kicad_sch"))
        self.assertTrue(resolution.get("board", "").endswith("brd4270b.kicad_pcb"))
        self.assertGreater(len(scene.docs), 1)


if __name__ == "__main__":
    unittest.main()
