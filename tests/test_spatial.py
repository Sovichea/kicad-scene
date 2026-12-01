import unittest

from kicad_scene import select, spatial
from kicad_scene.geom import Box, Poly, Seg, rounded_rect
from kicad_scene.scene import Document, Item, Scene


def pad(uid, ref, cx, cy, width=1.0, height=1.0, layer="F.Cu"):
    poly = rounded_rect(cx, cy, width, height, 0.0, 0.0, segments=8)
    return Item(uid, "pad", "board", poly.box, layer=layer, ref=ref, pin="1", prims=[poly], meta={"size": [width, height], "angle": 0.0})


def edge(points):
    prims = [Seg(points[index], points[(index + 1) % len(points)]) for index in range(len(points))]
    box = prims[0].box
    for prim in prims[1:]:
        box = box.union(prim.box)
    return Item("edge", "edge", "board", box, layer="Edge.Cuts", prims=prims)


def board(items, loops):
    doc = Document(
        "board",
        "board",
        items=list(items),
        meta={
            "outline": [0, 0, 20, 20],
            "outline_loops": loops,
            "outline_closed": True,
        },
    )
    return Scene("test", docs=[doc])


RECT = [{"role": "outer", "points": [(0, 0), (20, 0), (20, 20), (0, 20)]}]


class SpatialTests(unittest.TestCase):
    def setUp(self):
        self.target = pad("target", "T1", 5, 5)
        self.items = [
            self.target,
            pad("a", "A", 8, 5),
            pad("b", "B", 10, 5),
            pad("c", "C", 5, 9),
            pad("hidden", "H", 6, 5, layer="B.Cu"),
        ]
        self.scene = board(self.items, RECT)

    def test_nearest_order_and_distance(self):
        neighbors = spatial.nearest(self.scene, self.target, limit=3)
        self.assertEqual([entry.item.ref for entry in neighbors], ["H", "A", "C"])
        self.assertAlmostEqual(neighbors[0].distance, 0.0, places=3)
        self.assertAlmostEqual(neighbors[1].distance, 2.0, places=3)
        self.assertAlmostEqual(neighbors[2].distance, 3.0, places=3)

    def test_nearest_layer_and_kind_filters(self):
        neighbors = spatial.nearest(self.scene, self.target, layers=("B.Cu",))
        self.assertEqual([entry.item.ref for entry in neighbors], ["H"])
        neighbors = spatial.nearest(self.scene, self.target, kinds=("edge",))
        self.assertEqual(neighbors, [])

    def test_measure_is_analytical(self):
        result = spatial.measure(self.target, self.items[1])
        self.assertAlmostEqual(result["distance"], 2.0, places=4)
        self.assertEqual(result["unit"], "mm")
        self.assertFalse(result["approximate"])
        self.assertIsNotNone(result["closest_points"])
        self.assertAlmostEqual(result["closest_points"][0][0], 5.5, places=3)
        self.assertAlmostEqual(result["closest_points"][1][0], 7.5, places=3)

    def test_resolve_item_prefers_structure(self):
        footprint = Item("fp", "footprint", "board", Box(0, 0, 2, 2), ref="U1")
        symbol = Item("sym", "symbol", "sheet", Box(0, 0, 3, 3), ref="U1")
        scene = board([footprint, symbol, pad("p", "U1", 1, 1)], RECT)
        self.assertEqual(select.resolve_item(scene, "U1").uid, "fp")
        self.assertEqual(select.resolve_item(scene, "U1.1").uid, "p")

    def test_space_candidates_are_valid_and_clear(self):
        candidates, checked = spatial.space(
            self.scene,
            self.target,
            radius=8,
            width=1,
            height=1,
            layer="F.SilkS",
            clearance=0.2,
            limit=5,
        )
        self.assertGreater(checked, 0)
        self.assertTrue(candidates)
        for candidate in candidates:
            self.assertGreaterEqual(candidate.clearance, 0.2 - 1e-6)
            self.assertGreaterEqual(candidate.x, 0.5)
            self.assertLessEqual(candidate.x, 19.5)
            self.assertGreaterEqual(candidate.y, 0.5)
            self.assertLessEqual(candidate.y, 19.5)

    def test_space_is_deterministic(self):
        first = spatial.space(self.scene, self.target, radius=8, width=1, height=1, layer="F.SilkS")
        second = spatial.space(self.scene, self.target, radius=8, width=1, height=1, layer="F.SilkS")
        self.assertEqual(first, second)

    def test_impossible_space_has_no_candidates(self):
        candidates, checked = spatial.space(
            self.scene,
            self.target,
            radius=8,
            width=30,
            height=1,
            layer="F.SilkS",
        )
        self.assertEqual(candidates, [])
        self.assertGreater(checked, 0)

    def test_space_avoids_board_hole(self):
        loops = [
            {"role": "outer", "points": [(0, 0), (20, 0), (20, 20), (0, 20)]},
            {"role": "hole", "points": [(10, 5), (18, 5), (18, 15), (10, 15)]},
        ]
        scene = board([self.target, pad("a", "A", 2, 5)], loops)
        candidates, _ = spatial.space(scene, self.target, radius=10, width=1, height=1, layer="F.SilkS", limit=20)
        for candidate in candidates:
            self.assertFalse(10 <= candidate.x <= 18 and 5 <= candidate.y <= 15)


if __name__ == "__main__":
    unittest.main()
