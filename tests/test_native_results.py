import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kicad_scene import native
from kicad_scene.geom import Box
from kicad_scene.scene import Document, Item, Scene

FIXTURE = Path(__file__).parent / "fixtures" / "native" / "drc_categories.json"


def scene():
    return Scene(
        "p",
        docs=[
            Document(
                "board",
                "board",
                items=[
                    Item("pad-a", "pad", "board", Box(0, 0, 1, 1)),
                    Item("pad-b", "pad", "board", Box(2, 2, 3, 3)),
                    Item("pad-c", "pad", "board", Box(4, 4, 5, 5)),
                ],
            )
        ],
    )


class NativeResultTests(unittest.TestCase):
    def test_every_collection_is_parsed_and_preserved(self):
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        violations, unconnected, parity = native._parse_report(payload, "drc", scene())
        self.assertEqual(len(violations), 1)
        self.assertEqual(len(unconnected), 1)
        self.assertEqual(len(parity), 1)
        self.assertEqual(violations[0].category, "violation")
        self.assertEqual(unconnected[0].category, "unconnected")
        self.assertEqual(parity[0].category, "parity")
        self.assertEqual(violations[0].uids, ["pad-a", "pad-b"])
        self.assertEqual(violations[0].matched_uids, ["pad-a", "pad-b"])
        self.assertEqual(len(violations[0].items), 2)
        self.assertIsNotNone(violations[0].items[0].pos)

    def test_unknown_uuid_remains_visible(self):
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        _, _, parity = native._parse_report(payload, "drc", scene())
        self.assertEqual(parity[0].uids, ["missing-uuid"])
        self.assertEqual(parity[0].matched_uids, [])
        self.assertEqual(parity[0].items[0].matched_uid, None)
        report = native.NativeReport(cli="kicad-cli", version="10.0", parity=parity)
        self.assertIn("missing-uuid", native.report_text(report))

    def test_unconnected_items_make_a_report_non_clean(self):
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        report = native.NativeReport(cli="kicad-cli", version="10.0")
        report.checks["drc"] = native.NativeCheck("drc", "violations", findings=[native._finding("drc", payload["unconnected_items"][0], "unconnected")])
        self.assertFalse(report.clean)
        self.assertEqual(report.counts(report.checks["drc"].findings), (1, 0))

    def test_status_distinguishes_clean_violations_and_failure(self):
        finding = native.NativeFinding("drc", "error", "x", "x", "u")
        self.assertEqual(native.check_status([], 0), "clean")
        self.assertEqual(native.check_status([], 5), "clean")
        self.assertEqual(native.check_status([finding], 5), "violations")
        self.assertEqual(native.check_status([finding], 2), "failed")
        self.assertEqual(native.check_status([], 2), "failed")
        self.assertTrue(native.NativeCheck("drc", "clean").completed)
        self.assertFalse(native.NativeCheck("drc", "failed").completed)
        self.assertFalse(native.NativeCheck("drc", "unsupported").completed)

    def test_parsed_report_records_every_collection_present(self):
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.assertEqual(
            native._collections(payload, "drc"),
            ["violations", "unconnected_items", "schematic_parity"],
        )
        erc = {"sheets": [{"violations": []}]}
        self.assertEqual(native._collections(erc, "erc"), ["violations"])

    def test_unsupported_option_is_not_a_generic_failure(self):
        self.assertTrue(native._unsupported_option("error: unrecognized option '--schematic-parity'"))
        self.assertTrue(native._unsupported_option("unknown argument: --schematic-parity"))
        self.assertFalse(native._unsupported_option("board could not be loaded"))


class NativeVerifyTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.board = root / "board.kicad_pcb"
        self.schematic = root / "project.kicad_sch"
        self.board.write_text("(kicad_pcb)", encoding="utf-8")
        self.schematic.write_text("(kicad_sch)", encoding="utf-8")
        self.scene = Scene(
            "p",
            root=str(self.board),
            docs=[Document("board", "board", items=[Item("pad-a", "pad", "board", Box(0, 0, 1, 1))])],
            meta={"resolution": {"board": str(self.board), "schematic": str(self.schematic)}},
        )
        payload = json.loads(FIXTURE.read_text(encoding="utf-8"))
        self.violations, self.unconnected, self.parity = native._parse_report(payload, "drc", self.scene)

    def tearDown(self):
        self.directory.cleanup()

    def _verify(self, runs, parity=True, timeout=1.0):
        calls = iter(runs)
        seen = []

        def fake_run(*args, **kwargs):
            seen.append(kwargs.get("timeout"))
            return next(calls)

        with mock.patch.object(native, "discover", return_value=Path("kicad-cli")), mock.patch.object(
            native.subprocess, "check_output", return_value="10.0"
        ), mock.patch.object(native, "_run", side_effect=fake_run):
            report = native.verify(self.scene, parity=parity, timeout=timeout)
        return report, seen

    def test_parity_has_its_own_status(self):
        erc = (native.NativeCheck("erc", "clean"), [], [], [])
        drc = native.NativeCheck("drc", "violations", findings=[*self.violations, *self.unconnected])
        report, _ = self._verify([erc, (drc, self.violations, self.unconnected, self.parity)])
        self.assertEqual(report.checks["drc"].status, "violations")
        self.assertEqual(report.checks["parity"].status, "violations")
        self.assertTrue(report.checks["parity"].completed)
        self.assertEqual(len(report.parity), 1)
        self.assertFalse(report.clean)

    def test_parity_is_not_applicable_when_not_requested(self):
        erc = (native.NativeCheck("erc", "clean"), [], [], [])
        drc = native.NativeCheck("drc", "clean")
        report, _ = self._verify([erc, (drc, [], [], [])], parity=False)
        self.assertEqual(report.checks["parity"].status, "not_applicable")
        self.assertFalse(report.checks["parity"].completed)
        self.assertEqual(report.parity, [])

    def test_unsupported_parity_flag_falls_back_to_plain_drc(self):
        erc = (native.NativeCheck("erc", "clean"), [], [], [])
        failed = native.NativeCheck(
            "drc",
            "failed",
            diagnostic="error: unrecognized option '--schematic-parity'",
        )
        clean = native.NativeCheck("drc", "clean")
        report, _ = self._verify([erc, (failed, [], [], []), (clean, [], [], [])])
        self.assertEqual(report.checks["drc"].status, "clean")
        self.assertEqual(report.checks["parity"].status, "unsupported")
        self.assertIsNone(report.diagnostic)
        self.assertTrue(report.available)
        self.assertFalse(report.clean)

    def test_timeout_is_forwarded(self):
        erc = (native.NativeCheck("erc", "clean"), [], [], [])
        clean = native.NativeCheck("drc", "clean")
        _, seen = self._verify([erc, (clean, [], [], [])], parity=False, timeout=7.5)
        self.assertEqual(seen, [7.5, 7.5])

    def _run_with_code(self, code, timeout=5.0, command=("drc",)):
        return native._run(Path(sys.executable), ["-c", code], "drc", scene(), timeout=timeout)

    def test_malformed_json_is_failed(self):
        code = "import sys; p=sys.argv[sys.argv.index('-o')+1]; open(p,'w').write('not json')"
        check, *_ = self._run_with_code(code)
        self.assertEqual(check.status, "failed")
        self.assertIn("JSON", check.diagnostic or "")

    def test_missing_report_is_failed(self):
        code = "pass"
        check, *_ = self._run_with_code(code)
        self.assertEqual(check.status, "failed")
        self.assertIn("did not produce", check.diagnostic or "")

    def test_timeout_is_failed(self):
        code = "import time; time.sleep(2)"
        check, *_ = self._run_with_code(code, timeout=0.1)
        self.assertEqual(check.status, "failed")
        self.assertIn("timed out", check.diagnostic or "")


if __name__ == "__main__":
    unittest.main()
