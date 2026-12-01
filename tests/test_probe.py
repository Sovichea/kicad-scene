import math
import unittest

from kicad_scene import probe, rules, select
from kicad_scene.geom import Box, Poly
from kicad_scene.scene import Document, Item, Scene


def pad(uid, ref, cx, cy, width=1.0, height=1.0, layer="F.Cu", net="A"):
    points = (
        (cx - width / 2, cy - height / 2),
        (cx + width / 2, cy - height / 2),
        (cx + width / 2, cy + height / 2),
        (cx - width / 2, cy + height / 2),
    )
    poly = Poly(points, closed=True)
    return Item(uid, "pad", "board", poly.box, layer=layer, ref=ref, pin="1", net=net, prims=[poly], meta={"size": [width, height]})


def text(uid, ref, x, y):
    poly = Poly(((x, y), (x + 2, y), (x + 2, y + 1), (x, y + 1)), closed=True)
    return Item("text", "text", "board", poly.box, layer="F.SilkS", ref=ref, text="REF", prims=[poly], meta={"anchor": [x, y], "field": "Reference"})


def scene():
    footprint = Item("fp", "footprint", "board", Box(0, 0, 2, 2), layer="F.Cu", ref="U1", meta={"origin": [0, 0], "angle": 0.0})
    child = pad("p", "U1", 0.5, 0.5)
    child.parent = "fp"
    label = text("t", "U1", 0.2, 2.2)
    label.parent = "fp"
    obstacle = pad("ob", "R1", 10, 0.5, net="B")
    doc = Document("board", "board", items=[footprint, child, label, obstacle], meta={"outline": [-5, -5, 20, 10]})
    result = Scene("probe-test", docs=[doc])
    rules.lint(result, rules.Options(clearance=0.2))
    return result


def symbol_scene():
    from kicad_scene.geom import Seg

    symbol = Item(
        "sym",
        "symbol",
        "sheet",
        Box(8, 8, 12, 12),
        layer="schematic",
        angle=0.0,
        ref="U1",
        meta={"origin": [10, 10], "angle": 0.0, "lib_id": "test:U1"},
    )
    pin = Item(
        "pin",
        "pin",
        "sheet",
        Seg((10, 10), (12, 10)).box,
        layer="schematic",
        parent="sym",
        prims=[Seg((10, 10), (12, 10))],
        meta={"endpoint": [10, 10], "body_end": [12, 10], "name": "P1"},
    )
    field_poly = Poly(((7, 7), (9, 7), (9, 8), (7, 8)), closed=True)
    field = Item(
        "sym:Reference",
        "text",
        "sheet",
        field_poly.box,
        layer="schematic",
        text="U1",
        parent="sym",
        prims=[field_poly],
        meta={"anchor": [7, 7], "field": "Reference"},
    )
    doc = Document("sheet", "sheet", items=[symbol, pin, field])
    return Scene("symbol-probe", docs=[doc])


class ProbeTests(unittest.TestCase):
    def test_move_transforms_children_and_leaves_source_unchanged(self):
        source = scene()
        target = source.item("fp")
        before = source.item("p").box
        result = probe.probe(source, target, at=(10, 0.5), options=rules.Options(clearance=0.2))
        self.assertNotEqual(result.modified.item("p").box, before)
        self.assertEqual(source.item("p").box, before)
        self.assertEqual(result.label, "U1")
        self.assertIn("source files: unchanged", probe.probe_text(result))

    def test_rotation_transforms_child_geometry(self):
        source = scene()
        before = source.item("p").meta["center"] if "center" in source.item("p").meta else source.item("p").box.center
        result = probe.probe(source, source.item("fp"), rotation=90, options=rules.Options(clearance=0.2))
        after = result.modified.item("p").box.center
        self.assertNotEqual(after, before)

    def test_translation_introduces_finding_against_unchanged_neighbour(self):
        source = scene()
        result = probe.probe(source, source.item("fp"), at=(9.5, 0.5), options=rules.Options(clearance=0.2))
        self.assertEqual(result.counts["new"] + result.counts["worsened"], 1)
        self.assertEqual(result.geometry, "new or worsened supported findings")
        self.assertIn("U1", probe.probe_text(result))

    def test_text_translation(self):
        source = scene()
        target = next(item for item in source.items if item.kind == "text")
        result = probe.probe(source, target, at=(5, 5), options=rules.Options(clearance=0.2))
        self.assertNotEqual(result.modified.item(target.uid).box, target.box)
        self.assertEqual(target.box, result.original.item(target.uid).box)

    def test_rotation_uses_the_stored_footprint_angle(self):
        source = scene()
        footprint = source.item("fp")
        footprint.angle = 90.0
        footprint.meta["angle"] = 90.0
        before = source.item("p").box.center
        unchanged = probe.probe(source, footprint, rotation=90, options=rules.Options(clearance=0.2))
        self.assertEqual(unchanged.modified.item("p").box.center, before)
        rotated = probe.probe(source, footprint, rotation=180, options=rules.Options(clearance=0.2))
        self.assertNotEqual(rotated.modified.item("p").box.center, before)
        self.assertAlmostEqual(math.hypot(*rotated.modified.item("p").box.center), math.hypot(*before), places=6)

    def test_symbol_translation_updates_pin_and_field_metadata(self):
        source = symbol_scene()
        result = probe.probe(source, source.item("sym"), at=(13, 14))
        self.assertEqual(result.modified.item("pin").meta["endpoint"], [13.0, 14.0])
        self.assertEqual(result.modified.item("pin").meta["body_end"], [15.0, 14.0])
        self.assertEqual(result.modified.item("sym:Reference").meta["anchor"], [10.0, 11.0])

    def test_symbol_rotation_is_rejected_explicitly(self):
        source = symbol_scene()
        with self.assertRaisesRegex(probe.ProbeError, "symbol rotation"):
            probe.probe(source, source.item("sym"), rotation=90)

    def test_unsupported_kind_is_explicit(self):
        source = scene()
        zone = Item("z", "zone", "board", Box(0, 0, 1, 1))
        source.docs[0].items.append(zone)
        with self.assertRaises(probe.ProbeError):
            probe.probe(source, zone, at=(1, 1))

    def test_repeated_probe_does_not_mutate(self):
        source = scene()
        fingerprint = {item.uid: item.semantic_fingerprint() for item in source.items}
        probe.probe(source, source.item("fp"), at=(3, 3), rotation=45, options=rules.Options(clearance=0.2))
        probe.probe(source, source.item("fp"), at=(3, 3), rotation=45, options=rules.Options(clearance=0.2))
        self.assertEqual({item.uid: item.semantic_fingerprint() for item in source.items}, fingerprint)

    def test_resolve_field_reference(self):
        source = scene()
        self.assertEqual(select.resolve_item(source, "U1.Reference").uid, "text")


if __name__ == "__main__":
    unittest.main()
