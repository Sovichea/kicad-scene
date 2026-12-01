"""Validate the scene parser against KiCad and pcbnew.

Run with KiCad's bundled Python (it provides pcbnew):

    "C:/Program Files/KiCad/10.0/bin/python.exe" tools/validate_project.py \
        --project C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro \
        --output outputs/validation-ct200h

The report prints geometry error, DRC agreement and SVG text-overlap
agreement.  Nothing is rendered to a raster image.
"""

from __future__ import annotations

import argparse
import html
import itertools
import json
import re
import subprocess
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pcbnew  # noqa: E402

from kicad_scene import pcb, rules, sch  # noqa: E402

KICAD_CLI = Path(r"C:/Program Files/KiCad/10.0/bin/kicad-cli.exe")

SVG_TEXT = re.compile(r'<text\s+([^>]*?)>([^<]*)</text>\s*<g class="stroked-text"><desc>.*?</desc>(.*?)</g>', re.S)
SVG_XY = re.compile(r"([ML])\s*([-\d.]+)\s+([-\d.]+)")
PAD_DESC = re.compile(r"Pad (\S+) \[[^\]]*\] of (\S+) on")
PAD_ANY = re.compile(r"(?:NPTH )?pad(?: \S+)? of (\S+)")

DRC_RULES = {
    "clearance": "PCB-PAD-PAD",
    "drill_out_of_range": "PCB-DRILL-RANGE",
    "hole_clearance": "PCB-HOLE-CLEARANCE",
    "silk_edge_clearance": "PCB-SILK-EDGE",
}


def run(command: list[str]) -> None:
    subprocess.run(command, check=True, capture_output=True, text=True)


def svg_items(path: Path, thickness: float = 0.1524):
    seen = {}
    for attrs, text, paths in SVG_TEXT.findall(path.read_text(encoding="utf-8")):
        meta = dict(re.findall(r'([\w-]+)="([^"]*)"', attrs))
        key = (html.unescape(text), meta.get("x"), meta.get("y"))
        if key in seen:
            continue
        coords = [(float(m.group(2)), float(m.group(3))) for m in SVG_XY.finditer(paths)]
        if not coords:
            continue
        xs = [point[0] for point in coords]
        ys = [point[1] for point in coords]
        seen[key] = (
            key[0],
            (min(xs) - thickness / 2, min(ys) - thickness / 2, max(xs) + thickness / 2, max(ys) + thickness / 2),
        )
    return list(seen.values())


def svg_overlaps(svg_dir: Path):
    result = []
    for path in sorted(svg_dir.glob("*.svg")):
        items = svg_items(path)
        for (text_a, box_a), (text_b, box_b) in itertools.combinations(items, 2):
            dx = min(box_a[2], box_b[2]) - max(box_a[0], box_b[0])
            dy = min(box_a[3], box_b[3]) - max(box_a[1], box_b[1])
            if dx > 0.03 and dy > 0.03 and dx * dy > 0.04:
                result.append(
                    {
                        "sheet": path.stem.replace("ct200h-dongle-", "") if path.stem != "ct200h-dongle" else "ct200h-dongle",
                        "a": text_a,
                        "b": text_b,
                        "dx": round(dx, 3),
                        "dy": round(dy, 3),
                        "area": round(dx * dy, 3),
                    }
                )
    return result


def validate_geometry(scene, board_path: Path):
    board = pcbnew.LoadBoard(str(board_path))
    truth_pads = defaultdict(list)
    for footprint in board.GetFootprints():
        for pad in footprint.Pads():
            truth_pads[(footprint.GetReference(), pad.GetNumber())].append(pad)
    our_pads = defaultdict(list)
    for item in scene.by_kind("pad"):
        our_pads[(item.ref, item.pin)].append(item)
    pad_errors = []
    for key, pads in truth_pads.items():
        ours = our_pads.get(key, [])
        for pad in pads:
            position = pcbnew.ToMM(pad.GetPosition())
            best = min(ours, key=lambda item: (item.meta["center"][0] - position[0]) ** 2 + (item.meta["center"][1] - position[1]) ** 2, default=None)
            if best is None:
                continue
            pad_errors.append(max(abs(position[0] - best.meta["center"][0]), abs(position[1] - best.meta["center"][1])))

    refs = {}
    for item in scene.by_kind("text"):
        if item.meta.get("field") == "Reference" and item.layer in ("F.SilkS", "B.SilkS") and not item.hidden:
            refs[item.ref] = item
    text_errors = []
    for footprint in board.GetFootprints():
        reference = footprint.Reference()
        item = refs.get(footprint.GetReference())
        if item is None or not reference.IsVisible():
            continue
        origin = pcbnew.ToMM(reference.GetEffectiveTextShape().BBox().GetOrigin())
        size = pcbnew.ToMM(reference.GetEffectiveTextShape().BBox().GetSize())
        truth = (origin[0], origin[1], origin[0] + size[0], origin[1] + size[1])
        text_errors.append(
            max(abs(item.box.x0 - truth[0]), abs(item.box.y0 - truth[1]), abs(item.box.x1 - truth[2]), abs(item.box.y1 - truth[3]))
        )
    edge_box = pcbnew.ToMM(board.GetBoardEdgesBoundingBox().GetSize())
    return {
        "pads": len(pad_errors),
        "pad_max_error": round(max(pad_errors), 6) if pad_errors else None,
        "visible_refs": len(text_errors),
        "ref_text_max_error": round(max(text_errors), 6) if text_errors else None,
        "board_size": [round(edge_box[0], 3), round(edge_box[1], 3)],
    }


def drc_agreement(scene, drc_path: Path):
    payload = json.loads(drc_path.read_text(encoding="utf-8"))
    by_uids = {(finding.rule, frozenset(finding.uids)) for finding in scene.findings}
    total = matched = 0
    details = []
    for violation in payload.get("violations", []):
        rule = DRC_RULES.get(violation.get("type"))
        if rule is None:
            continue
        total += 1
        uids = frozenset(item["uuid"] for item in violation.get("items", []))
        ok = (rule, uids) in by_uids
        matched += 1 if ok else 0
        details.append({"type": violation.get("type"), "rule": rule, "matched": ok, "description": violation.get("description")})
    return {"total": total, "matched": matched, "details": details}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--kicad-cli", default=str(KICAD_CLI))
    args = parser.parse_args(argv)
    project = Path(args.project)
    output = Path(args.output)
    output.mkdir(parents=True, exist_ok=True)

    scene = sch.load(project)
    board_path = sorted(project.parent.glob("*.kicad_pcb"))[0]
    board_scene = pcb.load(board_path)
    scene.docs.extend(board_scene.docs)
    scene.errors.extend(board_scene.errors)
    rules.lint(scene)

    svg_dir = output / "svg"
    svg_dir.mkdir(exist_ok=True)
    run([args.kicad_cli, "sch", "export", "svg", "-o", str(svg_dir), str(scene.root)])

    drc_path = output / "drc.json"
    run([args.kicad_cli, "pcb", "drc", "--schematic-parity", "--format", "json", "-o", str(drc_path), str(board_path)])

    ground_truth = svg_overlaps(svg_dir)
    ours = []
    for finding in scene.findings:
        if finding.rule != "SCH-TEXT-TEXT":
            continue
        items = [scene.item(uid) for uid in finding.uids]
        texts = [item.text for item in items if item is not None and item.text]
        if len(texts) == 2:
            ours.append({"sheet": finding.doc, "pair": tuple(sorted(texts))})
    truth_pairs = {tuple(sorted((hit["a"], hit["b"]))) for hit in ground_truth}
    our_pairs = {entry["pair"] for entry in ours}
    overlap_agreement = {
        "truth": len(truth_pairs),
        "ours": len(our_pairs),
        "matched": len(truth_pairs & our_pairs),
        "extra": sorted(our_pairs - truth_pairs),
        "missed": sorted(truth_pairs - our_pairs),
    }

    result = {
        "project": str(project),
        "kicad": pcbnew.Version(),
        "documents": len(scene.docs),
        "items": sum(len(doc.items) for doc in scene.docs),
        "parse_errors": len(scene.errors),
        "pin_endpoints": scene.meta.get("pin_endpoints"),
        "pin_match_ratio": scene.meta.get("pin_match_ratio"),
        "geometry": validate_geometry(scene, board_path),
        "drc": drc_agreement(scene, drc_path),
        "text_overlaps": overlap_agreement,
        "findings": dict(Counter(finding.rule for finding in scene.findings)),
    }
    (output / "validation.json").write_text(json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")

    print(f"documents {result['documents']}  items {result['items']}  parse errors {result['parse_errors']}")
    print(f"pins matched {result['pin_endpoints']}  ratio {result['pin_match_ratio']}")
    print(f"pads {result['geometry']['pads']}  max position error {result['geometry']['pad_max_error']} mm")
    print(f"visible refs {result['geometry']['visible_refs']}  max text error {result['geometry']['ref_text_max_error']} mm")
    print(f"drc matched {result['drc']['matched']}/{result['drc']['total']}")
    for entry in result["drc"]["details"]:
        if not entry["matched"]:
            print(f"  unmatched drc: {entry['type']} {entry['description']}")
    print(f"text overlaps truth {overlap_agreement['truth']}  ours {overlap_agreement['ours']}  matched {overlap_agreement['matched']}")
    print(f"  extra {overlap_agreement['extra']}")
    print(f"  missed {overlap_agreement['missed']}")
    print(f"wrote {output / 'validation.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
