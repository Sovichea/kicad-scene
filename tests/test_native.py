import unittest

from kicad_scene import native
from kicad_scene.geom import Box
from kicad_scene.scene import Document, Item, Scene


class NativeTests(unittest.TestCase):
    def test_erc_extraction_and_association(self):
        payload = {
            "sheets": [
                {
                    "violations": [
                        {
                            "severity": "error",
                            "type": "pin_not_connected",
                            "description": "Pin not connected",
                            "items": [{"uuid": "item-1", "description": "U1 pin 1", "pos": {"x": 1, "y": 2}}],
                        }
                    ]
                }
            ]
        }
        scene = Scene("p", docs=[Document("s", "sheet", items=[Item("item-1", "pin", "s", Box(0, 0, 1, 1))])])
        findings = [native._finding("erc", entry) for entry in native._extract(payload, "erc")]
        native._associate(findings, scene)
        self.assertEqual(findings[0].matched_uid, "item-1")
        self.assertEqual(findings[0].item_label, "pin")

    def test_unmatched_findings_remain_visible(self):
        finding = native.NativeFinding("drc", "error", "clearance", "too close", "missing")
        report = native.NativeReport(cli="kicad-cli", version="10.0", drc=[finding])
        text = native.report_text(report)
        self.assertIn("unmatched", text)
        self.assertIn("uuid missing", text)

    def test_missing_cli_returns_diagnostic(self):
        scene = Scene("p")
        report = native.verify(scene, cli_path="Z:/does/not/exist/kicad-cli.exe")
        self.assertFalse(report.available)
        self.assertIn("not found", report.diagnostic or "")


if __name__ == "__main__":
    unittest.main()
