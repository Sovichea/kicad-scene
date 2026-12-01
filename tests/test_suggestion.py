import unittest

from kicad_scene import probe, rules, suggestion
from kicad_scene.geom import Box, Poly
from kicad_scene.scene import Document, Item, Scene


def text(uid, x, y, width=2, height=1, layer="F.SilkS"):
    points = ((x, y), (x + width, y), (x + width, y + height), (x, y + height))
    poly = Poly(points, closed=True)
    return Item(uid, "text", "board", poly.box, layer=layer, text=uid, size=1.0, prims=[poly], meta={"anchor": [x, y], "corners": points})


def pad(uid, cx, cy, width=2, height=2):
    points = (
        (cx - width / 2, cy - height / 2),
        (cx + width / 2, cy - height / 2),
        (cx + width / 2, cy + height / 2),
        (cx - width / 2, cy + height / 2),
    )
    poly = Poly(points, closed=True)
    return Item(uid, "pad", "board", poly.box, layer="F.Cu", net="N", pin="1", prims=[poly], meta={"size": [width, height]})


def scene(items):
    doc = Document("board", "board", items=items, meta={"outline": [0, 0, 20, 20]})
    result = Scene("suggest-test", docs=[doc])
    rules.lint(result, rules.Options())
    return result


class SuggestionTests(unittest.TestCase):
    def test_overlapping_text_is_resolved(self):
        first, second = text("A", 5, 5), text("B", 6, 5)
        source = scene([first, second])
        finding = next(item for item in source.findings if item.rule == "PCB-TEXT-TEXT")
        suggestions = suggestion.suggest(source, finding, rules.Options(), limit=3, radius=5, step=1)
        self.assertTrue(suggestions)
        target = suggestions[0]
        self.assertEqual(target.finding.id, finding.id)
        for candidate in suggestions:
            result = probe.probe(source, candidate.target, at=candidate.at)
            self.assertNotIn(finding.id, {entry.id for entry in result.modified.findings})
            self.assertEqual(result.review.regressions, [])

    def test_text_over_pad_is_resolved(self):
        label = text("A", 5, 5)
        obstacle = pad("p", 5.5, 5.5)
        source = scene([label, obstacle])
        finding = next(item for item in source.findings if item.rule == "PCB-TEXT-PAD")
        suggestions = suggestion.suggest(source, finding, rules.Options(), limit=2, radius=5, step=1)
        self.assertTrue(suggestions)

    def test_source_is_unchanged(self):
        first, second = text("A", 5, 5), text("B", 6, 5)
        source = scene([first, second])
        before = {item.uid: item.semantic_fingerprint() for item in source.items}
        finding = next(item for item in source.findings if item.rule == "PCB-TEXT-TEXT")
        suggestion.suggest(source, finding, rules.Options(), limit=2, radius=3, step=1)
        self.assertEqual({item.uid: item.semantic_fingerprint() for item in source.items}, before)

    def test_ranking_is_deterministic(self):
        first, second = text("A", 5, 5), text("B", 6, 5)
        source = scene([first, second])
        finding = next(item for item in source.findings if item.rule == "PCB-TEXT-TEXT")
        one = suggestion.suggest(source, finding, rules.Options(), limit=3, radius=4, step=1)
        two = suggestion.suggest(source, finding, rules.Options(), limit=3, radius=4, step=1)
        self.assertEqual([entry.to_dict() for entry in one], [entry.to_dict() for entry in two])

    def test_unsupported_finding_is_explicit(self):
        source = scene([text("A", 5, 5), text("B", 6, 5)])
        fake = source.findings[0]
        fake.rule = "PCB-PAD-PAD"
        with self.assertRaises(suggestion.SuggestError):
            suggestion.suggest(source, fake, rules.Options())


if __name__ == "__main__":
    unittest.main()
