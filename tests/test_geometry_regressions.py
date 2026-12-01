import unittest

from kicad_scene import rules
from kicad_scene.geom import Box, Poly, Seg, rounded_rect, transform_point
from kicad_scene.scene import Document, Item, Scene


def edge_item(points):
    prims = [Seg(points[i], points[(i + 1) % len(points)]) for i in range(len(points))]
    box = prims[0].box
    for prim in prims[1:]:
        box = box.union(prim.box)
    return Item("edge", "edge", "board", box, layer="Edge.Cuts", prims=prims)


def track(uid, a, b, layer="F.Cu", width=0.2):
    seg = Seg(a, b, width)
    return Item(uid, "track", "board", seg.box, layer=layer, prims=[seg], meta={"width": width})


def pad(uid, cx, cy, width=1.0, height=1.0, angle=0.0, layer="F.Cu"):
    poly = rounded_rect(cx, cy, width, height, 0.0, angle, segments=8)
    return Item(uid, "pad", "board", poly.box, layer=layer, prims=[poly], meta={"size": [width, height], "angle": angle, "shape": "rect"})


def keepout(points, layer="F.Cu", restrictions=None):
    poly = Poly(tuple(points), closed=True)
    return Item(
        "keepout",
        "keepout",
        "board",
        poly.box,
        layer=layer,
        prims=[poly],
        meta={"keepout": restrictions or {"tracks": "not_allowed", "pads": "not_allowed", "vias": "not_allowed"}, "layers": [layer]},
    )


def board(items, loops, outline=None):
    doc = Document("board", "board", items=list(items), meta={"outline_loops": loops})
    if outline:
        doc.meta["outline"] = list(outline)
        doc.meta["size"] = [outline[2] - outline[0], outline[3] - outline[1]]
    scene = Scene("test", docs=[doc])
    rules.lint(scene)
    return scene


RECT = [{"role": "outer", "points": [(0, 0), (10, 0), (10, 10), (0, 10)]}]
L_SHAPE = [{"role": "outer", "points": [(0, 0), (10, 0), (10, 10), (5, 10), (5, 5), (0, 5)]}]
HOLE = [
    {"role": "outer", "points": [(0, 0), (10, 0), (10, 10), (0, 10)]},
    {"role": "hole", "points": [(4, 4), (6, 4), (6, 6), (4, 6)]},
]


class GeometryRegressionTests(unittest.TestCase):
    def test_track_crosses_keepout_with_endpoints_outside(self):
        scene = board([keepout([(4, 4), (6, 4), (6, 6), (4, 6)]), track("t", (0, 5), (10, 5))], RECT)
        self.assertEqual([finding.rule for finding in scene.findings], ["PCB-KEEPOUT"])

    def test_keepout_ignores_incompatible_layer(self):
        scene = board(
            [keepout([(4, 4), (6, 4), (6, 6), (4, 6)]), track("t", (0, 5), (10, 5), layer="B.Cu")],
            RECT,
        )
        self.assertNotIn("PCB-KEEPOUT", {finding.rule for finding in scene.findings})

    def test_copper_inside_cutout(self):
        scene = board([edge_item([(0, 0), (10, 0), (10, 10), (0, 10)]), pad("p", 5, 5, 0.8, 0.8)], HOLE)
        self.assertIn("PCB-COPPER-EDGE", {finding.rule for finding in scene.findings})

    def test_object_outside_concave_outline(self):
        outside = board([edge_item([(0, 0), (10, 0), (10, 10), (0, 10)]), track("t", (1, 8), (2, 8))], L_SHAPE)
        self.assertIn("PCB-COPPER-EDGE", {finding.rule for finding in outside.findings})
        inside = board([edge_item([(0, 0), (10, 0), (10, 10), (0, 10)]), track("t", (1, 1), (2, 1))], L_SHAPE)
        self.assertNotIn("PCB-COPPER-EDGE", {finding.rule for finding in inside.findings})

    def test_rotated_pads_with_overlapping_boxes_but_separated_geometry(self):
        first = pad("a", 0, 0, 2.0, 0.2, 45)
        second = pad("b", 1.0, 0, 2.0, 0.2, 45)
        self.assertTrue(first.box.intersects(second.box))
        scene = board([first, second], RECT)
        self.assertNotIn("PCB-PAD-PAD", {finding.rule for finding in scene.findings})

    def test_rotated_text_with_overlapping_boxes_but_separated_quads(self):
        def label(uid, center):
            local = [(-1, -0.1), (1, -0.1), (1, 0.1), (-1, 0.1)]
            points = tuple(transform_point(point, center, 45) for point in local)
            return Item(
                uid,
                "text",
                "board",
                Box.from_points(points),
                layer="F.SilkS",
                text=uid,
                size=1.0,
                meta={"corners": points},
            )

        first, second = label("A", (0, 0)), label("B", (1.0, 0))
        self.assertTrue(first.box.intersects(second.box))
        scene = board([first, second], RECT)
        self.assertNotIn("PCB-TEXT-TEXT", {finding.rule for finding in scene.findings})

        overlapping = board([label("A", (0, 0)), label("B", (0.1, 0))], RECT)
        self.assertIn("PCB-TEXT-TEXT", {finding.rule for finding in overlapping.findings})

    def test_incompatible_layers_do_not_collide(self):
        scene = board([track("a", (2, 2), (8, 2), "F.Cu"), track("b", (2, 2.1), (8, 2.1), "B.Cu")], RECT)
        self.assertNotIn("PCB-TRACK-TRACK", {finding.rule for finding in scene.findings})

    def test_blind_via_layer_applicability(self):
        via = Item(
            "via",
            "via",
            "board",
            Box.around(5, 5, 0.25),
            layer="F.Cu,In1.Cu",
            prims=[rounded_rect(5, 5, 0.5, 0.5, 0.25)],
            meta={"size": 0.5, "drill": 0.2, "at": [5, 5], "layers": ["F.Cu", "In1.Cu"]},
        )
        scene = board([via, track("b", (4, 5.4), (6, 5.4), "B.Cu")], RECT)
        self.assertNotIn("PCB-TRACK-VIA", {finding.rule for finding in scene.findings})
        scene = board([via, track("a", (4, 5.4), (6, 5.4), "F.Cu")], RECT)
        self.assertIn("PCB-TRACK-VIA", {finding.rule for finding in scene.findings})


if __name__ == "__main__":
    unittest.main()
