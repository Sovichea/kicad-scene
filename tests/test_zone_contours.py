"""Regression tests for area-preserving native filled-polygon encoding."""
import pytest
from shapely.geometry import MultiPolygon, Point, Polygon, box
from shapely.geometry.polygon import orient
from shapely.ops import unary_union
from kicad_scene import zone_contours, zone_fill


@pytest.mark.parametrize("shape", [
    box(0, 0, 20, 20).difference(box(3, 3, 6, 6)),
    box(0, 0, 20, 20).difference(unary_union([box(3, 3, 6, 6), box(9, 3, 12, 6), box(15, 3, 18, 6)])),
    box(0, 0, 20, 20).difference(unary_union([Point(5, 5).buffer(1.3), Point(7, 7).buffer(1.2)])),
    Polygon([(0,0), (20,0), (20,20), (12,20), (12,9), (8,9), (8,20), (0,20)],
            holes=[[(1,2),(5,2),(5,5),(1,5)], [(14,2),(17,2),(17,5),(14,5)]]),
])
def test_contour_roundtrip_preserves_copper(shape):
    for sign in (-1, 1):
        original = orient(shape, sign=sign)
        encoded = zone_contours.encode(original)
        assert encoded == zone_contours.encode(original)
        restored = zone_contours.decode(encoded)
        assert restored.is_valid
        assert len(restored.interiors) == len(original.interiors)
        assert original.symmetric_difference(restored).area <= original.length * 1e-6
        for hole in original.interiors:
            assert not restored.covers(Polygon(hole).representative_point())


def test_islands_remain_separate():
    a = box(0, 0, 10, 10).difference(box(2, 2, 4, 4))
    b = box(11, 0, 20, 10).difference(box(13, 2, 15, 4))
    rows = zone_fill.serialize_geometry(MultiPolygon([a, b]), 'In1.Cu')
    assert len(rows) == 2
    assert all(r['layer'] == 'In1.Cu' for r in rows)
    restored = unary_union([zone_contours.decode(r['points']) for r in rows])
    assert restored.equals(MultiPolygon([a, b]))


def test_native_doubled_seam_has_no_physical_copper():
    # Native contour traverses the same bridge in both directions, through
    # a hole to a second enclosed hole. Both holes must remain non-copper.
    points = [(0,0),(10,0),(10,10),(0,10),(0,3), (2,3),(2,5),(5,5),
              (5,3),(2,3),(0,3)]
    expected = box(0,0,10,10).difference(box(2,3,5,5))
    restored = zone_contours.decode(points)
    assert restored.equals(expected)
    assert restored.geom_type == 'Polygon'
