"""Opt-in route-style proposal and fail-closed native verification."""
import importlib.util
from itertools import pairwise
import json
import math
from pathlib import Path

import pytest


def experiment(name):
    p=Path(__file__).parents[1]/"experiments"/"external-autorouter"/f"{name}.py"
    spec=importlib.util.spec_from_file_location(name,p)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def test_alternative_stations_are_unique_octilinear_and_length_neutral():
    code=experiment("alternating_jog_audit")
    paths=list(code.octilinear_routes((2.,3.),(8.,7.)))
    assert len(paths)==len(set(paths))==21
    for path in paths:
        assert path[0]==(2.,3.) and path[-1]==(8.,7.)
        assert sum(math.dist(u,v) for u,v in pairwise(path))==pytest.approx(2+4*math.sqrt(2))
        for a,b in pairwise(path):
            dx,dy=(abs(x-y) for x,y in zip(a,b))
            assert min(dx,dy)==0 or dx==pytest.approx(dy)


@pytest.fixture
def verification(tmp_path):
    audit=experiment("alternating_jog_audit")
    gate=experiment("route_style_gate")
    source,after,witness,db,da=[tmp_path/n for n in ("a.kicad_pcb","b.kicad_pcb","proof.json","base.json","final.json")]
    text=('(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal) (31 "B.Cu" signal)) (net 1 "/N")\n'
          '\t(segment (start 0 0) (end 1 0) (width .2) (layer "B.Cu") (net 1) (uuid "erase"))\n'
          '\t(via (at 1 0) (size .5) (drill .2) (layers "F.Cu" "B.Cu") (net 1) (uuid "keep"))\n)\n')
    source.write_text(text)
    report=dict(coordinate_units="mm",kicad_version="fixture",included_severities=[],ignored_checks=[],
                unconnected_items=[],schematic_parity=[],violations=[])
    db.write_text(json.dumps(report))
    da.write_text(json.dumps(report))
    change=dict(removed=["erase"],new=[(0,0),(1,0)],width_mm=.2,net="/N",layer="B.Cu")
    after.write_text(audit.materialize(text,change))
    assert text.splitlines()[2] in after.read_text()
    witness.write_text(json.dumps(dict(input_sha256=gate.digest(source),witnesses=[change])))
    return gate,(source,after,db,da,witness)


def test_accepts_exact_separate_native_result(verification):
    gate,paths=verification
    assert gate.validate(*paths)["added_tracks"]==1


@pytest.mark.parametrize(("mutation","error"),[
    ("wrong-base","exact audited input"),("via","fixed|footprint/via"),
    ("clearance","findings changed"),("open","opens or schematic parity"),
    ("changed-track","added track geometry"),
])
def test_gate_rejects_unrelated_changes(verification,mutation,error):
    gate,paths=verification
    src,after,_,drc,witness=paths
    if mutation=="wrong-base":
        witness.write_text(json.dumps(dict(input_sha256="wrong")))
    if mutation=="via":
        after.write_text(after.read_text().replace("(drill .2)","(drill .3)"))
    if mutation=="changed-track":
        after.write_text(after.read_text().replace("(end 1 0)","(end 2 0)"))
    if mutation in {"open","clearance"}:
        report=json.loads(drc.read_text())
        report["unconnected_items" if mutation=="open" else "violations"]=[{"new":"finding"}]
        drc.write_text(json.dumps(report))
    with pytest.raises(ValueError,match=error):
        gate.validate(*paths)
