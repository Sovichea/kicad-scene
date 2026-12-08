"""Native schematic net classes and class-aware route defaults."""
import json

import pytest

from kicad_scene import connectivity
from kicad_scene.constraints import ConstraintResolver
from kicad_scene.routing import apply, normalize_branch_intent
from test_erc_connectivity import PASS, lib, make, symbol, wire, label
from test_routing_transaction import fixture, intent
from test_routing_constraints import bundle


def test_native_rule_area_and_directive(tmp_path):
    body = ""
    for i, name in enumerate(("A", "B", "C")):
        y = 10 * i + 10
        body += wire(0, y, 30, y, f"w{i}")
        body += symbol("P", f"R{i+1}", 0, y)
        body += label(name, 30, y)
    body += """(rule_area (uuid "area")
      (polyline (pts (xy 10 5) (xy 20 5) (xy 20 25) (xy 10 25) (xy 10 5))))
      (directive_label "" (shape round) (at 15 5 90) (uuid "d1")
        (property "Net Class" "SPI" (at 15 2 0)))
      (directive_label "" (shape round) (at 25 10 90) (uuid "d2")
        (property "Net Class" "Sensitive" (at 25 7 0)))"""
    sch = make(tmp_path, body, [lib("P", [PASS])])
    c = connectivity.resolve(sch, sch.stem)
    assert not c.unsupported, c.unsupported
    assert {n.name: set(n.netclasses) for n in c.nets} == {
        "A": {"SPI", "Sensitive"}, "B": {"SPI"}, "C": set(),
    }


def test_aggregate_class_properties(tmp_path):
    p = tmp_path / "test.kicad_pro"
    p.write_text(json.dumps({"net_settings": {
        "classes": [
            {"name": "Default", "clearance": .15, "track_width": .25,
             "via_diameter": .6, "via_drill": .3},
            {"name": "SPI", "priority": 2, "track_width": .2, "clearance": .18},
            {"name": "HV", "priority": 1, "clearance": .5},
        ],
        "netclass_assignments": {"SCLK": ["SPI", "HV"], "MOSI": "SPI"},
        "netclass_patterns": [{"pattern": "S*", "netclass": "SPI"}],
    }}))
    r = ConstraintResolver(p)
    assert r.netclass_members("SCLK") == ("HV", "SPI")
    assert r.netclass_members("MOSI") == ("SPI",)
    assert r.nominal_routing("SCLK") == {
        "clearance": .5, "track_width": .2, "via_diameter": .6, "via_drill": .3,
    }
    assert r.nominal_routing("other")["track_width"] == .25


def test_nominal_class_geometry_and_local_override():
    b = bundle()
    b["routing"]["nets"]["data"]["nominal"] = {
        "track_width": .25, "via_diameter": .7, "via_drill": .35,
    }
    board = apply(fixture(), b)
    req = intent(board)
    for key in ("width_mm", "via_diameter_mm", "via_drill_mm"):
        del req[key]
    r = normalize_branch_intent(board, req, b, board["constraints"])
    assert (r["width_mm"], r["via_diameter_mm"], r["via_drill_mm"]) == (.25, .7, .35)
    req["width_mm"] = .18
    assert normalize_branch_intent(board, req, b, board["constraints"])["width_mm"] == .18
    req["width_mm"] = .1
    with pytest.raises(ValueError, match="below"):
        normalize_branch_intent(board, req, b, board["constraints"])
    del req["width_mm"]
    board["constraints"]["net_nominal"]["data"]["track_width"] = .1
    with pytest.raises(ValueError, match="below"):
        normalize_branch_intent(board, req, b, board["constraints"])


def test_live_class_binding_uses_pin_partitions(tmp_path):
    from types import SimpleNamespace

    body = wire(0, 0, 20, 0, "w")
    body += symbol("P", "R1", 0, 0) + symbol("P", "R2", 20, 0)
    body += label("SIGNAL", 20)
    body += """(directive_label "" (at 10 0 90)
      (uuid "dir") (property "Net Class" "SPI" (at 10 -3 0)))"""
    sch = make(tmp_path, body, [lib("P", [PASS])], project={"net_settings": {
        "classes": [{"name": "Default"}, {"name": "SPI", "track_width": .3}],
    }})
    board = SimpleNamespace(parts=[{"id":"R1"},{"id":"R2"}], pads=[
        SimpleNamespace(net="different-pcb-name", terminal=True, part=ref, number="1")
        for ref in ("R1", "R2")])
    r = ConstraintResolver(sch.with_suffix(".kicad_pro"), board=board)
    assert not r.unsupported, r.unsupported
    assert r.netclass_members("different-pcb-name") == ("SPI",)
    assert r.nominal_routing("different-pcb-name")["track_width"] == .3
    board.pads.pop()
    r = ConstraintResolver(sch.with_suffix(".kicad_pro"), board=board)
    assert any("partition differs" in issue for issue in r.unsupported)
