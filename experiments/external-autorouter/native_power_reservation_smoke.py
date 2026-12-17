"""End-to-end Freerouting reservation regression with an independent KiCad refill."""
import argparse
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from kicad_scene.sexpr import child, child_all, parse
from native_power_path_smoke import write_boards
from power_path_guard import verify
from zone_refill_audit import audit

REGION = "2f439cc1-5f49-4638-97bd-8d03c5de5551"
NET, POWER = "GPIO", "+3V3"


def cli(*argv):
    result = subprocess.run(list(map(str, argv)), text=True, capture_output=True, check=False)
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {result.stdout}\n{result.stderr}")


def refill(kicad, board):
    out = board.with_suffix(".drc.json")
    cli(kicad, "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
        "-o", out, board)
    return json.loads(out.read_text())


def materialize(source_text, candidate):
    """Append only the test signal; preserve native objects and existing fill."""
    assert all(x["net"] == NET for x in candidate["tracks"] + candidate["vias"])
    assert candidate["tracks"] and len(candidate["vias"]) == 1
    pads = [pad for fp in child_all(parse(source_text), "footprint")
            for pad in child_all(fp, "pad")]
    def net_property(pad):
        node = child(pad, "net")
        if isinstance(node, list) and node[-1] == NET:
            return f'(net {node[1]})' if len(node) == 3 else f'(net "{node[1]}")'
        return None
    net = next(v for p in pads if (v := net_property(p)))
    copper = []
    for t in candidate["tracks"]:
        (ax, ay), (bx, by) = t["a"], t["b"]
        copper.append(f'(segment (start {ax} {ay}) (end {bx} {by}) '
                      f'(width {t["width_mm"]}) (layer "{t["layer"]}") {net})')
    for v in candidate["vias"]:
        x, y = v["at"]
        assert v["layers"] == ["F.Cu", "B.Cu"]
        copper.append(f'(via (at {x} {y}) (size {v["diameter_mm"]}) '
                      f'(drill {v["drill_mm"]}) (layers "F.Cu" "B.Cu") {net})')
    return source_text.rstrip()[:-1] + "\n".join(copper) + "\n)\n"


def run(kicad, freerouting, root):
    write_boards(root)
    baseline = root / "baseline.kicad_pcb"
    # Force a cross-layer route from opposite sides of the power trunk.
    baseline.write_text(baseline.read_text().replace('(layer "F.Cu") (at 4 4)',
                                                    '(layer "F.Cu") (at 4 12.6)'))
    # Same explicit fixture rules for Scene and both native runs.
    project = json.dumps({"board": {"design_settings": {"rules": {
        "min_clearance": .20, "min_copper_edge_clearance": .25,
        "min_hole_clearance": .20, "min_hole_to_hole": .25,
        "min_track_width": .20, "min_via_diameter": .50,
        "min_via_drill": .25, "min_via_annular_width": .10,
        "min_through_hole_diameter": .25,
    }}}})
    baseline.with_suffix(".kicad_pro").write_text(project)
    before_drc = refill(kicad, baseline)
    inp, spec, out, report = [root / f"{name}.json" for name in ("input", "intent", "out", "report")]
    cli(sys.executable, "-m", "kicad_scene", "route", baseline, "--prepare", "--preserve-fill", "-o", inp)
    spec.write_text(json.dumps({
        "schema": "pcb-route-board/1", "max_passes": 5,
        "protected_nets": [POWER], "reserve_power_regions": [REGION],
        "defaults": {"width_mm": .25, "via_diameter_mm": .6, "via_drill_mm": .3,
                     "max_vias": 1, "max_length_mm": 40},
    }))
    cli(sys.executable, "-m", "kicad_scene", "route", inp, "--intent", spec, "-o", out,
        "--report", report, "--freerouting", freerouting, "--freerouting-timeout", "60")
    routed = json.loads(out.read_text())
    summary = json.loads(report.read_text())
    assert summary["verification"]["status"] == "accepted", summary

    native_src = baseline.read_text()
    candidate = root / "native-routed.kicad_pcb"
    candidate.write_text(materialize(native_src, routed))
    candidate.with_suffix(".kicad_pro").write_text(project)
    after_drc = refill(kicad, candidate)
    assert baseline.read_text() == native_src
    assert len(before_drc["unconnected_items"]) == 1 and not after_drc["unconnected_items"]
    def findings(r):
        return sorted((x["severity"], x["type"], x["description"]) for x in r["violations"])
    assert findings(before_drc) == findings(after_drc)
    assert not any(x["severity"] == "error" for x in after_drc["violations"])
    change = audit(baseline, candidate, allowed_nets=[NET])
    assert change["status"] == "passed", change
    result = verify(baseline, candidate, zone_id=REGION, net=POWER, layer="B.Cu",
                    source=(3.5, 9), load_point=(20.5, 9), width_mm=2.5)
    assert result["status"] == "passed" and result["removed_mm2"] < 1e-6, result
    return {"added_tracks": len(routed["tracks"]), "added_vias": routed["vias"],
            "native_errors": 0, "native_unconnected": 0, "guard": result}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kicad-cli", default="kicad-cli")
    parser.add_argument("--freerouting", required=True)
    parser.add_argument("--evidence", type=Path, help="new directory for synthetic test artifacts")
    args = parser.parse_args()
    if args.evidence:
        args.evidence.mkdir()
        print(json.dumps(run(args.kicad_cli, args.freerouting, args.evidence), indent=2))
    else:
        with TemporaryDirectory(prefix="kicad-power-reservation-") as folder:
            print(json.dumps(run(args.kicad_cli, args.freerouting, Path(folder)), indent=2))
