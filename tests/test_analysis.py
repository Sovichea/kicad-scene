import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from kicad_scene import cli, sch
from kicad_scene.report import index_text, report

SCHEMATIC = """(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0")
  (uuid "11111111-1111-4111-8111-111111111111") (paper "A4")
  (sheet (at 10 10) (size 20 20) (uuid "22222222-2222-4222-8222-222222222222")
    (property "Sheetname" "Child" (at 10 9 0))
    (property "Sheetfile" "missing.kicad_sch" (at 10 31 0))
  )
  (sheet_instances (path "/" (page "1")))
)
"""


class AnalysisCompletenessTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def missing_sheet(self):
        path = self.root / "root.kicad_sch"
        path.write_text(SCHEMATIC, encoding="utf-8")
        return path

    def test_missing_sheet_marks_scene_incomplete(self):
        scene = sch.load(self.missing_sheet())
        analysis = scene.analysis()
        self.assertEqual(analysis["status"], "incomplete")
        self.assertFalse(analysis["complete"])
        self.assertTrue(any("missing sheet file" in error for error in scene.errors))
        self.assertIn("analysis: incomplete", index_text(scene))
        self.assertIn("- analysis: incomplete", report(scene))

    def test_strict_lint_returns_incomplete_code(self):
        path = self.missing_sheet()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["lint", str(path), "--strict", "--no-fail"])
        self.assertEqual(code, 3)

    def test_non_strict_lint_stays_clean(self):
        path = self.missing_sheet()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["lint", str(path), "--no-fail"])
        self.assertEqual(code, 0)

    def test_strict_review_returns_regression_code(self):
        fixture = Path(__file__).parent / "fixtures" / "review"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(
                [
                    "review",
                    str(fixture / "before.json"),
                    str(fixture / "after.json"),
                    "--ref",
                    "SW3",
                    "--strict",
                ]
            )
        self.assertEqual(code, 4)

    def test_strict_build_returns_incomplete_code(self):
        path = self.missing_sheet()
        output = self.root / "scene"
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            code = cli.main(["build", str(path), "--strict", "-o", str(output)])
        self.assertEqual(code, 3)
        self.assertTrue((output / "scene.json").exists())


if __name__ == "__main__":
    unittest.main()
