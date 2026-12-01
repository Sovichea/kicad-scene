import unittest

from kicad_scene.geom import (
    Box,
    Poly,
    Seg,
    circle_poly,
    dist_box_seg,
    dist_poly_poly,
    dist_seg_seg,
    point_in_poly,
    rotate,
    rounded_rect,
    segs_intersect,
)


class BoxTests(unittest.TestCase):
    def test_overlap(self):
        a = Box(0, 0, 10, 10)
        b = Box(8, 4, 20, 12)
        dx, dy, area = a.overlap(b)
        self.assertAlmostEqual(dx, 2)
        self.assertAlmostEqual(dy, 6)
        self.assertAlmostEqual(area, 12)
        self.assertEqual(a.overlap(Box(11, 0, 12, 1)), (0.0, 0.0, 0.0))

    def test_margin(self):
        a = Box(0, 0, 1, 1)
        self.assertTrue(a.intersects(Box(1.1, 0, 2, 1), margin=0.2))
        self.assertFalse(a.intersects(Box(1.3, 0, 2, 1), margin=0.2))


class SegmentTests(unittest.TestCase):
    def test_distance(self):
        self.assertAlmostEqual(dist_seg_seg(Seg((0, 0), (10, 0)), Seg((5, 2), (5, 5))), 2.0)
        self.assertAlmostEqual(dist_seg_seg(Seg((0, 0), (10, 0)), Seg((0, -2), (0, 2))), 0.0)

    def test_intersection(self):
        self.assertTrue(segs_intersect(Seg((0, 0), (10, 10)), Seg((0, 10), (10, 0))))
        self.assertFalse(segs_intersect(Seg((0, 0), (10, 0)), Seg((0, 1), (10, 1))))

    def test_box_segment(self):
        box = Box(0, 0, 2, 2)
        self.assertEqual(dist_box_seg(box, Seg((-5, 1), (5, 1))), 0.0)
        self.assertAlmostEqual(dist_box_seg(box, Seg((5, 1), (5, 5))), 3.0)


class PolyTests(unittest.TestCase):
    def test_rect_distance(self):
        a = rounded_rect(0, 0, 2, 2)
        b = rounded_rect(3, 0, 2, 2)
        self.assertAlmostEqual(dist_poly_poly(a, b), 1.0)

    def test_roundrect_contains(self):
        pad = rounded_rect(0, 0, 2, 1, 0.2)
        self.assertTrue(point_in_poly((0, 0), pad.points))
        self.assertFalse(point_in_poly((0, 0.6), pad.points))

    def test_circle(self):
        circle = circle_poly(0, 0, 1)
        self.assertTrue(point_in_poly((0, 0), circle.points))
        self.assertFalse(point_in_poly((0, -1.2), circle.points))

    def test_rotate(self):
        self.assertAlmostEqual(rotate((1, 0), 90)[0], 0, places=9)
        self.assertAlmostEqual(rotate((1, 0), 90)[1], -1, places=9)
        self.assertAlmostEqual(rotate((0, 1), 270)[0], -1, places=9)


if __name__ == "__main__":
    unittest.main()
