import pytest
from kicad_scene import package_check, pair_audit


def qfp(name, pitch):
    n = ["footprint", name]
    for side in range(4):
        for i in range(16):
            x, y = 5.5, (i-7.5)*pitch
            for _ in range(side):
                x, y = -y, x
            n.append(["pad", str(side*16+i+1), "smd", "rect",
                      ["at", str(x), str(y)]])
    return n


def test_iec01_wrong_mcu_footprint():
    result = package_check.check_footprint("LQFP-64(10x10)", qfp("Package_QFP:LQFP-64_7x7mm_P0.4mm", .4), .5)
    assert result["status"] == "fail"
    assert result["actual"]["measured_pins"] == 64
    assert "QFP nominal body dimensions mismatch" in result["issues"]
    assert "measured pad pitch differs from supplier pitch" in result["issues"]


def test_qfp_correct_and_missing_evidence():
    footprint = qfp("Package_QFP:LQFP-64_10x10mm_P0.5mm", .5)
    assert package_check.check_footprint("LQFP-64(10x10)", footprint, .5)["status"] == "pass"
    assert package_check.check_footprint("LQFP-64(10x10)", footprint)["status"] == "incomplete"
    assert package_check.check_footprint("SOIC-8", footprint)["status"] == "incomplete"
    assert package_check.check_footprint("LQFP-64(10x10)", qfp("LQFP-64_10x10mm_P0.5mm", .4), .5)["status"] == "fail"


def pair_fixture():
    pads, tracks = [], []
    for net, y in (("P", 1), ("N", 2)):
        for suffix, x in (("a", 1), ("b", 5)):
            pads.append({"id": net+suffix, "net": net, "layers": ["F.Cu"],
                         "shape": {"kind": "rect", "bounds": [x-.2, y-.2, x+.2, y+.2]}})
        tracks.append({"net": net, "layer": "F.Cu", "a": [1,y], "b": [5,y], "width_mm": .15})
    board = {"schema": "pcb-geometry/1", "units": "mm", "layers": ["F.Cu","In1.Cu"],
             "pads": pads, "tracks": tracks, "vias": [], "regions": []}
    intent = {"schema": "pcb-pair-audit/1", "pairs": [{"name": "P/N", "layer": "F.Cu",
              "positive": [{"net":"P","from":"Pa","to":"Pb"}],
              "negative": [{"net":"N","from":"Na","to":"Nb"}],
              "max_skew_mm": .5, "min_spacing_mm": .15}]}
    return board, intent


def test_pair_clean_open_and_reference_incomplete():
    board, intent = pair_fixture()
    assert pair_audit.audit(board,intent)["status"] == "pass"
    intent["pairs"][0]["reference"] = {"layer":"In1.Cu","net":"GND","max_uncovered_mm":0}
    assert pair_audit.audit(board,intent)["status"] == "incomplete"
    board["tracks"].pop()
    assert pair_audit.audit(board,intent)["status"] == "fail"


def test_pair_skew_and_spacing():
    board, intent = pair_fixture()
    board["tracks"].pop()
    for a,b in (([1,2],[1,4]),([1,4],[5,4]),([5,4],[5,2])):
        board["tracks"].append({"net":"N","layer":"F.Cu","a":a,"b":b,"width_mm":.15})
    report = pair_audit.audit(board,intent)
    assert report["status"] == "fail"
    assert report["pairs"][0]["skew_mm"] == pytest.approx(4)
    board, intent = pair_fixture()
    intent["pairs"][0]["min_spacing_mm"] = 0.9
    assert pair_audit.audit(board,intent)["status"] == "fail"


def test_package_check_authored_board_before_routing(tmp_path):
    import json
    name = "LQFP-64_7x7mm_P0.4mm"
    board = {"schema":"pcb-geometry/1","parts":[
        {"id":"U1","footprint":"Package_QFP:"+name,
         "footprint_native":'(footprint "'+name+'")'}]}
    source = tmp_path/"board.json"
    source.write_text(json.dumps(board))
    procurement = tmp_path/"parts.csv"
    procurement.write_text("Reference,Package,Footprint,LCSC Part Number,Pitch mm\n"
                           "U1,LQFP-64(10x10),Package_QFP:"+name+",C2829307,0.5\n")
    assert package_check.audit(source,procurement)["status"] == "fail"
    del board["parts"][0]["footprint_native"]
    source.write_text(json.dumps(board))
    assert package_check.audit(source,procurement)["status"] == "incomplete"
