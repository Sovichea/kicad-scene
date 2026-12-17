"""The feedback loop may sandbox search; only native DRC accepts a candidate."""
from copy import deepcopy
from pathlib import Path
import sys

import pytest
from shapely.geometry import Point
from shapely.ops import unary_union

from kicad_scene.routing.geometry import shape

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "experiments/external-autorouter"))
from native_zone_feedback import derive_guards  # noqa: E402


def example():
    region = dict(id="native-zone:F.Cu", layer="F.Cu", net="+3V3", fill_status="stored",
                  fills=[dict(shape=dict(kind="rect", bounds=[3, 0, 7, 20]))])
    frozen = dict(tracks=[], vias=[], pads=[], regions=[region], keepouts=[])
    failed = deepcopy(frozen)
    failed["tracks"].append(dict(id="new-track", net="SIG", layer="F.Cu",
                                 a=[2, 4], b=[8, 4], width_mm=.15))
    native = {"violations":[dict(type="clearance", severity="error",
             description="Clearance violation (zone clearance 0.2500 mm; actual 0.0000 mm)",
             items=[dict(uuid="native-zone", pos=dict(x=99,y=99)),
                    dict(uuid="new-track",pos=dict(x=2,y=4))])]}
    return frozen,failed,native


def test_only_local_filled_copper_for_new_target_track():
    frozen,failed,native = example()
    before = deepcopy(frozen)
    guards,evidence = derive_guards(frozen,failed,{"violations":[]},native,{"SIG"})
    assert frozen == before
    assert len(evidence) == 1 and evidence[0]["clearance_mm"] == .25
    assert all(p["layers"] == ["F.Cu"] for p in guards)
    result = unary_union([shape(p["shape"]) for p in guards])
    assert result.covers(Point(2.8,4)) and not result.covers(Point(4,12))


@pytest.mark.parametrize("change", ["old", "track-uuid", "zone-uuid", "unfilled",
                                   "other-layer", "nonprotected", "unrelated"])
def test_does_not_guard_unsupported_or_unrelated_findings(change):
    frozen,failed,native = example()
    baseline = {"violations":[]}
    if change == "old":
        baseline = native
    elif change == "track-uuid":
        native["violations"][0]["items"][1]["uuid"] = "unknown"
    elif change == "zone-uuid":
        native["violations"][0]["items"][0]["uuid"] = "wrong-zone"
    elif change == "unfilled":
        frozen["regions"][0]["fill_status"] = failed["regions"][0]["fill_status"] = "unfilled"
    elif change == "other-layer":
        failed["tracks"][0]["layer"] = "B.Cu"
    elif change == "nonprotected":
        frozen["regions"][0]["net"] = failed["regions"][0]["net"] = "OTHER"
    elif change == "unrelated":
        native["violations"][0]["type"] = "items_not_allowed"
    assert derive_guards(frozen,failed,baseline,native,{"SIG","OTHER"}) == ([], [])


def test_rejects_existing_footprint_or_zone_change():
    frozen,failed,native = example()
    failed["regions"][0]["net"] = "new copper"
    with pytest.raises(ValueError, match="changed baseline regions"):
        derive_guards(frozen,failed,{"violations":[]},native,{"SIG"})
