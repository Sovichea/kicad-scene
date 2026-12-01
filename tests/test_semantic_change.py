import unittest

from kicad_scene import review
from kicad_scene.geom import Box, Poly
from kicad_scene.scene import Document, Item, Scene


def item(uid="pad", net="A", layer="F.Cu", points=((0, 0), (1, 0), (1, 1), (0, 1))):
    poly = Poly(tuple(points), closed=True)
    return Item(uid, "pad", "board", poly.box, layer=layer, net=net, ref="P1", prims=[poly])


def scene(*items):
    return Scene("p", docs=[Document("board", "board", items=list(items))])


class SemanticFingerprintTests(unittest.TestCase):
    def test_identical_items_match(self):
        self.assertEqual(item().semantic_fingerprint(), item().semantic_fingerprint())

    def test_net_change_is_detected(self):
        self.assertNotEqual(item(net="A").semantic_fingerprint(), item(net="B").semantic_fingerprint())

    def test_layer_change_is_detected(self):
        self.assertNotEqual(item(layer="F.Cu").semantic_fingerprint(), item(layer="B.Cu").semantic_fingerprint())

    def test_primitive_change_with_same_box_is_detected(self):
        first = item(points=((0, 0), (2, 0), (2, 2), (0, 2)))
        second = item(points=((0, 0), (2, 0), (1, 2), (0, 2)))
        self.assertEqual(first.box, second.box)
        self.assertNotEqual(first.semantic_fingerprint(), second.semantic_fingerprint())

    def test_json_roundtrip_preserves_fingerprint(self):
        original = item()
        restored = Item.from_dict(original.to_dict(full=True))
        self.assertEqual(original.semantic_fingerprint(), restored.semantic_fingerprint())

    def test_changed_ref_detects_net_change_without_movement(self):
        before = scene(item())
        after = scene(item(net="B"))
        result = review.review(before, after, changed_only=True)
        self.assertEqual(result.scope.changed_refs, frozenset({"P1"}))

    def test_changed_ref_detects_primitive_change_without_box_change(self):
        before = scene(item(points=((0, 0), (2, 0), (2, 2), (0, 2))))
        after = scene(item(points=((0, 0), (2, 0), (1, 2), (0, 2))))
        result = review.review(before, after, changed_only=True)
        self.assertEqual(result.scope.changed_refs, frozenset({"P1"}))


if __name__ == "__main__":
    unittest.main()
