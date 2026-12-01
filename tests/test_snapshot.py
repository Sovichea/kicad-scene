import json
import tempfile
import unittest
from pathlib import Path

from kicad_scene import review
from kicad_scene.scene import Document, Scene, SnapshotError, load_scene_json


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.root = Path(self.directory.name)

    def tearDown(self):
        self.directory.cleanup()

    def scene(self, name="alpha", content="source"):
        source = self.root / f"{name}.kicad_pcb"
        source.write_text(content, encoding="utf-8")
        return Scene(
            name,
            root=str(source),
            docs=[Document("board", "board", path=str(source), meta={"outline": [0, 0, 10, 10]})],
            meta={"rule_config": {"values": {"clearance": 0.2}, "sources": {"clearance": "default"}}},
        )

    def test_snapshot_metadata_and_roundtrip(self):
        scene = self.scene()
        payload = scene.to_dict(full=False)
        self.assertEqual(payload["schema"], "kicad-scene/2")
        self.assertTrue(payload["tool_version"])
        self.assertEqual(payload["coordinates"]["units"], "mm")
        self.assertIn("source_fingerprints", payload)
        fingerprint = next(iter(payload["source_fingerprints"].values()))
        self.assertEqual(len(fingerprint["sha256"]), 64)

        path = self.root / "scene.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        loaded = load_scene_json(path)
        self.assertEqual(loaded.snapshot["schema"], "kicad-scene/2")
        self.assertFalse(loaded.snapshot["legacy"])
        self.assertEqual(loaded.snapshot["rules"]["values"]["clearance"], 0.2)

    def test_unsupported_schema_is_rejected(self):
        path = self.root / "scene.json"
        path.write_text(json.dumps({"schema": "kicad-scene/99"}), encoding="utf-8")
        with self.assertRaises(SnapshotError):
            load_scene_json(path)

    def test_legacy_snapshot_warns(self):
        path = self.root / "before.json"
        path.write_text(json.dumps({"schema": "kicad-scene/1", "project": "p", "docs": [], "findings": []}), encoding="utf-8")
        scene = load_scene_json(path)
        self.assertTrue(scene.snapshot["legacy"])
        other = self.scene("p")
        warnings = review.snapshot_warnings(scene, other)
        self.assertTrue(any("legacy" in warning for warning in warnings))

    def test_different_projects_are_identified(self):
        first = self.scene("alpha")
        second = self.scene("beta")
        warnings = review.snapshot_warnings(first, second)
        self.assertTrue(any("project names differ" in warning for warning in warnings))

    def test_rule_change_is_a_warning(self):
        first = self.scene()
        second = self.scene()
        first.snapshot = {"schema": "kicad-scene/2", "rules": {"values": {"clearance": 0.2}}}
        second.snapshot = {"schema": "kicad-scene/2", "rules": {"values": {"clearance": 0.15}}}
        warnings = review.snapshot_warnings(first, second)
        self.assertTrue(any("clearance" in warning for warning in warnings))


if __name__ == "__main__":
    unittest.main()
