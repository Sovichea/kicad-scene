"""Differential validation against KiCad's native PCB DRC.

The standalone engine is always the primary result.  Native KiCad is optional
and used only as an oracle.  Numeric defects are injected into temporary copies
so checked-in boards and projects are never modified.
"""
from __future__ import annotations

import argparse
from collections import Counter
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

from kicad_scene import drc, native, pcb_model, project

NATIVE_KEY = {
    "DRC-TRACK-WIDTH": "track_width",
    "DRC-VIA-DIAMETER": "via_diameter",
    "DRC-VIA-DRILL": "drill_out_of_range",
    "DRC-VIA-ANNULAR": "annular_width",
    "DRC-HOLE-SIZE": "drill_out_of_range",
    "DRC-PTH-ANNULAR": "annular_width",
    "DRC-HOLE-HOLE": "hole_to_hole",
    "DRC-HOLE-COPPER": "hole_clearance",
    "DRC-CLEARANCE": "clearance",
    "DRC-COPPER-EDGE": "copper_edge_clearance",
    "DRC-SHORT": "shorting_items",
    "DRC-OPEN": "unconnected",
    "DRC-SILK-PAD": "silk_over_copper",
    "DRC-KEEPOUT": "items_not_allowed",
}


def iter_nodes(text, tag):
    pattern = re.compile(r"\(" + re.escape(tag) + r"(?=[\s)])")
    for match in pattern.finditer(text):
        start = match.start()
        depth = 0
        quoted = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
                continue
            if char == '"':
                quoted = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    yield start, index + 1, text[start:index + 1]
                    break


def replace_first(text, tag, pattern, replacement):
    for start, end, node in iter_nodes(text, tag):
        changed, count = re.subn(pattern, replacement, node, count=1)
        if count:
            return text[:start] + changed + text[end:]
    return text


def append_node(text, node):
    position = text.rfind(")")
    return text[:position] + "\n" + node + "\n" + text[position:]


def net_of(node):
    match = re.search(r'\(net\s+(?:\d+\s+)?"([^"]*)"\)', node)
    return match.group(1) if match else ""


def uuid_of(node):
    match = re.search(r'\(uuid\s+"([^"]+)"\)', node)
    return match.group(1) if match else ""


def replace_node(text, tag, wanted_uuid, pattern, replacement):
    for start, end, node in iter_nodes(text, tag):
        if uuid_of(node) != wanted_uuid:
            continue
        changed, count = re.subn(pattern, replacement, node, count=1)
        if count:
            return text[:start] + changed + text[end:]
    return text


def remove_net_nodes(text, net):
    for tag in ("segment", "arc", "via"):
        spans = [(start, end) for start, end, node in iter_nodes(text, tag)
                 if net_of(node) == net]
        for start, end in reversed(spans):
            text = text[:start] + text[end:]
    return text


def narrow_track(text, board=None):
    return replace_first(text, "segment", r"\(width [\d.]+\)", "(width 0.05)")


def via_drill(text, board=None):
    return replace_first(text, "via", r"\(drill [\d.]+\)", "(drill 0.10)")


def via_ring(text, board=None):
    text = replace_first(text, "via", r"\(size [\d.]+\)", "(size 0.40)")
    return replace_first(text, "via", r"\(drill [\d.]+\)", "(drill 0.30)")


def open_net(text, board):
    candidates = []
    for net in board.nets:
        pads = [pad for pad in board.pads if pad.net == net and pad.pad_type != "np_thru_hole"]
        copper = [item for item in [*board.tracks, *board.vias] if item.net == net]
        if len(pads) == 2 and copper:
            candidates.append(net)
    if not candidates:
        return text
    return remove_net_nodes(text, sorted(candidates)[0])


def short_pads(text, board):
    pads = [pad for pad in board.pads
            if pad.net and pad.geometry is not None and pad.pad_type == "smd"
            and "F.Cu" in pad.layers]
    for index, first in enumerate(pads):
        for second in pads[index + 1:]:
            if first.net == second.net:
                continue
            return append_node(text, (
                f'(segment (start {first.at[0]:.6f} {first.at[1]:.6f}) '
                f'(end {second.at[0]:.6f} {second.at[1]:.6f}) (width 0.2) '
                f'(layer "F.Cu") (net "{first.net}") (uuid "defect-short"))'
            ))
    return text


def clearance_track(text, board):
    track = next((item for item in board.tracks if item.layer == "F.Cu"), None)
    if track is None or track.geometry is None:
        return text
    other = next((item.net for item in board.tracks
                  if item.net and item.net != track.net and item.layer == "F.Cu"), None)
    if other is None:
        return text
    bounds = track.geometry.bounds
    coords = list(track.geometry.centroid.coords)[0]
    offset = track.width / 2 + 0.1 + 0.05
    return append_node(text, (
        f'(segment (start {coords[0]-2:.6f} {coords[1]+offset:.6f}) '
        f'(end {coords[0]+2:.6f} {coords[1]+offset:.6f}) (width 0.2) '
        f'(layer "F.Cu") (net "{other}") (uuid "defect-clearance"))'
    ))


def hole_spacing(text, board):
    vias = [via for via in board.vias if via.net]
    grouped = {}
    for via in vias:
        grouped.setdefault(via.net, []).append(via)
    pair = next((items for items in grouped.values() if len(items) >= 2), None)
    if pair is None:
        return text
    first, second = pair[:2]
    return replace_node(text, "via", second.id, r"\(at [-\d.]+ [-\d.]+\)",
                        f"(at {first.at[0]+0.35:.6f} {first.at[1]:.6f})")


def hole_copper(text, board):
    for via in board.vias:
        if not via.net:
            continue
        for track in board.tracks:
            if track.net == via.net or track.layer not in via.layers:
                continue
            coords = list(track.geometry.centroid.coords)[0]
            return replace_node(
                text, "via", via.id, r"\(at [-\d.]+ [-\d.]+\)",
                f"(at {coords[0]:.6f} {coords[1] + track.width/2 + via.drill/2 + 0.05:.6f})",
            )
    return text


def edge_clearance(text, board):
    net = next((item.net for item in [*board.tracks, *board.vias] if item.net), None)
    if net is None or board.outline is None:
        return text
    bounds = board.outline.bounds
    y = (bounds[1] + bounds[3]) / 2
    return append_node(text, (
        f'(segment (start {bounds[0]+0.05:.6f} {y:.6f}) '
        f'(end {bounds[0]+5:.6f} {y:.6f}) (width 0.2) '
        f'(layer "F.Cu") (net "{net}") (uuid "defect-edge"))'
    ))


def pth_drill(text, board):
    for start, end, node in iter_nodes(text, "pad"):
        if "thru_hole" in node and "(drill" in node:
            changed, count = re.subn(r"\(drill [^)]*\)", "(drill 0.10)", node, count=1)
            if count:
                return text[:start] + changed + text[end:]
    return text


def slot_drill(text, board):
    for start, end, node in iter_nodes(text, "pad"):
        if "thru_hole" in node and "(drill" in node:
            changed, count = re.subn(r"\(drill [^)]*\)", "(drill oval 0.10 0.80)", node, count=1)
            if count:
                return text[:start] + changed + text[end:]
    return text


def keepout(text, board):
    track = next((item for item in board.tracks if item.geometry is not None), None)
    if track is None:
        return text
    coords = list(track.geometry.centroid.coords)[0]
    return append_node(text, (
        f'(zone (net 0) (layer "F.Cu") (uuid "defect-keepout") (hatch edge 0.5) '
        f'(keepout (copperpour not_allowed) (tracks not_allowed) (vias not_allowed) '
        f'(pads not_allowed)) (polygon (pts '
        f'(xy {coords[0]-1:.6f} {coords[1]-1:.6f}) (xy {coords[0]+1:.6f} {coords[1]-1:.6f}) '
        f'(xy {coords[0]+1:.6f} {coords[1]+1:.6f}) (xy {coords[0]-1:.6f} {coords[1]+1:.6f}))))'
    ))


def silk_line(text, board):
    pad = next((pad for pad in board.pads
                if pad.geometry is not None and "F.Cu" in pad.layers), None)
    if pad is None:
        return text
    half = max(pad.size) / 2 + 0.2
    return append_node(text, (
        f'(gr_line (start {pad.at[0]-half:.6f} {pad.at[1]:.6f}) '
        f'(end {pad.at[0]+half:.6f} {pad.at[1]:.6f}) '
        f'(stroke (width 0.15) (type default)) (layer "F.SilkS") (uuid "defect-silk"))'
    ))


def conditional_via(text, board):
    return replace_first(text, "via", r"\(size [\d.]+\)", "(size 0.60)")


def native_drc(cli, board, output):
    run = subprocess.run(
        [cli, "pcb", "drc", "--format", "json", "--severity-all",
         "--all-track-errors", "-o", output, board],
        capture_output=True, text=True, timeout=600,
    )
    if not output.is_file():
        return {"error": (run.stderr or run.stdout).strip()[:2000], "counts": {}}
    payload = json.loads(output.read_text(encoding="utf-8"))
    counts = Counter(item.get("type", "") for item in payload.get("violations", []))
    counts["unconnected"] += len(payload.get("unconnected_items", []))
    return {"counts": {key: value for key, value in sorted(counts.items()) if value}}


def stand_counts(report):
    counts = Counter()
    for finding in report.get("findings", []):
        counts[NATIVE_KEY.get(finding["rule"], finding["rule"])] += 1
    counts["unconnected"] = max(counts.get("unconnected", 0),
                                report.get("summary", {}).get("open_nets", 0))
    return {key: value for key, value in sorted(counts.items()) if value}


def run_case(board, project_path, cli, directory, name, mutate=None, dru=None):
    case = directory / name
    case.mkdir()
    text = board.read_text(encoding="utf-8")
    model = pcb_model.load(board)
    if mutate is not None:
        text = mutate(text, model)
    target = case / board.name
    target.write_text(text, encoding="utf-8")
    if project_path is not None:
        shutil.copyfile(project_path, case / project_path.name)
    if dru is not None:
        (case / (board.stem + ".kicad_dru")).write_text(dru, encoding="utf-8")
    report = drc.check(target)
    native_result = native_drc(cli, target, case / "native.json")
    return {
        "case": name,
        "standalone_status": report["status"],
        "standalone_counts": stand_counts(report),
        "native_counts": native_result.get("counts", {}),
        "native_error": native_result.get("error"),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help=".kicad_pcb or .kicad_pro")
    parser.add_argument("--native", metavar="KICAD_CLI")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    input_path = args.input
    if input_path.suffix.lower() == ".kicad_pro":
        resolution = project.resolve(input_path)
        if resolution.board is None:
            parser.error("project has no board")
        board = resolution.board
        project_path = resolution.project
    else:
        board = input_path
        candidate = board.with_suffix(".kicad_pro")
        project_path = candidate if candidate.is_file() else None
    cli = native.discover(args.native)
    if cli is None:
        parser.error("kicad-cli was not found; pass --native")
    cases = []
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        cases.append(run_case(board, project_path, cli, directory, "baseline"))
        silk_dru = ('(version 1)\n(rule "test silk" '
                    '(constraint silk_clearance (min 0.2mm)))\n')
        via_dru = ('(version 1)\n(rule "test via" '
                   '(condition "A.Type == \'Via\'") '
                   '(constraint via_diameter (min 0.9mm)))\n')
        for item in (
            {"name": "narrow_track", "mutate": narrow_track, "expected": "track_width"},
            {"name": "via_drill", "mutate": via_drill, "expected": "drill_out_of_range"},
            {"name": "via_ring", "mutate": via_ring, "expected": "annular_width"},
            {"name": "clearance", "mutate": clearance_track, "expected": "clearance"},
            {"name": "hole_spacing", "mutate": hole_spacing, "expected": "hole_to_hole"},
            {"name": "hole_copper", "mutate": hole_copper, "expected": "hole_clearance"},
            {"name": "edge_clearance", "mutate": edge_clearance, "expected": "copper_edge_clearance"},
            {"name": "pth_drill", "mutate": pth_drill, "expected": "drill_out_of_range"},
            {"name": "slot", "mutate": slot_drill, "expected": "drill_out_of_range"},
            {"name": "keepout", "mutate": keepout, "expected": "items_not_allowed"},
            {"name": "open", "mutate": open_net, "expected": "unconnected"},
            {"name": "short", "mutate": short_pads, "expected": "shorting_items"},
            {"name": "silk", "mutate": silk_line, "expected": "silk_over_copper",
             "dru": silk_dru},
            {"name": "conditional_via", "mutate": conditional_via,
             "expected": "via_diameter", "dru": via_dru},
        ):
            case = run_case(
                board, project_path, cli, directory, item["name"], item["mutate"],
                dru=item.get("dru"),
            )
            expected = item["expected"]
            case["expected"] = expected
            case["standalone_detected"] = case["standalone_counts"].get(expected, 0) > 0
            case["native_detected"] = case["native_counts"].get(expected, 0) > 0
            case["passed"] = case["standalone_detected"] and case["native_detected"]
            cases.append(case)
    baseline = cases[0]
    baseline_ok = not baseline["standalone_counts"] and not baseline["native_counts"]
    failed = not baseline_ok or not all(case.get("passed", True) for case in cases)
    payload = {
        "schema": "kicad-scene-drc-native-validation/1",
        "board": str(board),
        "project": str(project_path) if project_path is not None else None,
        "native": str(cli),
        "baseline_ok": baseline_ok,
        "cases": cases,
        "status": "pass" if not failed else "fail",
    }
    text = json.dumps(payload, indent=2)
    print(text)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(text + "\n", encoding="utf-8")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
