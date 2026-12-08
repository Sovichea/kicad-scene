"""Read-only topology and geometry screening."""
from copy import deepcopy
import xml.etree.ElementTree as ET

import pytest

from kicad_scene.routing.planning import analyze, render_svg
from test_routing_transaction import fixture, rect


def test_order_and_corridor_screen():
    board=fixture()
    board["nets"]=["P"+str(i) for i in range(5)]
    board["pads"]=[]
    for part,x in (("X0",201),("X1",209)):
        order=range(5) if part=="X0" else [1,0,4,3,2]
        for i, n in enumerate(order):
            y=301+i
            board["pads"].append({"id":f"{part}:{i}","part":part,"pin":str(i+1),
                "at":[x,y],"net":f"P{n}","shape":rect([x-.2,y-.2,x+.2,y+.2]),
                "drill_mm":0,"plated":False,"layers":["upper"]})
    board["constraints"]={"net_nominal":{n:{"track_width":.25} for n in board["nets"]}}
    before=deepcopy(board)
    report=analyze(board)
    assert len(report["groups"])==1
    group=report["groups"][0]
    assert group["order_inversions"]==4
    assert group["corridor_lower_bound_mm"]["upper"]==pytest.approx(2.15)
    assert not group["length_matching_inferred"]
    assert group["ordered_group_size_supported"]
    assert board==before
    assert ET.fromstring(render_svg(board,report)).tag.endswith("svg")
    board["parts"][0]["origin"][0]+=.1
    with pytest.raises(ValueError,match="stale"):
        render_svg(board,report)
