"""Generate a synthetic shared-layer power reservation case (not a product board)."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from power_path_guard import verify
OCT = [(2,7),(8,7),(10,9),(14,9),(16,7),(22,7),(22,11),(16,11),(14,12),(10,12),(8,11),(2,11)]
# Local cut immediately after the pad escape is 3 mm wide at x=12.
POWER = "+3V3"
SIG = "GPIO"
def pad(ref, x, y, side, size, name, net):
    return f'''(footprint "Coupon:Terminal" (layer "{side}.Cu") (at {x} {y})
      (attr board_only exclude_from_pos_files exclude_from_bom)
      (property "Reference" "{ref}" (at 0 0) (layer "{side}.SilkS") hide (effects (font (size 1 1) (thickness 0.15))))
      (fp_rect (start {-size/2-.15} {-size/2-.15}) (end {size/2+.15} {size/2+.15})
        (stroke (width 0.05) (type default)) (fill none) (layer "{side}.CrtYd"))
      (pad "1" smd rect (at 0 0) (size {size} {size}) (layers "{side}.Cu" "{side}.Mask") (net {net} "{name}")))'''
def track(a,b,side):
    return f'(segment (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (width 0.25) (layer "{side}.Cu") (net 2))'
def path(pts,side):
    return '\n'.join(track(a,b,side) for a,b in zip(pts,pts[1:]) if a!=b)
def route():
    return f'''
    {path([(4,4),(12,4)],"F")}
    (via (at 12 4) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 2))
    {path([(12,4),(20,4)],"B")}'''
# y=9.15 via/trace clears same-board rules after refill, but takes a bite out of explicit power path.
def competing():
    return f'''
    {path([(4,4),(6.85,4),(12,9.15)],"F")}
    (via (at 12 9.15) (size 0.6) (drill 0.3) (layers "F.Cu" "B.Cu") (net 2))
    {path([(12,9.15),(12,4),(20,4)],"B")}'''
def write_boards(root):
    for name,signal in [("baseline",""),("notched",competing()),("reserved",route())]:
        (root / f"{name}.kicad_pcb").write_text(f'''(kicad_pcb (version 20240108) (generator test)
          (general (thickness 1.6))
          (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (36 "B.SilkS" user) (37 "F.SilkS" user) (46 "B.CrtYd" user) (47 "F.CrtYd" user) (44 "Edge.Cuts" user))
          (setup (pad_to_mask_clearance 0))
          (net 0 "") (net 1 "+3V3") (net 2 "GPIO")
          {pad("J1",3.5,9,"B",2,POWER,1)} {pad("J2",20.5,9,"B",2,POWER,1)}
          {pad("J3",4,4,"F",1.4,SIG,2)} {pad("J4",20,4,"B",1.4,SIG,2)}
          (gr_rect (start 0 0) (end 24 14) (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))
          (zone (net 1) (net_name "+3V3") (layer "B.Cu") (uuid 2f439cc1-5f49-4638-97bd-8d03c5de5551) (hatch edge 0.5)
            (connect_pads yes (clearance 0.25)) (min_thickness 0.2)
            (fill yes (thermal_gap 0.25) (thermal_bridge_width 0.3))
            (polygon (pts {" ".join(f"(xy {x} {y})" for x,y in OCT)})))
          {signal}
        )\n''')

def run(cli, root):
    write_boards(root)
    drc = {}
    for case in ("baseline", "notched", "reserved"):
        board = root / f"{case}.kicad_pcb"
        report = board.with_suffix(".json")
        subprocess.run([cli, "pcb", "drc", "--refill-zones", "--save-board",
                        "--format", "json", "-o", str(report), str(board)],
                       check=True, capture_output=True, text=True)
        drc[case] = json.loads(report.read_text())
    def warnings(record):
        return Counter((i["severity"], i["type"], i["description"])
                       for i in record["violations"])
    assert not any(i["severity"] == "error" for r in drc.values() for i in r["violations"]), drc
    assert warnings(drc["baseline"]) == warnings(drc["notched"]) == warnings(drc["reserved"])
    assert [len(r["unconnected_items"]) for r in drc.values()] == [1, 0, 0]
    assert all("GPIO" in i["description"]
               for i in drc["baseline"]["unconnected_items"][0]["items"])
    a = root / "baseline.kicad_pcb"
    cases = {case: verify(a, root / f"{case}.kicad_pcb",
                          zone_id="2f439cc1-5f49-4638-97bd-8d03c5de5551",
                          net="+3V3", layer="B.Cu", source=(3.5, 9),
                          load_point=(20.5, 9), width_mm=2.5)
             for case in ("notched", "reserved")}
    cut, clear = cases["notched"], cases["reserved"]
    assert cut["status"] == "rejected" and cut["candidate"]["connected"], cases
    assert cut["removed_mm2"] > 0.6, cases
    assert clear["status"] == "passed" and clear["removed_mm2"] < 1e-6, cases
    return cases


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    with TemporaryDirectory(prefix="kicad-power-coupon-") as folder:
        print(json.dumps(run(parser.parse_args().kicad_cli, Path(folder)), indent=2))
