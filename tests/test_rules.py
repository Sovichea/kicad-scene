import unittest

from kicad_scene import pagelayout, rules
from kicad_scene.geom import Box, Poly, Seg, rounded_rect
from kicad_scene.scene import Document, Item, Scene


def text(uid, box, value="X", kind="text"):
    return Item(uid, kind, "d", Box(*box), text=value, size=1.0, layer="schematic")


def pad(uid, cx, cy, width, height, net):
    poly = rounded_rect(cx, cy, width, height, 0.1)
    return Item(
        uid,
        "pad",
        "board",
        poly.box,
        layer="F.Cu,F.Mask",
        net=net,
        pin="1",
        prims=[poly],
        meta={"shape": "roundrect", "size": [width, height], "radius": 0.1, "angle": 0.0, "center": [cx, cy], "drill": 0.0},
    )


class SchematicRuleTests(unittest.TestCase):
    def test_text_overlap(self):
        scene = Scene("p", docs=[Document("d", "sheet", items=[text("a", (0, 0, 4, 1)), text("b", (1, 0, 5, 1))])])
        rules.lint(scene)
        self.assertEqual([finding.rule for finding in scene.findings], ["SCH-TEXT-TEXT"])

    def test_text_wire(self):
        wire = Item("w", "wire", "d", Box(0, 0, 10, 0), prims=[Seg((0, 0), (10, 0))], meta={"points": [[0, 0], [10, 0]]})
        scene = Scene("p", docs=[Document("d", "sheet", items=[text("a", (2, -0.4, 6, 0.4)), wire])])
        rules.lint(scene)
        self.assertIn("SCH-TEXT-WIRE", {finding.rule for finding in scene.findings})

    def test_dangling_wire(self):
        wire = Item("w", "wire", "d", Box(0, 0, 10, 0), prims=[Seg((0, 0), (10, 0))], meta={"points": [[0, 0], [10, 0]]})
        scene = Scene("p", docs=[Document("d", "sheet", items=[wire])])
        rules.lint(scene)
        self.assertEqual(sum(1 for finding in scene.findings if finding.rule == "SCH-WIRE-DANGLING"), 2)

    def test_hidden_power_pin_anchors_wire(self):
        wire = Item("w", "wire", "d", Box(0, 0, 10, 0), prims=[Seg((0, 0), (10, 0))], meta={"points": [[0, 0], [10, 0]]})
        pin = Item("p", "pin", "d", Box(0, 0, 0, 0), hidden=True, meta={"endpoint": [0, 0], "type": "power_in"})
        scene = Scene("p", docs=[Document("d", "sheet", items=[wire, pin])])
        rules.lint(scene)
        dangling = [finding for finding in scene.findings if finding.rule == "SCH-WIRE-DANGLING"]
        self.assertEqual(len(dangling), 1)
        self.assertEqual(dangling[0].measured["at"], [10.0, 0.0])

    def test_page_title_block_overlap(self):
        doc = Document("d", "sheet", paper=(297.0, 210.0), layout=pagelayout.default_layout("A4"))
        doc.items = [text("t", (180, 170, 200, 175))]
        scene = Scene("p", docs=[doc])
        rules.lint(scene)
        self.assertIn("SCH-PAGE-TITLE", {finding.rule for finding in scene.findings})

    def test_page_frame_overflow(self):
        doc = Document("d", "sheet", paper=(297.0, 210.0), layout=pagelayout.default_layout("A4"))
        doc.items = [text("t", (0, 0, 5, 5))]
        scene = Scene("p", docs=[doc])
        rules.lint(scene)
        self.assertIn("SCH-PAGE-FRAME", {finding.rule for finding in scene.findings})

    def test_page_layout_clean_item(self):
        doc = Document("d", "sheet", paper=(297.0, 210.0), layout=pagelayout.default_layout("A4"))
        doc.items = [text("t", (100, 100, 110, 105))]
        scene = Scene("p", docs=[doc])
        rules.lint(scene)
        self.assertFalse([finding for finding in scene.findings if finding.rule.startswith("SCH-PAGE-")])


class BoardRuleTests(unittest.TestCase):
    def test_pad_clearance(self):
        scene = Scene(
            "p",
            docs=[Document("b", "board", meta={"outline": [0, 0, 20, 20]}, items=[pad("a", 5, 5, 1, 1, "A"), pad("b", 6.1, 5, 1, 1, "B")])],
        )
        rules.lint(scene)
        self.assertEqual([finding.rule for finding in scene.findings], ["PCB-PAD-PAD"])
        self.assertAlmostEqual(scene.findings[0].measured["clearance"], 0.1, places=3)

    def test_silk_over_pad(self):
        silk = Item("s", "silk", "b", Box(4.5, 4.5, 5.5, 4.5), layer="F.SilkS", prims=[Seg((4.5, 4.5), (5.5, 4.5))])
        scene = Scene("p", docs=[Document("b", "board", items=[pad("a", 5, 5, 1, 1, "A"), silk])])
        rules.lint(scene)
        self.assertIn("PCB-SILK-PAD", {finding.rule for finding in scene.findings})

    def test_board_text_over_standalone_silk(self):
        poly = Poly(((0, 0), (4, 0), (4, 1), (0, 1)), closed=True)
        label = Item("t", "text", "b", poly.box, layer="F.SilkS", text="X", size=1.0, prims=[poly])
        silk = Item("s", "silk", "b", Box(0, 0.5, 4, 0.5), layer="F.SilkS", prims=[Seg((0, 0.5), (4, 0.5))])
        scene = Scene("p", docs=[Document("b", "board", items=[label, silk])])
        rules.lint(scene)
        self.assertIn("PCB-TEXT-SILK", {finding.rule for finding in scene.findings})

    def test_courtyard_overlap(self):
        first = Item("c1", "courtyard", "b", Box(0, 0, 2, 2), layer="F.CrtYd", parent="f1", prims=[rounded_rect(1, 1, 2, 2, 0.0)])
        second = Item("c2", "courtyard", "b", Box(1, 1, 3, 3), layer="F.CrtYd", parent="f2", prims=[rounded_rect(2, 2, 2, 2, 0.0)])
        scene = Scene("p", docs=[Document("b", "board", items=[first, second])])
        rules.lint(scene)
        self.assertIn("PCB-COURTYARD-OVERLAP", {finding.rule for finding in scene.findings})


if __name__ == "__main__":
    unittest.main()
