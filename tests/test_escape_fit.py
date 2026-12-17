"""Read-only pad escape fit, with actual pinned board replays available on demand."""
import json
import os
from pathlib import Path

import pytest
from shapely.geometry import Point, box

from kicad_scene import constraints, pcb_model
from kicad_scene.routing.escape_fit import diagnose, inspect

LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu")


def via(name, kind, span, diameter, drill, **extra):
    return dict(id=name, type=kind, span=span, diameter_mm=diameter, drill_mm=drill, **extra)


def via_check(*options, at=None):
    return {"schema": "pcb-escape-fit/1", "ref": "U2", "via_checks": [
        dict(id="v1", pad="A1", at=[5.25, 5.25] if at is None else at, types=list(options))
    ]}


def trace(width, points=None, clearance=None):
    check = dict(id="t1", pad="A1", layer="F.Cu",
                 points=[[4.90, 5.25], [5.10, 5.25]] if points is None else points, width_mm=width)
    if clearance is not None:
        check["clearance_mm"] = clearance
    return {"schema": "pcb-escape-fit/1", "ref": "U2", "track_checks": [check]}


def fixture(tmp_path, *, diameter=.254, clearance=.082, nominal=.082, hard_min=.08):
    pads = []
    for number, x, y, n in (("A1", 4.5, 5, "sig"), ("A2", 5, 5, "A2"),
                            ("A3", 5, 5.5, "A3"), ("B2", 5.5, 5, "B2"), ("B3", 5.5, 5.5, "B3")):
        pads.append(pcb_model.Pad(
            f"U2:{number}", "U2", number, n, (x, y), ("F.Cu",), Point(x, y).buffer(diameter / 2),
            0., None, False, "smd", "circle", 0., (diameter, diameter)))
    rules = {"min_clearance": clearance, "min_track_width": hard_min}
    board = pcb_model.Board(tmp_path / "fit.kicad_pcb", "kicad", LAYERS, LAYERS,
                            tuple(p.net for p in pads), [{"id": "U2"}], pads, [], [], [], [], [],
                            box(0, 0, 10, 10), True, [], [], rules=rules)
    board.path.with_suffix(".kicad_pro").write_text(json.dumps({"net_settings": {
        "classes": [{"name": "DDR control", "track_width": nominal, "clearance": clearance}],
        "netclass_assignments": {"sig": ["DDR control"]},
    }}))
    return board, constraints.ConstraintResolver(board.path, board_rules=board.rules)


def test_microvia_vs_full_stack_fails_at_same_actual_location(tmp_path):
    b, r = fixture(tmp_path)
    spec = via_check(via("laser", "micro", ["F.Cu", "In1.Cu"], .254, .100),
                     via("through", "through", ["F.Cu", "B.Cu"], .300, .150))
    check = inspect(b, r, spec)["checks"][0]
    small, large = check["options"]
    assert check["status"] == small["status"] == "local-fit"
    assert large["status"] == "does-not-fit"
    assert small["maximum_diameter_mm"] == large["maximum_diameter_mm"] == pytest.approx(.289106781)
    assert small["local_copper_gap_mm"] == pytest.approx(.099553391)
    assert large["shortage_mm"] == pytest.approx(.010893219)
    assert large["limiting_pads"] == ["A2", "A3", "B2", "B3"]
    assert large["requested_diameter_mm"] == spec["via_checks"][0]["types"][1]["diameter_mm"] == .300


def test_netclass_width_reports_shortage_without_substitution(tmp_path):
    b, r = fixture(tmp_path, diameter=.230, clearance=.0889, nominal=.121)
    check = inspect(b, r, trace(.121))["checks"][0]
    assert check["net_class"] == "DDR control"
    assert check["native_class_nominal_width_mm"] == check["requested_width_mm"] == .121
    assert check["maximum_width_mm"] == .0922
    assert check["shortage_mm"] == .0288
    assert check["status"] == "does-not-fit"


def test_tangent_width_is_tight_not_an_acceptance(tmp_path):
    b, r = fixture(tmp_path)
    assert inspect(b, r, trace(.082))["status"] == "tight-fit"
    assert inspect(b, r, trace(.08, clearance=.083))["status"] == "tight-fit"


def test_clearance_floor_and_native_hard_minimum_are_independent(tmp_path):
    b, r = fixture(tmp_path, hard_min=.085)
    check = inspect(b, r, trace(.082))["checks"][0]
    assert check["local_capacity_below_hard_minimum"]
    assert "below" in " ".join(check["failures"])
    assert inspect(b, r, trace(.085, clearance=.11))["status"] == "does-not-fit"


def test_altered_land_only_on_declared_layer(tmp_path):
    b, r = fixture(tmp_path)
    spec = via_check(via("varied", "micro", ["F.Cu", "In1.Cu"], .254, .1,
                         layer_diameters_mm={"F.Cu": .30, "In1.Cu": .24}))
    option = inspect(b, r, spec)["checks"][0]["options"][0]
    assert option["status"] == "does-not-fit"
    assert option["limiting_layer"] == "F.Cu"
    assert option["requested_diameter_mm"] == .254
    assert option["required_dimension_at_limit_mm"] == .30


@pytest.mark.parametrize("options,match", [
    ([via("unknown", "vapor", ["F.Cu", "In1.Cu"], .25, .10)], "via type"),
    ([via("skip", "micro", ["F.Cu", "In2.Cu"], .25, .10)], "invalid micro span"),
    ([via("reverse", "micro", ["In1.Cu", "F.Cu"], .25, .10)], "stack order"),
    ([via("partial", "through", ["F.Cu", "In1.Cu"], .25, .10)], "invalid through span"),
    ([via("drill-large", "through", ["F.Cu", "B.Cu"], .25, .40)], "drill"),
    ([via("land-layer", "micro", ["F.Cu", "In1.Cu"], .25, .10,
          layer_diameters_mm={"In2.Cu": .25})], "declared span"),
])
def test_unrecognized_or_physically_invalid_options_fail_closed(tmp_path, options, match):
    b, r = fixture(tmp_path)
    with pytest.raises(ValueError, match=match):
        inspect(b, r, via_check(*options))


def test_circle_uses_actual_offset_copper_not_drill_anchor(tmp_path):
    b, r = fixture(tmp_path)
    a2 = next(p for p in b.pads if p.number == "A2")
    a2.drill_offset = (0., .020)
    a2.geometry = Point(5, 5.02).buffer(.127)
    check = inspect(b, r, trace(.082))["checks"][0]
    assert check["limiting_pad"] == "A2"
    assert check["maximum_width_mm"] == .042
    assert check["status"] == "does-not-fit"


def test_unsupported_pad_geometry_does_not_give_a_positive_result(tmp_path):
    b, r = fixture(tmp_path)
    b.pads[1].status = "bounded"
    check = inspect(b, r, trace(.080))["checks"][0]
    assert check["status"] == "unsupported"
    assert "U2.A2" in " ".join(check["unsupported"])


def test_unresolved_potentially_stricter_rule_not_ignored(tmp_path):
    b, r = fixture(tmp_path)
    r.rules.append(dict(name="Contextual threshold", kind="clearance", min=.15,
                        condition="A.insideCourtyard('U2')", layer="F.Cu"))
    check = inspect(b, r, trace(.080))["checks"][0]
    assert check["status"] == "unsupported"
    assert "Contextual threshold" in " ".join(check["unsupported"])
    r.rules[-1]["min"] = .081
    assert inspect(b, r, trace(.080))["status"] == "local-fit"


def test_board_outline_and_hard_layer_keepout(tmp_path):
    b, r = fixture(tmp_path)
    b.zones.append(pcb_model.Zone("K", None, ("In1.Cu",), box(5.1, 5.1, 5.4, 5.4),
                                  keepout={"vias": "not_allowed", "tracks": "not_allowed"}))
    micro = via("laser", "micro", ["F.Cu", "In1.Cu"], .254, .100)
    survey = inspect(b, r, via_check(micro))["checks"][0]["options"][0]
    assert survey["status"] == "does-not-fit"
    assert "In1.Cu" in " ".join(survey["failures"])
    assert inspect(b, r, trace(.08))["status"] == "local-fit"  # keepout not on this layer
    off = inspect(b, r, via_check(micro, at=[-.1, 8]))["checks"][0]["options"][0]
    assert "outline" in " ".join(off["failures"])


def test_ordinary_via_in_pad_rejected_even_on_same_net(tmp_path):
    b, r = fixture(tmp_path)
    micro = via("laser", "micro", ["F.Cu", "In1.Cu"], .254, .100)
    opt = inspect(b, r, via_check(micro, at=[4.5, 5.0]))["checks"][0]["options"][0]
    assert opt["status"] == "does-not-fit"
    assert "no via-in-pad waiver" in " ".join(opt["failures"])


def test_via_with_no_local_pad_copper_is_not_a_positive_result(tmp_path):
    b, r = fixture(tmp_path)
    buried = via("buried", "buried", ["In1.Cu", "In2.Cu"], .254, .100)
    opt = inspect(b, r, via_check(buried))["checks"][0]["options"][0]
    assert opt["status"] == "unsupported"
    assert "no measurable" in " ".join(opt["unsupported"])


def native_fixture(variable):
    path = os.getenv(variable)
    if not path:
        pytest.skip(f"set {variable} to opt in to pinned native fixture")
    return Path(path)


def test_antmicro_real_pinned_pad_geometry():
    board = native_fixture("KICAD_SCENE_ANTMICRO_ESCAPE_BOARD")
    original = board.read_bytes()
    spec = via_check(via("laser", "micro", ["F.Cu", "In1.Cu"], .254, .100),
                     via("through", "through", ["F.Cu", "B.Cu"], .300, .150),
                     at=[75.049999, 90.15])
    spec["via_checks"][0]["pad"] = "A26"
    check = diagnose(board, spec)["checks"][0]
    assert check["net_class"] == "Default"
    assert check["options"][0]["local_copper_gap_mm"] == pytest.approx(.099553391)
    assert [option["status"] for option in check["options"]] == ["local-fit", "does-not-fit"]
    assert check["options"][1]["shortage_mm"] == pytest.approx(.010893219)
    assert original == board.read_bytes()


def test_orangecrab_real_pinned_ddr_class():
    board = native_fixture("KICAD_SCENE_ORANGECRAB_ESCAPE_BOARD")
    spec = trace(.121, points=[[165.35, 97.900001], [165.55, 97.900001]])
    spec["ref"] = "U3"
    spec["track_checks"][0]["pad"] = "A2"
    check = diagnose(board, spec)["checks"][0]
    assert check["net_class"] == "DDR3_CTRL_LM1.0"
    assert check["limiting_pads"] == ["A3", "A4"]
    assert check["native_class_nominal_width_mm"] == .121
    assert check["maximum_width_mm"] == .0922
    assert check["shortage_mm"] == .0288
    assert check["status"] == "does-not-fit"
