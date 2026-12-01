import unittest
from pathlib import Path

from kicad_scene import review as review_mod
from kicad_scene.report import estimate_tokens, findings_text
from kicad_scene.scene import Box, Document, Finding, Item, Scene, load_scene_json

FIXTURES = Path(__file__).parent / "fixtures" / "review"


def finding(rule, uids, measured, box, severity="error", doc="board", message=""):
    return Finding(
        rule=rule,
        severity=severity,
        doc=doc,
        message=message or f"{rule} {measured}",
        uids=uids,
        box=Box(*box),
        measured=measured,
    )


def scene_with(findings, items=()):
    return Scene("test", docs=[Document("board", "board", items=list(items))], findings=list(findings))


def pad(uid, box, ref, pin="1", layer="F.Cu"):
    return Item(uid, "pad", "board", Box(*box), layer=layer, ref=ref, pin=pin)


class StableIdentityTests(unittest.TestCase):
    def test_message_change_keeps_id(self):
        first = finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12}, (0, 0, 1, 1), message="0.12")
        second = finding("PCB-PAD-PAD", ["b", "a"], {"clearance": 0.08}, (0, 0, 1, 1), message="0.08")
        self.assertEqual(first.id, second.id)

    def test_box_only_findings_stay_separate(self):
        first = finding("SCH-WIRE-DANGLING", [], {"at": [1, 0]}, (1, 0, 1, 0))
        second = finding("SCH-WIRE-DANGLING", [], {"at": [5, 0]}, (5, 0, 5, 0))
        self.assertNotEqual(first.id, second.id)

    def test_variants_stay_separate(self):
        first = finding("SYM-PIN-STACKED", ["a", "b"], {"count": 2}, (0, 0, 1, 1))
        second = Finding(
            rule="SYM-PIN-STACKED",
            severity="info",
            doc="board",
            message="pins share the same connection point",
            uids=["a", "b"],
            box=Box(0, 0, 1, 1),
            measured={"count": 2},
            variant="point",
        )
        first.variant = "number"
        self.assertNotEqual(first.id, second.id)


class ClassificationTests(unittest.TestCase):
    def test_clearance_worsens(self):
        before = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12, "required": 0.2}, (0, 0, 2, 1))])
        after = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.08, "required": 0.2}, (0, 0, 2, 1))])
        changes = review_mod.classify(before, after)
        self.assertEqual(len(changes), 1)
        change = changes[0]
        self.assertEqual(change.status, "worsened")
        self.assertEqual(change.metric, "clearance")
        self.assertAlmostEqual(change.before_value, 0.12)
        self.assertAlmostEqual(change.after_value, 0.08)
        self.assertIn("0.12 -> 0.08 mm", change.value_text())

    def test_tolerance_keeps_noise_unchanged(self):
        before = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12}, (0, 0, 2, 1))])
        after = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.122}, (0, 0, 2, 1))])
        self.assertEqual(review_mod.classify(before, after)[0].status, "unchanged")

    def test_area_uses_square_millimetres(self):
        before = scene_with([finding("SCH-TEXT-TEXT", ["a", "b"], {"area": 0.4}, (0, 0, 2, 1))], [
            Item("a", "text", "board", Box(0, 0, 1, 1), text="A"),
            Item("b", "text", "board", Box(1, 0, 2, 1), text="B"),
        ])
        after = scene_with([finding("SCH-TEXT-TEXT", ["a", "b"], {"area": 0.7}, (0, 0, 2, 1))], [
            Item("a", "text", "board", Box(0, 0, 1, 1), text="A"),
            Item("b", "text", "board", Box(1, 0, 2, 1), text="B"),
        ])
        change = review_mod.classify(before, after)[0]
        self.assertEqual(change.status, "worsened")
        self.assertEqual(change.unit, "mm²")
        self.assertIn("0.4 -> 0.7 mm²", change.value_text())

    def test_improved(self):
        before = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.08}, (0, 0, 2, 1))])
        after = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12}, (0, 0, 2, 1))])
        self.assertEqual(review_mod.classify(before, after)[0].status, "improved")

    def test_requirement_change_is_not_silent(self):
        before = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12, "required": 0.2}, (0, 0, 2, 1))])
        after = scene_with([finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12, "required": 0.15}, (0, 0, 2, 1))])
        change = review_mod.classify(before, after)[0]
        self.assertEqual(change.status, "improved")
        self.assertIn("required 0.2 -> 0.15 mm", change.value_text())

        stricter = review_mod.classify(after, before)[0]
        self.assertEqual(stricter.status, "worsened")

    def test_severity_fallback(self):
        before = scene_with([finding("PCB-KEEPOUT", ["a"], {}, (0, 0, 1, 1), severity="warn")])
        after = scene_with([finding("PCB-KEEPOUT", ["a"], {}, (0, 0, 1, 1), severity="error")])
        self.assertEqual(review_mod.classify(before, after)[0].status, "worsened")


class ScopedReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.before = load_scene_json(FIXTURES / "before.json")
        cls.after = load_scene_json(FIXTURES / "after.json")

    def result(self, **kwargs):
        return review_mod.review(self.before, self.after, refs=("SW3",), known_overhangs=("J1",), **kwargs)

    @staticmethod
    def by_uids(result):
        return {frozenset(change.finding.uids): change for change in result.changes}

    def test_changed_area_classification(self):
        result = self.result()
        by_uids = self.by_uids(result)
        self.assertEqual(by_uids[frozenset({"pad-SW3", "pad-H1"})].status, "worsened")
        self.assertEqual(by_uids[frozenset({"pad-SW3", "pad-F1"})].status, "new")
        self.assertEqual(by_uids[frozenset({"pad-SW3", "pad-J1"})].status, "resolved")
        self.assertFalse(by_uids[frozenset({"pad-U9", "track-T1"})].in_scope)
        self.assertFalse(by_uids[frozenset({"pad-U9", "track-T2"})].in_scope)

    def test_neighbours_are_in_the_detail(self):
        text = review_mod.review_text(self.result())
        self.assertIn("SW3.1 / H1.1", text)
        self.assertIn("SW3.1 / F1.1", text)

    def test_project_wide_summary(self):
        text = review_mod.review_text(self.result())
        self.assertIn("outside scope:", text)
        self.assertIn("new 1", text)
        self.assertIn("PCB-TRACK-PAD 1", text)

    def test_known_overhang(self):
        result = self.result()
        known = result.known_overhangs
        self.assertEqual(len(known), 1)
        self.assertEqual(known[0].refs, ("J1",))
        text = review_mod.review_text(result)
        self.assertIn("known overhang J1", text)

    def test_known_overhang_does_not_mask_clearance(self):
        items = [
            Item("fpJ1", "footprint", "board", Box(0, 0, 4, 2), ref="J1"),
            pad("p1", (0, 0, 1, 1), "J1"),
            pad("p2", (2, 0, 3, 1), "H1"),
        ]
        overhang = finding("PCB-FOOTPRINT-OUTSIDE", ["fpJ1"], {}, (0, 0, 4, 2), severity="info")
        before = scene_with([overhang], items)
        after = scene_with(
            [
                overhang,
                finding("PCB-PAD-PAD", ["p1", "p2"], {"clearance": 0.08, "required": 0.2}, (0, 0, 3, 1)),
            ],
            items,
        )
        result = review_mod.review(before, after, refs=("J1",), known_overhangs=("J1",))
        self.assertEqual(len(result.known_overhangs), 1)
        self.assertEqual([change.rule for change in result.regressions], ["PCB-PAD-PAD"])

    def test_changed_only_matches_explicit_ref(self):
        changed = review_mod.review(self.before, self.after, changed_only=True, known_overhangs=("J1",))
        self.assertEqual(changed.scope.changed_refs, frozenset({"SW3"}))
        self.assertEqual(
            {change.finding.id for change in changed.in_scope},
            {change.finding.id for change in self.result().in_scope},
        )

    def test_sheet_and_layer_filters(self):
        self.assertTrue(review_mod.review(self.before, self.after, sheets=("board",)).in_scope)
        self.assertFalse(review_mod.review(self.before, self.after, sheets=("other",)).in_scope)
        self.assertTrue(review_mod.review(self.before, self.after, layers=("F.Cu",)).in_scope)
        self.assertFalse(review_mod.review(self.before, self.after, layers=("B.Cu",)).in_scope)

    def test_expand_and_geometry(self):
        text = review_mod.review_text(self.result(), expand=True, geometry=True)
        self.assertIn("resolved", text)
        self.assertIn("box ", text)

    def test_structured_formats(self):
        result = self.result()
        payload = review_mod.review_dict(result)
        self.assertEqual(payload["counts"]["worsened"], 1)
        self.assertEqual(payload["counts_outside"]["new"], 1)
        markdown = review_mod.review_md(result)
        self.assertIn("# Changed-area review", markdown)
        self.assertIn("PCB-PAD-PAD", markdown)
        self.assertIn("Outside scope", markdown)

    def test_focused_output_is_smaller_than_full_lint(self):
        text = review_mod.review_text(self.result())
        full = findings_text(self.after, "info")
        self.assertLess(estimate_tokens(text), estimate_tokens(full))


class SilkClippingTests(unittest.TestCase):
    def scenes(self):
        items = [
            Item("fp-SW3", "footprint", "board", Box(8, 0, 10, 2), ref="SW3"),
            Item("silk-SW3", "silk", "board", Box(8.5, 0.5, 9.5, 1.5), layer="F.SilkS", parent="fp-SW3", text="SW3 silk"),
            Item("fp-H1", "footprint", "board", Box(11, 0, 13, 2), ref="H1"),
            Item("silk-H1", "silk", "board", Box(11.2, 0.5, 12.2, 1.5), layer="F.SilkS", parent="fp-H1", text="H1 silk"),
            Item("fp-F1", "footprint", "board", Box(8, 4, 10, 6), ref="F1"),
            Item("pad-F1", "pad", "board", Box(8.4, 4.5, 9.4, 5.5), layer="F.Cu", ref="F1", pin="1"),
        ]
        before = scene_with([], items)
        during = scene_with(
            [
                finding("PCB-SILK-PAD", ["silk-SW3", "silk-H1"], {"distance": 0.0}, (8.5, 0.5, 12.2, 1.5)),
                finding("PCB-TEXT-PAD", ["silk-SW3", "pad-F1"], {"distance": 0.0}, (8.4, 0.5, 9.5, 5.5)),
            ],
            items,
        )
        after = scene_with([], items)
        return before, during, after

    def test_clipping_is_new_then_resolved(self):
        before, during, after = self.scenes()
        newly = review_mod.review(before, during, refs=("SW3",))
        self.assertEqual([change.status for change in newly.in_scope], ["new", "new"])
        text = review_mod.review_text(newly)
        self.assertIn("H1 silk", text)
        self.assertIn("F1.1", text)

        cleared = review_mod.review(during, after, refs=("SW3",))
        self.assertEqual([change.status for change in cleared.in_scope], ["resolved", "resolved"])
        self.assertIn("resolved", review_mod.review_text(cleared, expand=True))


class TextOutputTests(unittest.TestCase):
    def test_status_order_and_outside_summary(self):
        before = scene_with(
            [
                finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.12}, (0, 0, 2, 1)),
                finding("PCB-PAD-PAD", ["a", "c"], {"clearance": 0.11}, (0, 0, 2, 1)),
            ],
            [pad("a", (0, 0, 1, 1), "SW3"), pad("b", (2, 0, 3, 1), "H1"), pad("c", (3, 0, 4, 1), "F1")],
        )
        after = scene_with(
            [
                finding("PCB-PAD-PAD", ["a", "b"], {"clearance": 0.08}, (0, 0, 2, 1)),
                finding("PCB-PAD-PAD", ["a", "c"], {"clearance": 0.09}, (0, 0, 2, 1)),
            ],
            [pad("a", (0, 0, 1, 1), "SW3"), pad("b", (2, 0, 3, 1), "H1"), pad("c", (3, 0, 4, 1), "F1")],
        )
        result = review_mod.review(before, after, refs=("SW3",))
        lines = review_mod.review_text(result).splitlines()
        self.assertTrue(lines[0].startswith("project"))
        self.assertIn("new 0", lines[2])
        self.assertIn("worsened 2", lines[2])


if __name__ == "__main__":
    unittest.main()
