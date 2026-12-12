"""Zone fill serialization and freshness evidence.

Native boards are patched textually so unrelated syntax remains byte-for-byte
intact except for the replaced ``filled_polygon`` children.  The internal
``pcb-geometry/1`` contract stores generated fills next to the original region
outline.  A deterministic sidecar records the fill fingerprint.
"""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import re

from . import constraints, pcb_model, zone_fill, zone_contours

EVIDENCE_SCHEMA = "kicad-scene-zone-fill-evidence/1"


def evidence_path(board_path) -> Path:
    path = Path(board_path)
    return path.with_suffix(".kicad-scene-fill.json")


def _iter_nodes(text: str, tag: str):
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


def _zone_uuid(node: str) -> str:
    match = re.search(r'\(uuid\s+"([^"]+)"\)', node)
    return match.group(1) if match else ""


def _indent_at(text: str, start: int) -> str:
    line_start = text.rfind("\n", 0, start) + 1
    # Inline native nodes can follow non-whitespace text on the same line.
    # Reuse indentation only, never duplicate earlier S-expression tokens.
    return re.match(r"[ \t]*", text[line_start:start]).group()


def _remove_children(node: str, tag: str) -> str:
    spans = list(_iter_nodes(node, tag))
    for start, end, _ in reversed(spans):
        while end < len(node) and node[end] in " \t":
            end += 1
        if end < len(node) and node[end] == "\n":
            end += 1
        node = node[:start] + node[end:]
    return node


def _polygon_node(points, layer: str, indent: str) -> str:
    lines = [
        f"{indent}(filled_polygon",
        f'{indent}\t(layer "{layer}")',
        f"{indent}\t(pts",
    ]
    row = []
    for x, y in points:
        row.append(f"(xy {x:.6f} {y:.6f})")
        if len(row) == 6:
            lines.append(f"{indent}\t\t" + " ".join(row))
            row = []
    if row:
        lines.append(f"{indent}\t\t" + " ".join(row))
    lines.extend([f"{indent}\t)", f"{indent})"])
    return "\n".join(lines)


def patch_native_text(text: str, board: pcb_model.Board,
                      report: zone_fill.FillReport) -> tuple[str, list[str]]:
    by_id = {zone.id: zone for zone in board.zones}
    issues = []
    spans = list(_iter_nodes(text, "zone"))
    replacements = []
    for start, end, node in spans:
        zone_id = _zone_uuid(node)
        zone = by_id.get(zone_id)
        if zone is None or zone.is_keepout:
            continue
        layers = report.fills.get(zone.id)
        if layers is None:
            issues.append(f"zone {zone.name or zone.id} has no generated fill")
            continue
        polygons = []
        for layer, geometry in layers.items():
            polygons.extend(zone_fill.serialize_geometry(geometry, layer))
        cleaned = _remove_children(node, "filled_polygon")
        indent = _indent_at(text, start) + "\t"
        children = "\n".join(_polygon_node(item["points"], item["layer"], indent)
                             for item in polygons)
        if children:
            position = cleaned.rfind(")")
            cleaned = cleaned[:position] + "\n" + children + "\n" + _indent_at(text, start) + cleaned[position:]
        replacements.append((start, end, cleaned))
    for start, end, replacement in reversed(replacements):
        text = text[:start] + replacement + text[end:]
    return text, issues


def serialize_native(source, board: pcb_model.Board, report: zone_fill.FillReport,
                     output, *, force: bool = False) -> dict:
    source = Path(source)
    output = Path(output)
    if output.exists() and not force:
        raise ValueError(f"refusing to overwrite {output}; pass --force")
    raw = source.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    patched, issues = patch_native_text(text, board, report)
    payload = (b"\xef\xbb\xbf" if bom else b"") + patched.encode("utf-8")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(payload)
    evidence = write_evidence(output, board, report)
    return {
        "schema": "kicad-scene-zone-fill-serialization/1",
        "format": "kicad_pcb",
        "source": str(source),
        "output": str(output),
        "evidence": str(evidence),
        "zones": len(report.fills),
        "polygons": sum(len(zone_fill._polygons(geometry))
                        for layers in report.fills.values()
                        for geometry in layers.values()),
        "unsupported": issues,
    }


def serialize_internal(source, board: pcb_model.Board, report: zone_fill.FillReport,
                       output, *, force: bool = False) -> dict:
    source = Path(source)
    output = Path(output)
    if output.exists() and not force:
        raise ValueError(f"refusing to overwrite {output}; pass --force")
    data = json.loads(source.read_text(encoding="utf-8"))
    regions = data.get("regions", [])
    by_id = {str(entry.get("id", "")): entry for entry in regions if isinstance(entry, dict)}
    issues = []
    for zone_id, layers in report.fills.items():
        entry = by_id.get(zone_id)
        if entry is None:
            issues.append(f"internal region {zone_id} is missing")
            continue
        fills = []
        for layer, geometry in layers.items():
            for polygon in zone_fill._polygons(geometry):
                fills.append({
                    "layer": layer,
                    "shape": {"kind": "polygon",
                              "outer": zone_contours.ring_points(polygon.exterior),
                              "holes": [zone_contours.ring_points(ring) for ring in polygon.interiors]},
                })
        if fills:
            entry["fills"] = fills
            entry["fill_status"] = "generated"
            entry["fill_algorithm"] = zone_fill.ALGORITHM
            entry["fill_fingerprint"] = report.fingerprint
        else:
            entry.pop("fills", None)
            entry["fill_status"] = "unfilled"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    evidence = write_evidence(output, board, report)
    return {
        "schema": "kicad-scene-zone-fill-serialization/1",
        "format": "pcb-geometry/1",
        "source": str(source),
        "output": str(output),
        "evidence": str(evidence),
        "zones": len(report.fills),
        "unsupported": issues,
    }


def write_evidence(board_path, board: pcb_model.Board,
                   report: zone_fill.FillReport) -> Path:
    path = evidence_path(board_path)
    payload = {
        "schema": EVIDENCE_SCHEMA,
        "algorithm": zone_fill.ALGORITHM,
        "fingerprint": report.fingerprint,
        "board": Path(board_path).name,
        "zones": [
            {"id": zone_id, "layers": sorted(layers)}
            for zone_id, layers in sorted(report.fills.items())
        ],
    }
    path.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    return path


def load_evidence(board_path) -> dict | None:
    path = evidence_path(board_path)
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    return data if isinstance(data, dict) else None


def freshness(board: pcb_model.Board, resolver: constraints.ConstraintResolver,
              board_path) -> dict:
    evidence = load_evidence(board_path)
    current = zone_fill.fingerprint(board, resolver)
    if evidence is None:
        return {"status": "unknown", "fingerprint": current, "evidence": None}
    stored = str(evidence.get("fingerprint", ""))
    status = "fresh" if stored == current and evidence.get("algorithm") == zone_fill.ALGORITHM else "stale"
    return {
        "status": status,
        "fingerprint": current,
        "evidence": str(evidence_path(board_path)),
        "evidence_fingerprint": stored,
        "evidence_algorithm": evidence.get("algorithm"),
    }


def file_sha256(path) -> str:
    return sha256(Path(path).read_bytes()).hexdigest()
