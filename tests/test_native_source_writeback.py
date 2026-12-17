import hashlib
import json
import shutil

import pytest

from kicad_scene import sexpr
from kicad_scene.routing.native_input import prepare_native
from kicad_scene.routing.native_writeback import writeback
from test_native_routing_input import _native


@pytest.fixture
def package(tmp_path):
    source = _native(tmp_path)
    raw = prepare_native(source)
    raw["tracks"].append(dict(id="t", net="A", layer="F.Cu", a=[2,2], b=[10,2], width_mm=.2))
    raw["vias"].append(dict(id="v",net="A",layers=["F.Cu","B.Cu"],at=[3,2],diameter_mm=.6,drill_mm=.3))
    raw["regions"].append(dict(id="z",net="B",layer="B.Cu",
        shape=dict(kind="polygon",outer=[[2,3],[12,3],[12,9],[2,9]],holes=[]),
        pad_connection=1,fill_status="unfilled"))
    child = tmp_path / "candidate"
    child.mkdir()
    out = child / source.name
    shutil.copyfile(source.with_suffix(".kicad_pro"),out.with_suffix(".kicad_pro"))
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps(raw))
    return source,out,snapshot,raw


def test_add_only_copper_retains_native_prefix_and_embedded_objects(package):
    source,out,snapshot,_ = package
    before = source.read_bytes()
    result = writeback(snapshot,source,out)
    a,b=map(sexpr.parse_file,(source,out))
    assert b[:len(a)]==a and source.read_bytes()==before
    assert out.read_bytes().startswith(before[:-1])
    assert result["added"]=={"tracks":1,"vias":1,"regions":1}
    zone=b[-1]
    assert sexpr.value(zone,"net")=="2" and sexpr.value(zone,"net_name")=="B"
    assert not sexpr.child(zone,"filled_polygon")
    assert sexpr.value(sexpr.child(zone,"connect_pads"),"clearance")=="0.2"
    with pytest.raises(ValueError,match="new .kicad_pcb"):
        writeback(snapshot,source,out)


@pytest.mark.parametrize(("case","message"),[
    ("edited-geometry","source SHA-256"),("rebound-geometry","differs in pads|differs in parts"),
    ("edited-placement","differs in parts"),
    ("rule-change","stale native constraints"),("stale-json","stale native constraints"),
    ("edited-fixed-rules","differs in rules"),("sidecar-mismatch","companion"),
    ("region-holes","simple, hole-free polygon"),
])
def test_rejects_mismatch_without_creating_candidate(package,case,message):
    source,out,snapshot,raw=package
    if case in {"edited-geometry","rebound-geometry"}:
        source.write_text(source.read_text().replace("(at 2 2)","(at 3 2)",1))
        if case == "rebound-geometry":
            raw["native_source"]["sha256"] = hashlib.sha256(source.read_bytes()).hexdigest()
    if case=="edited-placement":
        raw["parts"][0]["origin"][0]+=1
    if case=="rule-change":
        p=source.with_suffix(".kicad_pro")
        context=json.loads(p.read_text())
        context["board"]["design_settings"]["rules"]["min_clearance"]=.35
        p.write_text(json.dumps(context))
        shutil.copyfile(p,out.with_suffix(".kicad_pro"))
    if case=="sidecar-mismatch":
        out.with_suffix(".kicad_pro").write_text("{}")
    if case=="stale-json":
        raw["constraints_fingerprint"]=raw["constraints"]["fingerprint"]="0"*64
    if case=="edited-fixed-rules":
        raw["rules"]["clearance_mm"]+=.05
    if case=="region-holes":
        raw["regions"][0]["shape"]["holes"]=[[[5,5],[6,5],[6,6],[5,6]]]
    snapshot.write_text(json.dumps(raw))
    with pytest.raises(ValueError,match=message):
        writeback(snapshot,source,out)
    assert not out.exists()


def test_numeric_spelling_compares_against_source_without_resigning_snapshot(package):
    source,out,snapshot,raw=package
    expected=raw["constraints_fingerprint"]
    # This field is genuinely zero in source, represented as an integer in this JSON.
    raw["project_context"]["board_rules"]["pad_to_mask_clearance"]=0
    snapshot.write_text(json.dumps(raw))
    assert writeback(snapshot,source,out)["constraints_fingerprint"]==expected
