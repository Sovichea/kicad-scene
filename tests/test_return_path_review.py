from shapely.geometry import LineString, box
from shapely.ops import unary_union

from kicad_scene.return_path_review import _intervals, review


def test_connected_plane_slit_has_local_gap():
    connected = unary_union([box(0, 0, 10, 10).difference(box(4, 0, 6, 6))])
    assert connected.geom_type == "Polygon"
    [gap] = _intervals(LineString([(9, 2), (1, 2)]), connected)
    assert gap["route_distance_interval_mm"] == [3., 5.]
    assert gap["start_xy_mm"] == [6., 2.]
    assert gap["end_xy_mm"] == [4., 2.]


def test_hole_is_not_filled_and_off_trace_slot_is_not_a_gap():
    reference = box(0, 0, 10, 10).difference(box(4, 4, 6, 6))
    assert len(_intervals(LineString([(1, 5), (9, 5)]), reference)) == 1
    assert _intervals(LineString([(1, 3), (9, 3)]), reference) == []


def test_undeclared_or_wrong_digest_cannot_review(tmp_path):
    pcb = tmp_path / "test.kicad_pcb"
    pcb.write_text("this must not be parsed")
    assert review(pcb, {})["status"] == "BLOCKED_DESIGN_METADATA"
    intent = {"schema": "pcb-return-path-witness/1", "candidate_sha256": "0" * 64,
              "native_refill_provenance": "test", "spans": [{}]}
    assert review(pcb, intent)["status"] == "BLOCKED_GEOMETRY"


def test_no_copper_is_not_zero_length():
    reference = box(0, 0, 1, 1)
    [gap] = _intervals(LineString([(3, 3), (6, 7)]), reference)
    assert gap["length_mm"] == 5.
