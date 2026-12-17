"""The existence of copper-plane intent is a separate, optional routing gate."""
import copy
import json
import shutil

import pytest

from kicad_scene.cli import main
from kicad_scene.routing.native_input import prepare_native
from kicad_scene.routing.native_writeback import writeback
from kicad_scene.routing.plane_intent import (SCHEMA, check_route_preservation,
                                              review_native, review_projection)
from test_native_routing_input import _native

ZONE = "22033eb4-75c8-48dd-9397-2b32791754f6"
PLANE = {"role":"reference", "net":"B", "layer":"B.Cu", "zone_uuid":ZONE}


def _zone(src, filled):
    stored = '''(filled_polygon (layer "B.Cu") (pts (xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19)))''' if filled else ""
    s = src.read_text().rstrip()[:-1]
    src.write_text(s + f'''(zone (uuid "{ZONE}") (net 2) (net_name "B") (layer "B.Cu")
        (hatch edge 0.5) (connect_pads (clearance 0.2)) (min_thickness 0.2)
        (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
        (polygon (pts (xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19))) {stored}))''')


@pytest.mark.parametrize(("state","expected"), [
    ("no-zone","DECLARED_ZONE_NOT_FOUND_OR_AMBIGUOUS"),
    ("outline","REQUIRED_STORED_FILL_MISSING"),
    ("stored","STORED_FILL_PRESENT"),
])
def test_native_and_prepared_agree(tmp_path,state,expected):
    src = _native(tmp_path)
    if state != "no-zone":
        _zone(src,state == "stored")
    raw = prepare_native(src,preserve_fill=True)
    native = review_native(src,[PLANE])
    projected = review_projection(raw,[PLANE])
    assert native["requirements"] == projected["requirements"]
    assert native["requirements"][0]["status"] == expected
    assert not native["approval"]
    if state == "stored":
        assert review_projection(prepare_native(src),[PLANE])["status"] == "BLOCKED"


def test_null_declaration_blocks_before_preparing_or_routing(tmp_path,capsys):
    src = _native(tmp_path)
    declaration = tmp_path/"planes.json"
    declaration.write_text(json.dumps(dict(schema=SCHEMA,planes=[dict(PLANE,zone_uuid=None)])))
    prepared = tmp_path/"prepared.json"
    assert main(["route", str(src), "--prepare", "--preserve-fill", "--plane-intent", str(declaration),
                 "-o", str(prepared)]) == 2
    assert not prepared.exists()
    assert "MISSING_APPROVED_ZONE_DECLARATION" in capsys.readouterr().err
    raw = prepare_native(src)
    raw["native_plane_intent"] = json.loads(declaration.read_text())
    prepared.write_text(json.dumps(raw))
    route = tmp_path/"route.json"
    intent = tmp_path/"route-intent.json"
    intent.write_text(json.dumps(dict(schema="pcb-route-board/1")))
    assert main(["route",str(prepared),"--intent",str(intent),"-o",str(route)]) == 2
    assert not route.exists()
    assert "MISSING_APPROVED_ZONE_DECLARATION" in capsys.readouterr().err


def test_declared_scope_is_carried_and_checked_at_writeback(tmp_path,capsys):
    src = _native(tmp_path)
    _zone(src,True)
    declaration = tmp_path/"planes.json"
    declaration.write_text(json.dumps(dict(schema=SCHEMA,planes=[PLANE])))
    prepared = tmp_path/"prepared.json"
    assert main(["route",str(src),"--prepare","--preserve-fill","--plane-intent",str(declaration),
                 "-o",str(prepared)]) == 0
    raw = json.loads(prepared.read_text())
    assert raw["native_plane_intent"] == json.loads(declaration.read_text())
    assert check_route_preservation(raw,raw,[PLANE])["status"] == "NATIVE_REFILL_AND_PLANE_REVIEW_PENDING"
    changed = copy.deepcopy(raw)
    del changed["native_plane_intent"]
    with pytest.raises(ValueError,match="dropped or changed"):
        check_route_preservation(raw,changed,[PLANE])
    changed = copy.deepcopy(raw)
    changed["regions"][0]["connect_clearance"] += .1
    with pytest.raises(ValueError,match="definition changed"):
        check_route_preservation(raw,changed,[PLANE])
    out = tmp_path/"copy"/src.name
    out.parent.mkdir()
    shutil.copyfile(src.with_suffix(".kicad_pro"),out.with_suffix(".kicad_pro"))
    with pytest.raises(ValueError,match="explicit plane intent differs"):
        writeback(prepared,src,out,preserve_fill=True,required_planes=[dict(PLANE,role="power")])
    assert not out.exists()
    result = writeback(prepared,src,out,preserve_fill=True)
    assert result["native_plane_intent"]["status"] == "NATIVE_REFILL_AND_PLANE_REVIEW_PENDING"
    assert src.read_bytes() == out.read_bytes()


def test_post_refill_cli_no_tracks_only_substitution(tmp_path, capsys):
    src = _native(tmp_path)
    declaration = tmp_path/"planes.json"
    declaration.write_text(json.dumps(dict(schema=SCHEMA,planes=[PLANE])))
    report = tmp_path/"status.json"
    assert main(["plane-intent-check",str(src),"--intent",str(declaration),"-o",str(report)]) == 2
    assert json.loads(report.read_text())["native_zone_instances"] == 0
