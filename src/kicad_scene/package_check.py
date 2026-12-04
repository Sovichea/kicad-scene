"""Supplier QFP package compatibility gate; not a land-pattern certification."""
from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

from . import sexpr

_QFP = re.compile(r"\b(LQFP|TQFP|QFP)[-_ ]?(\d+)[(_ -]+(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)", re.I)
_PITCH = re.compile(r"(?:[_ -]P|pitch\s*[:=]?\s*)(\d+(?:\.\d+)?)", re.I)


def _identity(name):
    match = _QFP.search(name or "")
    if not match:
        return None
    pitch = _PITCH.search(name)
    return {"family": match[1].upper(), "pins": int(match[2]),
            "body_mm": sorted([float(match[3]), float(match[4])]),
            "pitch_mm": float(pitch[1]) if pitch else None}


def _pad_pitch(footprint):
    """Measure the four outer pad-center rows, in footprint-local coordinates."""
    pads = [p for p in sexpr.child_all(footprint, "pad")
            if len(p) > 2 and str(p[1]).isdigit() and p[2] == "smd"]
    points = [sexpr.floats(p, "at")[:2] for p in pads]
    if not points or any(len(p) != 2 for p in points):
        return len({p[1] for p in pads}), None
    rows = []
    for axis in (0, 1):
        for edge in (min, max):
            coordinate = edge(p[axis] for p in points)
            row = sorted({p[1-axis] for p in points if abs(p[axis]-coordinate) < 0.02})
            if len(row) < 2:
                return len({p[1] for p in pads}), None
            rows.extend(b-a for a, b in zip(row, row[1:]))
    pitch = sum(rows)/len(rows)
    if any(abs(p-pitch) > 0.02 for p in rows):
        pitch = None
    return len({p[1] for p in pads}), round(pitch, 5) if pitch is not None else None


def check_footprint(package, footprint, expected_pitch=None):
    expected = _identity(package)
    actual = _identity(footprint[1])
    issues = []
    if expected is None or actual is None:
        return {"status": "incomplete", "expected": expected, "actual": actual,
                "issues": ["unsupported supplier package or footprint naming; manual verification required"]}
    count, pitch = _pad_pitch(footprint)
    actual["measured_pins"] = count
    actual["measured_pitch_mm"] = pitch
    if expected["family"] != actual["family"]:
        issues.append("QFP package family mismatch")
    if expected["pins"] != actual["pins"] or expected["pins"] != count:
        issues.append("QFP pin count mismatch")
    if any(abs(a-b) > 0.05 for a, b in zip(expected["body_mm"], actual["body_mm"])):
        issues.append("QFP nominal body dimensions mismatch")
    required_pitch = expected_pitch if expected_pitch is not None else expected["pitch_mm"]
    if required_pitch is not None:
        required_pitch = float(required_pitch)
        if not math.isfinite(required_pitch) or required_pitch <= 0:
            raise ValueError("supplier pitch must be positive")
        if pitch is not None and abs(pitch-required_pitch) > 0.02:
            issues.append("measured pad pitch differs from supplier pitch")
    if actual["pitch_mm"] is not None and pitch is not None and abs(pitch-actual["pitch_mm"]) > 0.02:
        issues.append("measured pad pitch differs from footprint nominal pitch")
    status = "fail" if issues else "pass"
    if not issues and (required_pitch is None or pitch is None or actual["pitch_mm"] is None):
        status = "incomplete"
        issues.append("supplier pitch or measurable footprint pitch missing")
    return {"status": status, "expected": expected, "actual": actual,
            "issues": issues}


def _footprints(board_path):
    """Read native PCB footprints or pre-route authored native definitions."""
    board_path = Path(board_path)
    footprints = {}
    if board_path.suffix.lower() == ".json":
        board = json.loads(board_path.read_text(encoding="utf-8"))
        if board.get("schema") != "pcb-geometry/1":
            raise ValueError("expected pcb-geometry/1 JSON")
        for part in board["parts"]:
            ref = str(part["id"])
            if ref in footprints:
                raise ValueError(f"duplicate PCB reference: {ref}")
            if not part.get("footprint_native"):
                footprints[ref] = None
                continue
            footprint = sexpr.parse(part["footprint_native"])
            if sexpr.tag(footprint) not in ("footprint", "module") or len(footprint) < 2:
                raise ValueError(f"invalid native footprint definition: {ref}")
            identifier = str(part.get("footprint", ""))
            if not identifier or footprint[1].split(":")[-1] != identifier.split(":")[-1]:
                raise ValueError(f"native footprint identity mismatch: {ref}")
            footprint[1] = identifier
            footprints[ref] = footprint
        return footprints
    board = sexpr.parse_file(board_path)
    if sexpr.tag(board) != "kicad_pcb":
        raise ValueError("expected a native KiCad PCB")
    for footprint in sexpr.child_all(board, "footprint"):
        ref = next((p[2] for p in sexpr.child_all(footprint, "property")
                    if len(p) > 2 and p[1] == "Reference"), None)
        if ref is None:
            ref = next((p[2] for p in sexpr.child_all(footprint, "fp_text")
                        if len(p) > 2 and p[1] == "reference"), None)
        if ref in footprints:
            raise ValueError(f"duplicate PCB reference: {ref}")
        if ref is not None:
            footprints[ref] = footprint
    return footprints


def audit(board_path, procurement_path):
    footprints = _footprints(board_path)
    rows = []
    seen = set()
    with Path(procurement_path).open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        required = {"Reference", "Package", "Footprint", "LCSC Part Number"}
        if not required <= set(reader.fieldnames or []):
            raise ValueError("procurement CSV requires Reference, Package, Footprint, LCSC Part Number")
        for row in reader:
            ref = row["Reference"].strip()
            if not ref or ref in seen:
                raise ValueError(f"empty or duplicate procurement reference: {ref}")
            seen.add(ref)
            footprint = footprints.get(ref)
            if ref not in footprints:
                result = {"status": "fail", "issues": ["procurement reference missing from PCB"]}
            elif footprint is None:
                result = {"status": "incomplete", "issues": ["missing native footprint geometry"]}
            else:
                result = check_footprint(row["Package"], footprint,
                                         row.get("Pitch mm") or None)
                if row["Footprint"].strip() != footprint[1]:
                    result["status"] = "fail"
                    result["issues"].append("procurement footprint differs from PCB footprint")
                if not re.fullmatch(r"C\d+", row["LCSC Part Number"].strip()):
                    if result["status"] != "fail":
                        result["status"] = "incomplete"
                    result["issues"].append("missing or invalid LCSC identifier")
            rows.append({"reference": ref, "lcsc": row["LCSC Part Number"],
                         "package": row["Package"], **result})
    counts = {key: sum(r["status"] == key for r in rows)
              for key in ("pass", "fail", "incomplete")}
    status = "fail" if counts["fail"] else "incomplete" if counts["incomplete"] or not rows else "pass"
    return {"schema": "kicad-scene-package-audit/1", "status": status,
            "counts": counts, "results": rows,
            "unlisted_pcb_references": sorted(set(footprints)-seen),
            "scope": "Listed QFP nominal body/pin-count/pitch checks; other packages, supplier identity/stock, body drawings, pad dimensions, pin-1 and omitted references require separate verification."}
