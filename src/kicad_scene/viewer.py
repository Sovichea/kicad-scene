"""Launch or generate a project-local engineering review artifact.

The review is one self-contained HTML file written beside the native project.
It never edits the design and never claims engineering approval. Missing
artifacts are shown as pending instead of being fabricated.
"""
from __future__ import annotations

from .track_geometry import track_length

import base64
import hashlib
import html as html_mod
import json
import math
import re
import sys
import webbrowser
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

from shapely.geometry import GeometryCollection, LineString, MultiPolygon, Point, Polygon

from . import pcb_model, pdn, project_config, sch, sexpr
from .power_view import build_power_view
from .geom import Poly as GeomPoly, Seg as GeomSeg

REVIEW_SCHEMA = "kicad-scene-review/1"
MAX_IMAGE_BYTES = 6_000_000
MAX_SVG_BYTES = 3_000_000
COPPER_LAYER_COLORS = {"F.Cu": "#a74e3d", "B.Cu": "#315f86"}
NEUTRAL_COPPER = "#77818a"


def resolve_viewer(project: str | Path = ".", html: str | Path | None = None):
    """Resolve one project and its own review HTML; never search other projects.

    Before native project creation a directory with review/index.html is valid.
    In a multi-project directory, shared review/index.html is ambiguous.
    """
    requested = Path(project).expanduser().resolve()
    if requested.is_dir():
        directory = requested
        projects = sorted(directory.glob("*.kicad_pro"))
        if len(projects) > 1:
            raise ValueError("multiple KiCad projects in this directory; specify a .kicad_pro file")
        native_project = projects[0] if projects else None
    elif requested.is_file() and requested.suffix.lower() == ".kicad_pro":
        directory = requested.parent
        native_project = requested
        projects = sorted(directory.glob("*.kicad_pro"))
    else:
        raise ValueError(f"expected a project directory or existing .kicad_pro: {requested}")

    if html is not None:
        candidate = Path(html).expanduser()
        candidates = [candidate if candidate.is_absolute() else directory / candidate]
    else:
        candidates = []
        if native_project is not None:
            candidates.extend([
                directory / (native_project.stem + ".review.html"),
                directory / "review" / native_project.stem / "index.html",
            ])
        if len(projects) <= 1:
            candidates.append(directory / "review" / "index.html")
    for candidate in candidates:
        if candidate.is_file() and candidate.suffix.lower() in (".html", ".htm"):
            return directory, native_project, candidate.resolve()
    attempted = ", ".join(str(path) for path in candidates)
    raise ValueError(f"no project review HTML found; export the review artifact first. Tried: {attempted}")


def _project_target(project):
    requested = Path(project).expanduser().resolve()
    if requested.is_dir():
        projects = sorted(requested.glob("*.kicad_pro"))
        if len(projects) > 1:
            raise ValueError("multiple KiCad projects in this directory; specify a .kicad_pro file")
        if not projects:
            raise ValueError(f"no .kicad_pro found in project directory: {requested}")
        return requested, projects[0]
    if requested.is_file() and requested.suffix.lower() == ".kicad_pro":
        return requested.parent, requested
    raise ValueError(f"expected a project directory or existing .kicad_pro: {requested}")


def _project_board(project_path: Path) -> Path:
    board = project_path.with_suffix(".kicad_pcb")
    if board.is_file():
        return board
    boards = sorted(project_path.parent.glob("*.kicad_pcb"))
    if len(boards) == 1:
        return boards[0]
    raise ValueError(f"no unambiguous .kicad_pcb beside {project_path.name}")


def _project_schematic(project_path: Path) -> Path | None:
    schematic = project_path.with_suffix(".kicad_sch")
    if schematic.is_file():
        return schematic
    schematics = sorted(project_path.parent.glob("*.kicad_sch"))
    return schematics[0] if schematics else None


def _artifact_roots(project_path: Path):
    directory = project_path.parent
    roots = [directory]
    if directory.name.lower() == "project":
        roots.append(directory.parent)
        if directory.parent.name.lower() == "export":
            roots.append(directory.parent.parent)
    unique = []
    seen = set()
    for root in roots:
        try:
            resolved = root.resolve()
        except OSError:
            continue
        if resolved in seen or not root.is_dir():
            continue
        seen.add(resolved)
        unique.append(root)
    return unique


def _find_artifacts(project_path: Path):
    roots = _artifact_roots(project_path)
    artifacts = {
        "roots": roots,
        "render": None,
        "verification": None,
        "manufacturing": None,
        "svgs": [],
        "scene": None,
        "board_json": None,
    }
    for root in roots:
        if artifacts["render"] is None:
            candidate = root / "render"
            if candidate.is_dir() and any(candidate.glob("*.png")):
                artifacts["render"] = candidate
        if artifacts["verification"] is None:
            candidate = root / "verification"
            if candidate.is_dir() and any(candidate.iterdir()):
                artifacts["verification"] = candidate
        if artifacts["manufacturing"] is None:
            candidate = root / "manufacturing"
            if candidate.is_dir() and any(candidate.iterdir()):
                artifacts["manufacturing"] = candidate
        for name in ("top.svg", "bottom.svg", "power.svg", "ground.svg"):
            candidate = root / name
            if candidate.is_file() and candidate not in artifacts["svgs"]:
                artifacts["svgs"].append(candidate)
        if artifacts["scene"] is None and (root / "scene.json").is_file():
            artifacts["scene"] = root / "scene.json"
        if artifacts["board_json"] is None and (root / "board.json").is_file():
            artifacts["board_json"] = root / "board.json"
    return artifacts


def _load_json(path: Path | None):
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _review_spec(project_path: Path, artifacts):
    candidates = [project_path.parent / "review.json", project_path.parent / "review" / "review.json"]
    for root in artifacts["roots"]:
        candidates.append(root / "review.json")
    for path in candidates:
        data = _load_json(path)
        if isinstance(data, dict):
            return data
    return {}


_SCHEMATIC_COLORS = {
    "wire": "#2f7d4f",
    "bus": "#2f5f9f",
    "graphic": "#8a2f3f",
    "pin": "#8a2f3f",
    "sheet": "#64748b",
    "junction": "#2f7d4f",
    "no_connect": "#c0504d",
    "label": "#1f4f7a",
    "global_label": "#6b3f8a",
    "hierarchical_label": "#8a5410",
    "sheetpin": "#8a5410",
    "pin_name": "#64748b",
    "pin_number": "#8a8f98",
    "field": "#475569",
    "text": "#334155",
    "sheetfield": "#334155",
}
_SCHEMATIC_TEXT = {
    "label", "global_label", "hierarchical_label", "sheetpin", "sheetfield",
    "pin_name", "pin_number", "field", "text",
}


def _schematic_svg(doc) -> str:
    """A readable kicad-scene drawing of one schematic sheet, not a native plot."""
    width, height = doc.paper or (297.0, 210.0)
    width, height = max(float(width), 1.0), max(float(height), 1.0)
    boxes = [item.box for item in doc.items if not item.hidden]
    if boxes:
        content_box = (min(box.x0 for box in boxes), min(box.y0 for box in boxes),
                       max(box.x1 for box in boxes), max(box.y1 for box in boxes))
    else:
        content_box = (5.0, 5.0, width - 5.0, height - 5.0)
    content_width = max(content_box[2] - content_box[0], 1.0)
    content_height = max(content_box[3] - content_box[1], 1.0)
    parts = [
        f'<svg class="schematic-svg" viewBox="0 0 {width:.3f} {height:.3f}" '
        f'data-content="{content_box[0]:.3f} {content_box[1]:.3f} {content_width:.3f} {content_height:.3f}" '
        'preserveAspectRatio="xMidYMid meet" xmlns="http://www.w3.org/2000/svg" '
        'style="width:100%;height:auto">',
        f'<rect width="{width:.3f}" height="{height:.3f}" fill="#ffffff"/>',
    ]
    content = []
    for item in doc.items:
        if item.hidden:
            continue
        color = _SCHEMATIC_COLORS.get(item.kind, "#475569")
        for prim in item.prims:
            if isinstance(prim, GeomSeg):
                content.append(
                    f'<line x1="{prim.a[0]:.3f}" y1="{prim.a[1]:.3f}" '
                    f'x2="{prim.b[0]:.3f}" y2="{prim.b[1]:.3f}" '
                    f'stroke="{color}" stroke-width="{max(prim.width, 0.12):.3f}" '
                    'stroke-linecap="round"/>'
                )
            elif isinstance(prim, GeomPoly):
                points = " ".join(f"{x:.3f},{y:.3f}" for x, y in prim.points)
                if prim.closed:
                    block = (item.kind == "graphic"
                             and (item.meta or {}).get("shape") == "rectangle")
                    dash = ' stroke-dasharray="1.6 1.0"' if block else ""
                    content.append(
                        f'<polygon points="{points}" fill="{color if prim.filled else "none"}" '
                        f'stroke="{color}" stroke-width="{max(prim.width, 0.12):.3f}"'
                        f'{dash} fill-opacity="{0.18 if prim.filled else 1}"/>'
                    )
                else:
                    content.append(
                        f'<polyline points="{points}" fill="none" stroke="{color}" '
                        f'stroke-width="{max(prim.width, 0.12):.3f}" '
                        'stroke-linecap="round" stroke-linejoin="round"/>'
                    )
        if item.kind in _SCHEMATIC_TEXT and item.text:
            meta = item.meta or {}
            anchor = meta.get("anchor")
            if not anchor:
                anchor = ((item.box.x0 + item.box.x1) / 2, (item.box.y0 + item.box.y1) / 2)
            x, y = float(anchor[0]), float(anchor[1])
            size = max(float(item.size or 1.27), 1.27)
            if item.kind in ("sheetfield", "sheetpin"):
                size = max(size, 2.54)
            hjust = meta.get("hjust", "center")
            anchor_attr = {"left": "start", "right": "end"}.get(hjust, "middle")
            angle = float(item.angle or 0.0)
            transform = f' transform="rotate({-angle:.1f} {x:.3f} {y:.3f})"' if angle else ""
            content.append(
                f'<text x="{x:.3f}" y="{y + size * 0.35:.3f}" text-anchor="{anchor_attr}" '
                f'font-family="Arial, sans-serif" font-size="{size:.2f}" fill="{color}"'
                f'{transform}>{html_mod.escape(str(item.text).replace(chr(10), " "))}</text>'
            )
        elif item.kind == "junction":
            x, y = (item.box.x0 + item.box.x1) / 2, (item.box.y0 + item.box.y1) / 2
            content.append(f'<circle cx="{x:.3f}" cy="{y:.3f}" r="0.45" fill="#2f7d4f"/>')
        elif item.kind == "no_connect":
            x, y = (item.box.x0 + item.box.x1) / 2, (item.box.y0 + item.box.y1) / 2
            content.append(
                f'<path d="M {x - 0.5:.3f} {y - 0.5:.3f} L {x + 0.5:.3f} {y + 0.5:.3f} '
                f'M {x - 0.5:.3f} {y + 0.5:.3f} L {x + 0.5:.3f} {y - 0.5:.3f}" '
                'stroke="#c0504d" stroke-width="0.25"/>'
            )
    parts.append('<g class="schematic-content">' + "".join(content) + "</g>")
    parts.append("</svg>")
    return "".join(parts)


def _schematic_stats(schematic_path: Path | None):
    if schematic_path is None:
        return {"status": "missing", "sheets": 0, "symbols": 0, "wires": 0, "labels": 0, "junctions": 0, "no_connects": 0, "title": "", "svgs": []}
    try:
        scene = sch.load(schematic_path)
    except Exception as exc:  # the review must still render the board
        return {"status": "unavailable", "error": str(exc), "sheets": 0, "symbols": 0, "wires": 0, "labels": 0, "junctions": 0, "no_connects": 0, "title": "", "svgs": []}
    counts = Counter(item.kind for item in scene.items)
    title = ""
    for doc in scene.docs:
        meta = doc.meta or {}
        if meta.get("title"):
            title = str(meta["title"])
            break
    return {
        "status": "parsed",
        "sheets": len(scene.docs),
        "symbols": counts.get("symbol", 0),
        "wires": counts.get("wire", 0),
        "labels": counts.get("label", 0) + counts.get("global_label", 0) + counts.get("hierarchical_label", 0),
        "junctions": counts.get("junction", 0),
        "no_connects": counts.get("no_connect", 0),
        "title": title,
        "docs": [{"name": doc.name, "kind": doc.kind, "title": (doc.meta or {}).get("title", "")} for doc in scene.docs],
        "svgs": [{"name": doc.name, "svg": _schematic_svg(doc)} for doc in scene.docs],
    }


def _segment_stats(board_path: Path, board):
    stats = {"orthogonal": 0, "diagonal": 0, "other": 0, "length_mm": 0.0, "by_layer": Counter(), "by_net": defaultdict(float)}
    try:
        tree = sexpr.parse_file(board_path)
        segments = [node for node in tree[1:] if isinstance(node,list) and node and node[0] in ("segment","arc")]
    except Exception:
        return stats
    for track, node in zip(board.tracks, segments):
        start, end = sexpr.floats(node, "start"), sexpr.floats(node, "end")
        if len(start) < 2 or len(end) < 2:
            continue
        dx, dy = end[0] - start[0], end[1] - start[1]
        length = track_length({"a":start[:2],"b":end[:2],**({"mid":sexpr.floats(node,"mid")} if track.arc else {})})
        stats["length_mm"] += length
        stats["by_layer"][track.layer] += length
        if track.net:
            stats["by_net"][track.net] += length
        if track.arc:
            stats["other"] += 1
            continue
        angle = abs(math.degrees(math.atan2(dy, dx))) % 90.0
        if min(angle, 90.0 - angle) < 0.01:
            stats["orthogonal"] += 1
        elif abs(angle - 45.0) < 0.01:
            stats["diagonal"] += 1
        else:
            stats["other"] += 1
    return stats


def _zone_stats(board):
    rows = []
    for zone in board.zones:
        if zone.keepout:
            rows.append({
                "id": zone.id or zone.name or "keepout",
                "net": zone.net or "",
                "layers": list(zone.layers),
                "keepout": True,
                "priority": zone.priority,
                "outline_area": float(zone.outline.area) if zone.outline is not None else 0.0,
                "fill_area": 0.0,
            })
            continue
        fill_area = sum(float(fill.area) for fill in zone.fills if fill is not None)
        rows.append({
            "id": zone.id or zone.name or "zone",
            "net": zone.net or "",
            "layers": list(zone.layers),
            "keepout": False,
            "priority": zone.priority,
            "outline_area": float(zone.outline.area) if zone.outline is not None else 0.0,
            "fill_area": fill_area,
        })
    return rows


def _natural_key(value):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", str(value))]


def _component_rows(board):
    by_part = defaultdict(list)
    for pad in board.pads:
        by_part[pad.part].append(pad)
    rows = []
    for part in board.parts:
        pads = sorted(by_part.get(part["id"], []), key=lambda pad: _natural_key(pad.number))
        nets = sorted({pad.net for pad in pads if pad.net})
        boxes = [pad.geometry.bounds for pad in pads if pad.geometry is not None and not pad.geometry.is_empty]
        if boxes:
            bbox = [min(box[0] for box in boxes), min(box[1] for box in boxes), max(box[2] for box in boxes), max(box[3] for box in boxes)]
        else:
            bbox = None
        layer = str(part.get("layer", ""))
        side = "Top" if layer.startswith("F.") else "Bottom" if layer.startswith("B.") else layer
        rows.append({
            "ref": str(part.get("reference") or part.get("id") or ""),
            "value": str(part.get("value") or ""),
            "footprint": str(part.get("library") or ""),
            "side": side,
            "layer": layer,
            "x": float(part.get("at", [0, 0])[0]),
            "y": float(part.get("at", [0, 0])[1]),
            "angle": float(part.get("angle", 0.0)),
            "pins": [pad.number for pad in pads],
            "nets": nets,
            "dnp": bool(part.get("dnp")),
            "on_board": bool(part.get("on_board", True)),
            "bbox": bbox,
        })
    rows.sort(key=lambda row: _natural_key(row["ref"]))
    return rows


GROUND_NETS = frozenset(("GND", "AGND", "PGND", "DGND", "GROUND"))


def _layer_color(layer: str) -> str:
    return COPPER_LAYER_COLORS.get(layer, NEUTRAL_COPPER)


def _ring(coords) -> str:
    points = list(coords)
    if not points:
        return ""
    return "M " + " L ".join(f"{float(x):.3f},{float(y):.3f}" for x, y in points) + " Z"


def _geom_path(geometry) -> str:
    if geometry is None or geometry.is_empty:
        return ""
    if isinstance(geometry, Polygon):
        return _ring(geometry.exterior.coords) + "".join(_ring(ring.coords) for ring in geometry.interiors)
    if isinstance(geometry, (MultiPolygon, GeometryCollection)):
        return " ".join(_geom_path(item) for item in geometry.geoms)
    if isinstance(geometry, LineString):
        points = list(geometry.coords)
        if not points:
            return ""
        return "M " + " L ".join(f"{float(x):.3f},{float(y):.3f}" for x, y in points)
    if isinstance(geometry, Point):
        x, y = float(geometry.x), float(geometry.y)
        return f"M {x - 0.05:.3f},{y:.3f} L {x + 0.05:.3f},{y:.3f}"
    return ""


def _svg_text(x, y, text, *, size=0.9, anchor="middle", color="#243349"):
    return (
        f'<text x="{x:.3f}" y="{y:.3f}" text-anchor="{anchor}" font-family="Arial, sans-serif" '
        f'font-size="{size:.2f}" fill="{color}" paint-order="stroke" stroke="#ffffff" stroke-width="0.28" '
        f'stroke-linejoin="round">{html_mod.escape(str(text))}</text>'
    )


def _board_bounds(board):
    geometry = board.outline
    if geometry is None or geometry.is_empty:
        boxes = [pad.geometry.bounds for pad in board.pads if pad.geometry is not None and not pad.geometry.is_empty]
        boxes += [track.geometry.bounds for track in board.tracks if track.geometry is not None and not track.geometry.is_empty]
        if not boxes:
            return 0.0, 0.0, 20.0, 20.0
        return min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
    return geometry.bounds


def _board_svg(board, *, mode="placement", quick=False):
    minx, miny, maxx, maxy = _board_bounds(board)
    width, height = max(maxx - minx, 1.0), max(maxy - miny, 1.0)
    margin = max(1.0, min(width, height) * 0.035)
    view = f"{minx - margin:.3f} {miny - margin:.3f} {width + 2 * margin:.3f} {height + 2 * margin:.3f}"
    copper_layers = list(board.copper_layers)
    components = _component_rows(board)
    parts = []
    parts.append(f'<svg class="board-svg" viewBox="{view}" preserveAspectRatio="xMidYMid meet" data-view="{mode}" xmlns="http://www.w3.org/2000/svg">')
    parts.append(f'<rect x="{minx - margin:.3f}" y="{miny - margin:.3f}" width="{width + 2 * margin:.3f}" height="{height + 2 * margin:.3f}" fill="#ffffff"/>')
    if board.outline is not None and not board.outline.is_empty:
        path = _geom_path(board.outline)
        parts.append(f'<path d="{path}" fill="#f3f4f5" fill-rule="evenodd" stroke="#58636c" stroke-width="0.28"/>')
    if mode == "routing":
        # Draw ground first so a plane on another visible layer cannot wash out power copper.
        for zone in sorted(board.zones, key=lambda zone: (zone.net or "").upper() not in GROUND_NETS):
            if zone.keepout or zone.outline is None:
                continue
            ground = (zone.net or "").upper() in GROUND_NETS
            for layer in zone.layers:
                if layer not in copper_layers:
                    continue
                color = _layer_color(layer)
                if quick:
                    opacity = "0.08" if ground else "0.55"
                    parts.append(f'<path d="{_geom_path(zone.outline)}" fill="{color}" fill-rule="evenodd" opacity="{opacity}" data-layer="{layer}"/>')
                    continue
                fills = [fill for fill, fill_layer in zip(zone.fills, zone.fill_layers) if fill_layer == layer]
                if fills:
                    for fill in fills:
                        opacity = "0.18" if ground else "0.78"
                        parts.append(f'<path d="{_geom_path(fill)}" fill="{color}" fill-rule="evenodd" opacity="{opacity}" data-layer="{layer}"/>')
                else:
                    opacity = "0.10" if ground else "0.45"
                    parts.append(f'<path d="{_geom_path(zone.outline)}" fill="{color}" fill-rule="evenodd" opacity="{opacity}" data-layer="{layer}"/>')
        for track in board.tracks:
            if track.geometry is None or track.layer not in copper_layers:
                continue
            color = _layer_color(track.layer)
            parts.append(f'<path d="{_geom_path(track.geometry)}" fill="{color}" fill-rule="evenodd" opacity="0.92" data-layer="{track.layer}"/>')
        for via in board.vias:
            if via.geometry is None:
                continue
            layers = " ".join(layer for layer in via.layers if layer in copper_layers)
            parts.append(f'<path d="{_geom_path(via.geometry)}" fill="{NEUTRAL_COPPER}" fill-rule="evenodd" data-layers="{layers}"/>')
    if mode not in ("plan", "pdn"):
        for pad in board.pads:
            if pad.geometry is None or pad.geometry.is_empty:
                continue
            pad_layers = [layer for layer in pad.layers if layer in copper_layers]
            color = _layer_color(pad_layers[0]) if mode == "routing" and len(pad_layers) == 1 else NEUTRAL_COPPER
            layers = " ".join(pad_layers)
            parts.append(f'<path d="{_geom_path(pad.geometry)}" fill="{color}" fill-rule="evenodd" opacity="0.78" stroke="{color}" stroke-width="0.04" data-layers="{layers}"/>')
    for hole in board.holes:
        if hole.geometry is None:
            continue
        parts.append(f'<path d="{_geom_path(hole.geometry)}" fill="#f7f8fa" fill-rule="evenodd" stroke="#8a8f98" stroke-width="0.08"/>')
    if mode in ("placement", "plan"):
        for row in components:
            if row["bbox"]:
                x0, y0, x1, y1 = row["bbox"]
                parts.append(f'<rect x="{x0 - 0.25:.3f}" y="{y0 - 0.25:.3f}" width="{x1 - x0 + 0.5:.3f}" height="{y1 - y0 + 0.5:.3f}" fill="none" stroke="#9aa6b2" stroke-width="0.08" stroke-dasharray="0.6 0.4"/>')
    if mode == "pdn":
        parts.append('<g id="pdn-labels">')
    for row in components:
        if row["bbox"]:
            x = (row["bbox"][0] + row["bbox"][2]) / 2
            y = row["bbox"][1] - 0.45
        else:
            x, y = row["x"], row["y"] - 0.45
        parts.append(_svg_text(x, y, row["ref"], size=max(0.75, min(1.2, width / 60.0)),
                               color="#77818a" if mode == "pdn" else "#243349"))
    if mode == "pdn":
        parts.append("</g>")
    parts.append("</svg>")
    return "".join(parts)


def _image_entries(artifacts, categories=None):
    render = artifacts.get("render")
    if render is None:
        return []
    manifest = _load_json(render / "manifest.json") or {}
    names = list((manifest.get("files") or {}).keys()) if isinstance(manifest.get("files"), dict) else []
    if not names:
        names = [path.name for path in sorted(render.glob("*.png"))]
        names += [f"schematic-sheets/{path.name}" for path in sorted((render / "schematic-sheets").glob("*.png"))]
    order = [
        "schematic.png", "pcb-top.png", "pcb-top-3d.png", "pcb-bottom.png", "pcb-bottom-3d.png",
        "pcb-all-layers.png", "pcb-inner1.png", "pcb-inner2.png", "pcb-inner3.png",
    ]
    names.sort(key=lambda name: (order.index(name) if name in order else len(order), name))
    entries = []
    seen = set()
    total = 0
    for name in names:
        if not name.lower().endswith(".png"):
            continue
        path = render / name
        if not path.is_file():
            continue
        if name.startswith("schematic"):
            category = "schematic"
        elif "3d" in name:
            category = "3d"
        else:
            category = "pcb"
        if categories is not None and category not in categories:
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        if len(data) > MAX_IMAGE_BYTES or total + len(data) > 20_000_000:
            continue
        digest = hashlib.sha256(data).hexdigest()
        # The two assembly sides are separately meaningful even on a symmetric PCB.
        if digest in seen and category != "3d":
            continue
        seen.add(digest)
        total += len(data)
        entries.append({
            "name": name,
            "category": category,
            "data": "data:image/png;base64," + base64.b64encode(data).decode("ascii"),
        })
    return entries


def _svg_entries(artifacts):
    entries = []
    for path in artifacts.get("svgs") or []:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        if len(text) > MAX_SVG_BYTES or not text.lstrip().startswith("<svg"):
            continue
        entries.append({"name": path.name, "svg": text})
    return entries


def _text_status(text: str) -> str:
    lowered = text.lower()
    if re.search(r"\b0\b[^\n]*(finding|violation|error)", lowered):
        return "pass"
    if "clean" in lowered or "pass" in lowered or "verified" in lowered:
        return "pass"
    if "fail" in lowered or "error" in lowered or "violation" in lowered:
        return "review"
    return "see report"


def _json_status(data) -> str:
    if not isinstance(data, dict):
        return "see report"
    status = str(data.get("status") or data.get("result") or "").strip().lower()
    if status in ("complete", "pass", "passed", "clean", "verified", "ok", "success"):
        return "pass"
    if status in ("fail", "failed", "error", "rejected"):
        return "fail"
    if status:
        return "review"
    return "see report"


def _verification_entries(artifacts):
    roots = []
    if artifacts.get("verification") is not None:
        roots.append(artifacts["verification"])
    roots.extend(artifacts.get("roots") or [])
    seen = set()
    entries = []
    specs = [
        ("Final delivery verification", "delivery-verification.json", "json"),
        ("Final ERC", "delivery-erc.json", "json"),
        ("Final parity", "delivery-parity.json", "json"),
        ("Final DRC", "delivery-drc.json", "json"),
        ("ERC", "erc.txt", "text"),
        ("DRC", "drc.json", "drc"),
        ("Native DRC", "native-drc.json", "drc"),
        ("Parity", "parity.txt", "text"),
        ("Native parity", "native-parity.txt", "text"),
        ("Native verification", "native-verification.json", "json"),
        ("Acceptance", "acceptance.json", "json"),
        ("Fill report", "fill-report.json", "json"),
        ("Routing audit", "audit.json", "json"),
        ("Mechanical placement", "mechanical-placement.json", "json"),
    ]
    for root in roots:
        for label, filename, kind in specs:
            path = root / filename
            if not path.is_file() or path.resolve() in seen:
                continue
            seen.add(path.resolve())
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                continue
            raw = text
            status = "see report"
            summary = ""
            if kind == "drc":
                data = _load_json(path)
                if isinstance(data, dict):
                    findings = data.get("findings") or []
                    counts = Counter(str(item.get("severity", "info")) for item in findings if isinstance(item, dict))
                    rules = Counter(str(item.get("rule", "")) for item in findings if isinstance(item, dict))
                    status = "pass" if not findings else "review"
                    summary = f"{len(findings)} findings"
                    if counts:
                        summary += " · " + ", ".join(f"{name} {count}" for name, count in sorted(counts.items()))
                    if rules:
                        summary += " · " + ", ".join(f"{rule} {count}" for rule, count in rules.most_common(4))
            elif kind == "json":
                data = _load_json(path)
                status = _json_status(data)
                if isinstance(data, dict):
                    parts = []
                    for key in ("status", "result", "findings", "open_nets", "shorts", "components", "pins", "coverage"):
                        if key in data and not isinstance(data[key], (dict, list)):
                            parts.append(f"{key}: {data[key]}")
                    summary = " · ".join(parts[:4])
            else:
                status = _text_status(text)
                summary = " ".join(text.strip().splitlines()[:2])[:240]
            entries.append({
                "label": label,
                "path": str(path),
                "status": status,
                "summary": summary,
                "raw": raw[:120_000],
                "kind": kind,
            })
    return entries


def _part_label(row):
    return f"{row['value']} ({row['ref']})" if row.get("value") else row["ref"]


def _derive_roles(components):
    def haystack(row):
        return f"{row.get('value', '')} {row.get('footprint', '')}".lower()

    usb = [row for row in components if any(token in haystack(row) for token in ("usb", "16u2", "8u2"))]
    usb_refs = {row["ref"] for row in usb}
    controllers = [
        row for row in components
        if any(token in haystack(row) for token in (
            "atmega", "stm32", "esp32", "esp8266", "rp2040", "nrf5", "efr32", "msp430", "samd", "pic16", "pic18"
        )) and row["ref"] not in usb_refs
    ]
    controller = max(controllers, key=lambda row: len(row["pins"]), default=None)
    regulators = [
        row for row in components
        if any(token in haystack(row) for token in (
            "regulator", "ldo", "lp2985", "ncp1117", "1117", "tps", "mcp1700", "ap2112", "lm317", "lm78", "mic29",
            "lmr", "buck", "switching"
        ))
    ]
    rows = []
    if controller:
        rows.append(("Controller", _part_label(controller)))
    if usb:
        labels = sorted({_part_label(row) for row in usb})
        rows.append(("USB", ", ".join(labels)))
    if regulators:
        labels = sorted({_part_label(row) for row in regulators})
        rows.append(("Power", ", ".join(labels)))
    return rows


def _specification(board, components, schematic, review_spec):
    if isinstance(review_spec.get("specification"), list):
        result = []
        for row in review_spec["specification"]:
            if isinstance(row, dict):
                result.append({
                    "requirement": str(row.get("requirement") or row.get("label") or ""),
                    "design": str(row.get("design") or row.get("value") or ""),
                    "note": str(row.get("note") or ""),
                })
        if result:
            return result
    minx, miny, maxx, maxy = _board_bounds(board)
    width, height = maxx - minx, maxy - miny
    layers = ", ".join(board.copper_layers)
    min_width = min((track.width for track in board.tracks if track.width > 0), default=0.0)
    plane_nets = sorted({zone.net for zone in board.zones if zone.net and any(layer.startswith("In") for layer in zone.layers)})
    planes = ", ".join(plane_nets) if plane_nets else ""
    thickness = f"{board.thickness_mm:.2f} mm" if board.thickness_mm else "thickness not recorded"
    manufacturer = project_config.manufacturer_selection(board.path)
    rows = []
    rows.extend(_derive_roles(components))
    rows.extend([
        ("Mechanical", f"{width:.2f} × {height:.2f} mm"),
        ("PCB", f"{len(board.copper_layers)} layers, {thickness}" + (f", {planes}" if planes else "")),
        ("Routing", f"{len(board.tracks)} tracks, {len(board.vias)} vias, minimum width {min_width:.2f} mm" if board.tracks else "not routed"),
        ("Components", f"{len(components)} placed footprints"),
        ("Nets", f"{len(board.nets)} nets"),
        ("Pads", f"{len(board.pads)} pads"),
        ("Planes", planes or "none recorded"),
    ])
    if manufacturer:
        label = " / ".join(str(manufacturer.get(key)) for key in ("name", "profile", "stackup") if manufacturer.get(key))
        if label:
            rows.append(("Manufacturer", label))
    if schematic.get("status") == "parsed":
        rows.append(("Schematic", f"{schematic['sheets']} sheets, {schematic['symbols']} symbols, {schematic['wires']} wires"))
    return [{"requirement": key, "design": value, "note": ""} for key, value in rows]


def _collect(project_path: Path, board_path: Path, *, quick=False):
    board = pcb_model.load(board_path)
    artifacts = _find_artifacts(project_path)
    review_spec = _review_spec(project_path, artifacts)
    schematic = _schematic_stats(_project_schematic(project_path))
    components = _component_rows(board)
    segment = _segment_stats(board_path, board)
    zones = _zone_stats(board)
    verification = _verification_entries(artifacts)
    images = _image_entries(artifacts, categories={"3d"})
    svgs = []
    minx, miny, maxx, maxy = _board_bounds(board)
    title = str(review_spec.get("title") or schematic.get("title") or "").strip()
    if not title:
        title = project_path.stem.replace("-", " ").replace("_", " ").title()
    subtitle = str(review_spec.get("subtitle") or f"{project_path.stem} · {maxx - minx:.2f} × {maxy - miny:.2f} mm")
    spec_rows = _specification(board, components, schematic, review_spec)
    pdn_data = pdn.build_viewer_data(project_path)
    board_svg = _board_svg(board, mode="placement")
    plan_svg = _board_svg(board, mode="plan")
    routing_svg = _board_svg(board, mode="routing", quick=quick)
    pdn_svg = _board_svg(board, mode="pdn") if pdn_data.get("results") else ""
    return {
        "schema": REVIEW_SCHEMA,
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "project": {
            "name": project_path.stem,
            "path": str(project_path),
            "board": str(board_path),
            "directory": str(project_path.parent),
            "title": title,
            "subtitle": subtitle,
        },
        "board": {
            "bounds": [minx, miny, maxx, maxy],
            "width_mm": maxx - minx,
            "height_mm": maxy - miny,
            "thickness_mm": board.thickness_mm,
            "material": board.material,
            "copper_layers": list(board.copper_layers),
            "layers": list(board.layers),
            "nets": len(board.nets),
            "parts": len(board.parts),
            "pads": len(board.pads),
            "tracks": len(board.tracks),
            "vias": len(board.vias),
            "zones": len(board.zones),
            "outline_closed": board.outline_closed,
            "unsupported": list(board.unsupported),
            "approximations": list(board.approximations),
        },
        "specification": spec_rows,
        "components": components,
        "schematic": schematic,
        "routing": {
            "min_width": min((track.width for track in board.tracks if track.width > 0), default=0.0),
            "max_width": max((track.width for track in board.tracks), default=0.0),
            "segment": {
                "orthogonal": segment["orthogonal"],
                "diagonal": segment["diagonal"],
                "other": segment["other"],
                "length_mm": segment["length_mm"],
                "by_layer": dict(segment["by_layer"]),
            },
            "zones": zones,
        },
        "verification": verification,
        "images": images,
        "svgs": svgs,
        "artifacts": {
            "render": str(artifacts["render"]) if artifacts.get("render") else None,
            "verification": str(artifacts["verification"]) if artifacts.get("verification") else None,
            "manufacturing": str(artifacts["manufacturing"]) if artifacts.get("manufacturing") else None,
            "scene": str(artifacts["scene"]) if artifacts.get("scene") else None,
            "board_json": str(artifacts["board_json"]) if artifacts.get("board_json") else None,
        },
        "review_spec": review_spec,
        "board_svg": board_svg,
        "pdn_svg": pdn_svg,
        "power_html": build_power_view(board, geom_path=_geom_path, board_panel=_board_panel, svg_text=_svg_text),
        "plan_svg": plan_svg,
        "routing_svg": routing_svg,
        "pdn": pdn_data,
    }


def _pill(status: str) -> str:
    css = status.replace(" ", "-")
    return f'<span class="pill {html_mod.escape(css)}">{html_mod.escape(status)}</span>'


def _image_gallery(images, category):
    selected = [image for image in images if image["category"] == category]
    if not selected:
        return ""
    cards = []
    for image in selected:
        cards.append(
            f'<figure class="image-card"><img src="{image["data"]}" alt="{html_mod.escape(image["name"])}" loading="lazy">'
            f'<figcaption>{html_mod.escape(image["name"])}</figcaption></figure>'
        )
    return '<div class="image-grid">' + "".join(cards) + "</div>"


def _svg_gallery(svgs, *, exclude=()):
    selected = [entry for entry in svgs if entry["name"] not in exclude]
    if not selected:
        return ""
    cards = []
    for entry in selected:
        cards.append(
            f'<figure class="image-card"><div class="svg-card">{entry["svg"]}</div>'
            f'<figcaption>{html_mod.escape(entry["name"])}</figcaption></figure>'
        )
    return '<div class="image-grid">' + "".join(cards) + "</div>"


def _board_panel(svg, *, layer_toolbar=False, layers=None):
    buttons = ""
    if layer_toolbar and layers:
        buttons = '<div class="layer-toolbar"><button data-layer="all" class="active">All</button>' + "".join(
            f'<button data-layer="{html_mod.escape(layer)}">{html_mod.escape(layer)}</button>' for layer in layers
        ) + "</div>"
    return (
        '<div class="board-view">'
        '<div class="board-toolbar">'
        '<button data-zoom="out" title="Zoom out">−</button>'
        '<button data-zoom="fit" title="Fit board">Fit</button>'
        '<button data-zoom="in" title="Zoom in">+</button>'
        '</div>'
        + buttons +
        f'<div class="board-canvas">{svg}</div>'
        '</div>'
    )


def _component_table(components):
    rows = []
    for row in components:
        search = " ".join([row["ref"], row["value"], row["footprint"], row["side"]]).lower()
        rows.append(
            f'<tr data-search="{html_mod.escape(search)}" data-side="{html_mod.escape(row["side"])}">'
            f'<td><strong>{html_mod.escape(row["ref"])}</strong></td>'
            f'<td>{html_mod.escape(row["value"])}</td>'
            f'<td class="mono">{html_mod.escape(row["footprint"])}</td>'
            f'<td>{html_mod.escape(row["side"])}</td>'
            f'<td class="num">{row["x"]:.2f}, {row["y"]:.2f}</td>'
            f'<td class="num">{row["angle"]:.1f}°</td>'
            f'<td class="num">{len(row["pins"])}</td>'
            f'<td class="mono">{html_mod.escape(", ".join(row["nets"][:6]))}{"…" if len(row["nets"]) > 6 else ""}</td>'
            f'<td>{_pill("DNP" if row["dnp"] else "placed")}</td>'
            '</tr>'
        )
    return (
        '<div class="table-tools">'
        '<input id="component-search" type="search" placeholder="Filter components by reference, value or footprint">'
        '<select id="component-side"><option value="">All sides</option><option>Top</option><option>Bottom</option></select>'
        '<span id="component-count" class="muted"></span>'
        '</div>'
        '<div class="table-wrap"><table id="component-table"><thead><tr>'
        '<th>Ref</th><th>Value</th><th>Footprint</th><th>Side</th><th>Position (mm)</th><th>Angle</th><th>Pins</th><th>Nets</th><th>Status</th>'
        '</tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>'
    )


def _schematic_gallery(schematic):
    selected = schematic.get("svgs") or []
    if not selected:
        return '<p class="pending">No kicad-scene schematic drawing is available. Open the native KiCad project for the edited schematic.</p>'
    tabs = "".join(
        f'<button data-schematic="{index}" class="{"active" if index == 0 else ""}">{html_mod.escape(entry["name"])}</button>'
        for index, entry in enumerate(selected)
    )
    pages = "".join(
        f'<div class="schematic-page {"active" if index == 0 else ""}" data-index="{index}">'
        f'{entry["svg"]}</div>'
        for index, entry in enumerate(selected)
    )
    return (
        '<div class="schematic-view">'
        f'<div class="schematic-tabs">{tabs}</div>'
        '<div class="schematic-tools">'
        '<div class="schematic-toolbar">'
        '<button data-schematic-zoom="out" title="Zoom out" aria-label="Zoom out">&minus;</button>'
        '<button data-schematic-zoom="fit" title="Fit the whole sheet">Fit</button>'
        '<button data-schematic-zoom="in" title="Zoom in" aria-label="Zoom in">+</button>'
        '<span class="schematic-zoom-readout" aria-live="polite"></span>'
        '</div>'
        '<span class="schematic-hint">Drag to pan. Use + to inspect small labels.</span>'
        '</div>'
        f'<div class="schematic-frame">{pages}</div>'
        f'<div class="schematic-caption">{html_mod.escape(selected[0]["name"])}</div>'
        '</div>'
    )


def _schematic_section(schematic):
    stats = (
        f'<div class="metric-grid">'
        f'<div class="metric"><span>Sheets</span><strong>{schematic["sheets"]}</strong></div>'
        f'<div class="metric"><span>Symbols</span><strong>{schematic["symbols"]}</strong></div>'
        f'<div class="metric"><span>Wires</span><strong>{schematic["wires"]}</strong></div>'
        f'<div class="metric"><span>Labels</span><strong>{schematic["labels"]}</strong></div>'
        f'<div class="metric"><span>Junctions</span><strong>{schematic["junctions"]}</strong></div>'
        f'<div class="metric"><span>No-connects</span><strong>{schematic["no_connects"]}</strong></div>'
        '</div>'
    )
    return stats + _schematic_gallery(schematic)


def _verification_section(entries):
    if not entries:
        return '<p class="pending">No verification artifacts were found beside this project. ERC, DRC, parity and acceptance remain pending.</p>'
    cards = []
    for entry in entries:
        raw = html_mod.escape(entry["raw"])
        cards.append(
            f'<details class="verification-card">'
            f'<summary><span><strong>{html_mod.escape(entry["label"])}</strong>'
            f'<span class="muted mono" title="{html_mod.escape(entry["path"])}">{html_mod.escape(Path(entry["path"]).name)}</span></span>{_pill(entry["status"])}</summary>'
            f'<p>{html_mod.escape(entry["summary"])}</p>'
            f'<pre>{raw}</pre></details>'
        )
    return "".join(cards)


def _zone_table(zones):
    if not zones:
        return '<p class="pending">No zone or plane records were found.</p>'
    rows = []
    for zone in zones:
        rows.append(
            '<tr>'
            f'<td class="mono">{html_mod.escape(zone["id"])}</td>'
            f'<td>{html_mod.escape(zone["net"])}</td>'
            f'<td class="mono">{html_mod.escape(", ".join(zone["layers"]))}</td>'
            f'<td class="num">{zone["priority"]}</td>'
            f'<td class="num">{zone["fill_area"]:.1f} mm²</td>'
            f'<td>{_pill("keepout" if zone["keepout"] else "copper")}</td>'
            '</tr>'
        )
    return '<div class="table-wrap"><table><thead><tr><th>Zone</th><th>Net</th><th>Layers</th><th>Priority</th><th>Filled area</th><th>Type</th></tr></thead><tbody>' + "".join(rows) + '</tbody></table></div>'


def _pdn_legend_gradient():
    stops = ", ".join(
        f"rgb({red},{green},{blue}) {position * 100:.0f}%"
        for position, (red, green, blue) in pdn.render.PALETTE
    )
    return f"linear-gradient(90deg,{stops})"


def _pdn_base_svg(base_svg, results):
    first = results[0]
    mesh = first["mesh"]
    origin = mesh["origin_mm"]
    width, height = (size * mesh["cell_mm"] for size in mesh["shape"])
    image = (
        '<defs><clipPath id="pdn-copper-clip" clipPathUnits="userSpaceOnUse">'
        '<path id="pdn-copper-path" d="" fill-rule="evenodd" clip-rule="evenodd"/>'
        '</clipPath></defs>'
        '<path id="pdn-copper-background" d="" fill="#c2c8cf" fill-rule="evenodd"/>'
        f'<image id="pdn-heatmap" x="{origin[0]}" y="{origin[1]}" '
        f'width="{width}" height="{height}" preserveAspectRatio="none" '
        'clip-path="url(#pdn-copper-clip)" href="" style="image-rendering:pixelated"/>'
    )
    radius = max(0.25, min(0.65, min(width, height) * 0.01))
    markers = []
    def mark(scenario, net, layer, x, y, color, label, ground=False):
        fill = "none" if ground else color
        return (
            f'<g data-pdn-scenario="{html_mod.escape(str(scenario), quote=True)}" '
            f'data-pdn-net="{html_mod.escape(str(net), quote=True)}" '
            f'data-pdn-layer="{html_mod.escape(str(layer or ""), quote=True)}">'
            f'<circle cx="{x:.3f}" cy="{y:.3f}" r="{radius:.3f}" fill="{fill}" '
            f'stroke="{color if ground else "#fff"}" stroke-width="{radius * .25:.3f}"/>'
            f'<title>{html_mod.escape(str(label))}</title></g>'
        )
    for result in results:
        scenario = result["scenario"]
        for terminal in result.get("terminals") or []:
            role = terminal.get("role")
            label = f'{role}: {terminal.get("id", terminal.get("pad", ""))}'
            color = "#147a39" if role == "source" else "#273c84"
            if terminal.get("at"):
                markers.append(mark(scenario, terminal.get("net", ""), terminal.get("layer"),
                                    *terminal["at"], color, label))
            if terminal.get("ground_at"):
                markers.append(mark(scenario, terminal.get("ground_net", ""), terminal.get("ground_layer"),
                                    *terminal["ground_at"], color, label + " (return)", True))
        for hotspot in result.get("bottlenecks") or []:
            if hotspot.get("at"):
                markers.append(mark(scenario, hotspot.get("net", ""), hotspot.get("layer"),
                                    *hotspot["at"], "#c47f2a", "Current-density hotspot"))
    # Append to the native-coordinate SVG root, never inside a nested group.
    end = base_svg.rfind("</svg>")
    if end < 0:
        return base_svg
    index = base_svg.find('<g id="pdn-labels">')
    if index < 0:
        index = end
    return base_svg[:index] + image + base_svg[index:end] + "".join(markers) + base_svg[end:]


def _pdn_details(result):
    summary = result.get("summary") or {}
    inner = summary.get("summary") or {}
    rows = []
    for source in inner.get("sources") or []:
        rows.append(
            "<tr>"
            f"<td>Source</td><td>{html_mod.escape(str(source.get('id', '')))}</td>"
            f"<td>{html_mod.escape(str(source.get('net', '')))}</td>"
            f"<td class=\"num\">{float(source.get('current_a', 0.0)):.4f} A</td>"
            f"<td class=\"num\">{float(source.get('voltage_v', 0.0)):.4f} V</td>"
            "<td class=\"num\">—</td><td class=\"num\">—</td>"
            f"<td>{_pill('source')}</td>"
            f"<td>{html_mod.escape(str(source.get('provenance', '')))} ({html_mod.escape(str(source.get('status', '')))})</td>"
            "</tr>"
        )
    for load in inner.get("loads") or []:
        rows.append(
            "<tr>"
            f"<td>Load</td><td>{html_mod.escape(str(load.get('id', '')))}</td>"
            f"<td>{html_mod.escape(str(load.get('net', '')))}</td>"
            f"<td class=\"num\">{float(load.get('current_a', 0.0)):.4f} A</td>"
            f"<td class=\"num\">{float(load.get('voltage_v', 0.0)):.4f} V</td>"
            f"<td class=\"num\">{float(load.get('drop_mv', 0.0)):.3f} mV</td>"
            f"<td class=\"num\">{float(load.get('budget_mv', 0.0)):.3f} mV</td>"
            f"<td>{_pill('pass' if load.get('pass') else 'fail')}</td>"
            f"<td>{html_mod.escape(str(load.get('provenance', '')))} ({html_mod.escape(str(load.get('status', '')))})</td>"
            "</tr>"
        )
    terminal_table = (
        '<div class="table-wrap"><table><thead><tr><th>Type</th><th>ID</th><th>Net</th><th>Current</th><th>Voltage</th>'
        '<th>Drop</th><th>Budget</th><th>Result</th><th>Evidence</th></tr></thead><tbody>'
        + "".join(rows) + "</tbody></table></div>"
    )
    via_rows = []
    for via in (result.get("vias") or [])[:12]:
        via_rows.append(
            "<tr>"
            f"<td class=\"mono\">{html_mod.escape(str(via.get('id', '')))}</td>"
            f"<td>{html_mod.escape(str(via.get('net', '')))}</td>"
            f"<td class=\"mono\">{html_mod.escape(' / '.join(via.get('layers', [])))}</td>"
            f"<td class=\"num\">{float(via.get('current_a', 0.0)) * 1000:.2f} mA</td>"
            f"<td class=\"num\">{float(via.get('resistance_ohm', 0.0)) * 1000:.3f} mΩ</td>"
            "</tr>"
        )
    via_table = ""
    if via_rows:
        via_table = (
            '<h4>Barrel currents</h4><div class="table-wrap"><table><thead><tr><th>Via</th><th>Net</th>'
            '<th>Layers</th><th>Current</th><th>Resistance</th></tr></thead><tbody>'
            + "".join(via_rows) + "</tbody></table></div>"
        )
    bottleneck_rows = []
    for item in (result.get("bottlenecks") or [])[:8]:
        at = item.get("at") or [0.0, 0.0]
        bottleneck_rows.append(
            "<tr>"
            f"<td>{html_mod.escape(str(item.get('layer', '')))}</td>"
            f"<td>{html_mod.escape(str(item.get('net', '')))}</td>"
            f"<td class=\"num\">{at[0]:.2f}, {at[1]:.2f}</td>"
            f"<td class=\"num\">{float(item.get('current_density_a_per_mm2', 0.0)):.3f} A/mm²</td>"
            f"<td class=\"num\">{float(item.get('power_density_w_per_mm2', 0.0)) * 1000:.3f} mW/mm²</td>"
            "</tr>"
        )
    bottleneck_table = ""
    if bottleneck_rows:
        bottleneck_table = (
            '<h4>Current-density hotspots</h4><div class="table-wrap"><table><thead><tr>'
            '<th>Layer</th><th>Net</th><th>Position (mm)</th><th>Current density</th><th>Power density</th>'
            '</tr></thead><tbody>' + "".join(bottleneck_rows) + "</tbody></table></div>"
        )
    convergence = summary.get("convergence") or {}
    warnings = result.get("warnings") or []
    assumptions = summary.get("assumptions") or []
    limitations = summary.get("limitations") or []
    diagnostics = (
        f"<p class=\"muted\">Displayed mesh cell {result['mesh'].get('cell_mm')} mm, {result['mesh'].get('node_count')} nodes, "
        f"{result['mesh'].get('edge_count')} edges. "
        f"Convergence: {convergence.get('converged')} "
        f"(coarse {convergence.get('coarse_worst_drop_mv')} mV, fine {convergence.get('fine_worst_drop_mv')} mV, "
        f"delta {convergence.get('delta_mv')} mV, tolerance {convergence.get('tolerance_mv')} mV).</p>"
        f"<p class=\"muted\">Solver {html_mod.escape(str((summary.get('solver') or {}).get('name')))} "
        f"{(summary.get('solver') or {}).get('version')}; generated {html_mod.escape(str(summary.get('generated_at', '')))}.</p>"
    )
    notes = ""
    if warnings or assumptions or limitations:
        notes = (
            "<details><summary>Assumptions and limitations</summary><ul>"
            + "".join(f"<li>{html_mod.escape(str(item))}</li>" for item in [*warnings, *assumptions, *limitations])
            + "</ul></details>"
        )
    return (
        f'<div class="pdn-result-details" data-pdn-details="{html_mod.escape(result["scenario"])}">'
        + diagnostics + terminal_table + via_table + bottleneck_table + notes + "</div>"
    )


def _pdn_section(pdn_data, base_svg):
    results = pdn_data.get("results") or []
    outdated = pdn_data.get("outdated") or []
    intent = pdn_data.get("intent")
    outdated_html = ""
    if outdated:
        items = "".join(
            f"<li><strong>{html_mod.escape(str(item.get('scenario', '')))}</strong>: "
            f"{html_mod.escape('; '.join(item.get('reasons') or []))}</li>"
            for item in outdated
        )
        outdated_html = (
            f'<details class="pdn-outdated"><summary>Outdated or failed results (not displayed)</summary><ul>{items}</ul></details>'
        )
    if not results:
        intent_file = Path(str(intent or ""))
        project_hint = intent_file.parents[2] if len(intent_file.parents) >= 3 else intent_file.parent
        return (
            '<div class="section-head"><h2>PDN</h2><span class="muted">No valid PDN result</span></div>'
            + _board_panel(base_svg)
            + '<p class="pending">No valid PDN result is available for the current PCB and intent. '
            f'Define <span class="mono">{html_mod.escape(str(intent))}</span> and run '
            f'<span class="mono">kicad-scene pdn solve {html_mod.escape(str(project_hint))}</span>.</p>'
            + outdated_html
        )
    first = results[0]
    summary = first.get("summary") or {}
    inner = summary.get("summary") or {}
    worst = inner.get("worst_load") or {}
    convergence = summary.get("convergence") or {}
    scenario_options = "".join(
        f'<option value="{html_mod.escape(result["scenario"])}">{html_mod.escape(result["scenario"])}</option>'
        for result in results
    )
    quantity_options = "".join(
        f'<option value="{html_mod.escape(item["id"])}">{html_mod.escape(item["label"])} ({html_mod.escape(item["unit"])})</option>'
        for item in pdn_data.get("quantities") or []
    )
    first_quantity = ((pdn_data.get("quantities") or [{}])[0].get("id") or "")
    default_layer = (first.get("layers") or [""])[0]
    default_net = ((first.get("nets") or [{}])[0].get("name") or "")
    candidates = {
        key: image for key, image in (first.get("images") or {}).items()
        if key.startswith(first_quantity + "|")
    }
    if candidates:
        best_key = max(candidates, key=lambda key: candidates[key].get("max", 0.0))
        _, default_layer, default_net = best_key.split("|")
    layer_options = "".join(
        f'<option{" selected" if layer == default_layer else ""}>{html_mod.escape(layer)}</option>'
        for layer in first.get("layers") or []
    )
    net_options = "".join(
        f'<option value="{html_mod.escape(net["name"])}"{" selected" if net["name"] == default_net else ""}>'
        f'{html_mod.escape(net["name"])}</option>'
        for net in first.get("nets") or []
    )
    details = "".join(_pdn_details(result) for result in results)
    data_json = json.dumps(pdn_data, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    status = str(summary.get("status", "unknown"))
    return (
        '<div class="section-head"><h2>PDN</h2><span class="muted">DC mesh samples clipped to copper · gray = unsolved · green = source · blue = load · outlined = return · local detail limited by mesh</span></div>'
        '<div class="pdn-controls">'
        f'<label>Scenario <select id="pdn-scenario">{scenario_options}</select></label>'
        f'<label>Quantity <select id="pdn-quantity">{quantity_options}</select></label>'
        f'<label>Layer <select id="pdn-layer">{layer_options}</select></label>'
        f'<label>Net <select id="pdn-net">{net_options}</select></label>'
        '</div>'
        f'<div class="summary-strip pdn-summary">'
        f'<div><span class="muted">Worst load</span><strong id="pdn-worst">{html_mod.escape(str(worst.get("id", "—")))} · {float(worst.get("drop_mv", 0.0)):.3f} mV</strong></div>'
        f'<div><span class="muted">Total loss</span><strong id="pdn-loss">{float(inner.get("total_loss_w", 0.0)) * 1000:.3f} mW</strong></div>'
        f'<div><span class="muted">Convergence</span><strong id="pdn-convergence">{html_mod.escape("converged" if convergence.get("converged") else "not converged")}</strong></div>'
        f'<div><span class="muted">Status</span><span id="pdn-status">{_pill(status)}</span></div>'
        '</div>'
        f'<div class="board-view pdn-board"><div class="board-toolbar"><button data-zoom="out">−</button><button data-zoom="fit">Fit</button><button data-zoom="in">+</button></div>'
        f'<div class="board-canvas" id="pdn-board-canvas">{_pdn_base_svg(base_svg, results)}</div></div>'
        '<div class="pdn-legend">'
        f'<div class="pdn-legend-bar" style="background:{_pdn_legend_gradient()}"></div>'
        f'<div class="pdn-legend-labels"><span id="pdn-legend-min">0</span><span id="pdn-legend-max">—</span>'
        f'<span id="pdn-legend-unit"></span></div></div>'
        '<div id="pdn-readout" class="pdn-readout">Move over the board to inspect a value.</div>'
        f'<div id="pdn-details">{details}</div>'
        + outdated_html
        + f'<script id="pdn-data" type="application/json">{data_json}</script>'
    )


def _render_html(data):
    title = html_mod.escape(data["project"]["title"])
    project_name = html_mod.escape(data["project"]["name"])
    subtitle = html_mod.escape(data["project"]["subtitle"])
    generated = html_mod.escape(data["generated_at"])
    components = data["components"]
    images = data["images"]
    spec_rows = "".join(
        f'<tr><td>{html_mod.escape(row["requirement"])}</td><td>{html_mod.escape(row["design"])}'
        + (f'<span class="muted"> {html_mod.escape(row["note"])}</span>' if row.get("note") else "")
        + '</td></tr>'
        for row in data["specification"]
    )
    nav_items = [
        ("specification", "01", "Specification"),
        ("components", "02", "Components"),
        ("schematic", "03", "Schematic"),
        ("placement", "04", "Placement plan"),
        ("pcb", "05", "PCB placement"),
        ("routing", "06", "Routing"),
        ("power", "07", "Power copper"),
        ("pdn", "08", "PDN"),
        ("enclosure", "09", "3D & enclosure"),
        ("verification", "10", "Verification"),
    ]
    nav = "".join(
        f'<button data-section="{key}"><span class="num">{number}</span>{label}</button>'
        for key, number, label in nav_items
    )
    verification = data["verification"]
    verification_status = "pending"
    if verification:
        states = {entry["status"] for entry in verification}
        verification_status = "fail" if "fail" in states else "review" if ("review" in states or "see report" in states) else "pass"
    summary = (
        f'<div class="summary-strip">'
        f'<div><span class="muted">Board</span><strong>{data["board"]["width_mm"]:.2f} × {data["board"]["height_mm"]:.2f} mm</strong></div>'
        f'<div><span class="muted">Layers</span><strong>{len(data["board"]["copper_layers"])} copper</strong></div>'
        f'<div><span class="muted">Components</span><strong>{data["board"]["parts"]}</strong></div>'
        f'<div><span class="muted">Nets</span><strong>{data["board"]["nets"]}</strong></div>'
        f'<div><span class="muted">Verification</span>{_pill(verification_status)}</div>'
        '</div>'
    )
    board_svg = data["board_svg"]
    routing_svg = data["routing_svg"]
    mechanical_svg = board_svg
    placement_svg = data["plan_svg"]
    pcb_svg = board_svg
    enclosure_images = _image_gallery(images, "3d")
    sections = {
        "specification": (
            f'<div class="section-head"><h2>Specification</h2><span class="muted">Native project facts, not design approval</span></div>'
            f'<div class="table-wrap"><table><thead><tr><th>Requirement</th><th>Design</th></tr></thead><tbody>{spec_rows}</tbody></table></div>'
            f'<h3>Mechanical reference</h3>{_board_panel(mechanical_svg)}'
            f'<details class="details"><summary>Project details</summary><pre>{html_mod.escape(json.dumps({"project": data["project"], "board": data["board"], "artifacts": data["artifacts"]}, indent=2))}</pre></details>'
        ),
        "components": (
            f'<div class="section-head"><h2>Components</h2><span class="muted">{len(components)} footprints</span></div>'
            + _component_table(components)
        ),
        "schematic": (
            f'<div class="section-head"><h2>Schematic</h2><span class="muted">kicad-scene drawing; open the native KiCad project for eeschema plots</span></div>'
            + _schematic_section(data["schematic"])
        ),
        "placement": (
            f'<div class="section-head"><h2>Placement plan</h2><span class="muted">Courtyard envelopes and placement anchors</span></div>'
            + _board_panel(placement_svg)
            + '<p class="note">Courtyard and reference overlays are derived from the native board. Mechanical fit is not proven by this view.</p>'
        ),
        "pcb": (
            f'<div class="section-head"><h2>PCB placement</h2><span class="muted">kicad-scene geometry; open the native KiCad project for native plots</span></div>'
            + _board_panel(pcb_svg)
            + '<p class="note">This is the kicad-scene board model. Native KiCad plots and the editable project remain separate.</p>'
        ),
        "routing": (
            f'<div class="section-head"><h2>Routing</h2><span class="muted">{data["routing"]["segment"]["orthogonal"]} orthogonal, {data["routing"]["segment"]["diagonal"]} diagonal, {data["routing"]["segment"]["other"]} other</span></div>'
            + f'<div class="metric-grid">'
              f'<div class="metric"><span>Tracks</span><strong>{data["board"]["tracks"]}</strong></div>'
              f'<div class="metric"><span>Vias</span><strong>{data["board"]["vias"]}</strong></div>'
              f'<div class="metric"><span>Zones</span><strong>{data["board"]["zones"]}</strong></div>'
              f'<div class="metric"><span>Min width</span><strong>{data["routing"]["min_width"]:.2f} mm</strong></div>'
              f'<div class="metric"><span>Track length</span><strong>{data["routing"]["segment"]["length_mm"]:.1f} mm</strong></div>'
              f'</div>'
            + _board_panel(routing_svg, layer_toolbar=True, layers=data["board"]["copper_layers"])
            + '<p class="note">Layer toggles and the board view are geometry only. The routing record does not establish electrical or manufacturing acceptance.</p>'
        ),
        "power": data["power_html"],
        "pdn": _pdn_section(data["pdn"], data["pdn_svg"] or data["plan_svg"]),
        "enclosure": (
            f'<div class="section-head"><h2>3D &amp; enclosure</h2><span class="muted">Board thickness and available 3D previews</span></div>'
            + f'<div class="metric-grid">'
              f'<div class="metric"><span>Board size</span><strong>{data["board"]["width_mm"]:.2f} × {data["board"]["height_mm"]:.2f} mm</strong></div>'
              f'<div class="metric"><span>Thickness</span><strong>{data["board"]["thickness_mm"]:.2f} mm</strong></div>'
              f'<div class="metric"><span>Material</span><strong>{html_mod.escape(data["board"]["material"] or "not recorded")}</strong></div>'
              f'</div>'
            + (enclosure_images or '<p class="pending">No 3D preview is available. Open the native KiCad project for native 3D and mechanical review; kicad-scene does not render 3D.</p>')
        ),
        "verification": (
            f'<div class="section-head"><h2>Verification</h2><span class="muted">Independent reports found beside the project</span></div>'
            + _verification_section(verification)
        ),
    }
    section_html = "".join(
        f'<section data-section="{key}" class="{"active" if key == "specification" else ""}">{value}</section>'
        for key, value in sections.items()
    )
    return HTML_TEMPLATE.replace("__TITLE__", title).replace("__PROJECT__", project_name).replace(
        "__SUBTITLE__", subtitle
    ).replace("__GENERATED__", generated).replace("__NAV__", nav).replace(
        "__SUMMARY__", summary
    ).replace("__SECTIONS__", section_html).replace("__STEM__", project_name)


def export_review(project: str | Path = ".", *, force: bool = False,
                  output: str | Path | None = None, quick: bool = False) -> Path:
    """Generate one self-contained review HTML beside the native project."""
    directory, project_path = _project_target(project)
    board_path = _project_board(project_path)
    target = Path(output).expanduser() if output is not None else directory / (project_path.stem + ".review.html")
    if not target.is_absolute():
        target = directory / target
    if target.exists() and not force:
        raise ValueError(f"review already exists: {target}; use --force to replace it")
    data = _collect(project_path, board_path, quick=quick)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(_render_html(data), encoding="utf-8")
    return target


def _review_source_mtime(directory: Path) -> float:
    patterns = (
        "*.kicad_pro", "*.kicad_pcb", "*.kicad_sch", "review.json",
        "simulation/pdn/intent.json", "simulation/pdn/results/*/summary.json",
        "simulation/pdn/results/*/dc.json", "render/manifest.json",
        "verification/*", "manufacturing/*",
    )
    newest = 0.0
    for pattern in patterns:
        for path in directory.glob(pattern):
            if path.is_file():
                newest = max(newest, path.stat().st_mtime)
    return newest


def launch(args) -> int:
    generated = None
    if getattr(args, "export", False):
        if getattr(args, "html", None):
            raise ValueError("--html is for launching an existing page; use --output with --export")
        generated = export_review(args.project, force=args.force, output=args.output,
                                  quick=getattr(args, "quick", False))
        directory = generated.parent
        projects = sorted(directory.glob("*.kicad_pro"))
        project = projects[0] if projects else None
        html = generated
    else:
        try:
            directory, project, html = resolve_viewer(args.project, args.html)
            if (project is not None and not getattr(args, "no_refresh", False)
                    and _review_source_mtime(project.parent) > html.stat().st_mtime):
                generated = export_review(project, force=True,
                                          quick=getattr(args, "quick", False))
                html = generated
                directory = generated.parent
        except ValueError as original:
            if getattr(args, "html", None):
                raise
            try:
                directory, project = _project_target(args.project)
            except ValueError:
                raise original
            generated = export_review(project, force=True,
                                      quick=getattr(args, "quick", False))
            html = generated
            directory = generated.parent
    uri = html.as_uri()
    result = {
        "schema": "kicad-scene-viewer/1",
        "project_root": str(directory),
        "project": str(project) if project else None,
        "viewer": str(html),
        "uri": uri,
        "generated": str(generated) if generated else None,
        "browser_requested": not args.no_open,
        "browser_opened": None,
    }
    code = 0
    if not args.no_open:
        try:
            result["browser_opened"] = bool(webbrowser.open(uri, new=2))
        except (OSError, webbrowser.Error) as exc:
            result["browser_opened"] = False
            result["diagnostic"] = str(exc)
        if not result["browser_opened"]:
            result.setdefault("diagnostic", "No browser accepted the launch; open the returned HTML manually.")
            code = 1
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(html)
        if code:
            print(result["diagnostic"], file=sys.stderr)
    return code


def add_parser(sub):
    viewer = sub.add_parser("viewer", help="open or generate a project's local engineering review viewer")
    viewer.add_argument("project", nargs="?", default=".",
                        help="project directory or .kicad_pro (default: current directory)")
    viewer.add_argument("--html", help="explicit existing HTML path, relative to project directory")
    viewer.add_argument("--export", action="store_true",
                        help="generate one self-contained review HTML beside the project")
    viewer.add_argument("--quick", action="store_true",
                        help="reuse placement geometry for routing and omit empty PDN SVG")
    viewer.add_argument("--force", action="store_true", help="replace an existing generated review")
    viewer.add_argument("--output", help="generated review path for --export (default: <stem>.review.html)")
    viewer.add_argument("--no-open", action="store_true",
                        help="return the resolved viewer without opening a browser")
    viewer.add_argument("--no-refresh", action="store_true",
                        help="open an existing review without regenerating stale artifacts")
    viewer.add_argument("--format", choices=("text", "json"), default="text")
    viewer.set_defaults(func=launch)


HTML_TEMPLATE = r'''<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="generator" content="kicad-scene">
<title>__TITLE__ · KiCad Scene review</title>
<style>
:root{--bg:#f3f5f8;--panel:#fff;--ink:#1d2b3a;--muted:#5d6b7a;--line:#d9e0e8;--accent:#2f6f9f;--accent2:#e8f0f8;--ok:#1f7a4d;--warn:#9a6400;--bad:#b3261e}
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{display:flex;align-items:center;justify-content:space-between;gap:18px;padding:16px 24px;background:var(--panel);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:20}
.brand{display:flex;flex-direction:column;gap:2px}
.brand span{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--muted)}
.brand h1{font-size:20px;margin:0;line-height:1.2}
.brand p{margin:0;color:var(--muted);font-size:12px}
.actions{display:flex;gap:8px;align-items:center}
button,.button{border:1px solid var(--line);background:#fff;color:var(--ink);border-radius:8px;padding:8px 12px;font:inherit;cursor:pointer}
button:hover,.button:hover{border-color:#9db3c6;background:#f7fafc}
button.primary{background:var(--accent);border-color:var(--accent);color:#fff}
button.primary:hover{background:#275d85}
.layout{display:grid;grid-template-columns:250px minmax(0,1fr);min-height:calc(100vh - 78px)}
nav{padding:18px 12px;background:#fbfcfd;border-right:1px solid var(--line)}
nav button{display:flex;align-items:center;gap:10px;width:100%;text-align:left;border:0;background:transparent;border-radius:8px;padding:9px 12px;color:var(--muted);font-weight:600}
nav button:hover{background:#eef4f9;color:var(--ink)}
nav button.active{background:var(--accent2);color:var(--accent)}
nav .num{font-size:11px;font-weight:700;letter-spacing:.06em;color:#8b9aaa;min-width:20px}
main{padding:24px 30px 60px;max-width:1500px;width:100%}
section{display:none;animation:fade .16s ease-in}
section.active{display:block}
@keyframes fade{from{opacity:.4}to{opacity:1}}
h2{font-size:26px;line-height:1.2;margin:0 0 4px}
h3{font-size:16px;margin:24px 0 10px}
.section-head{display:flex;justify-content:space-between;align-items:flex-end;gap:20px;margin-bottom:16px;flex-wrap:wrap}
.muted{color:var(--muted);font-size:12px}
.mono{font-family:ui-monospace,SFMono-Regular,Consolas,monospace;font-size:12px}
.summary-strip{display:flex;flex-wrap:wrap;gap:22px;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin-bottom:18px}
.summary-strip>div{display:flex;flex-direction:column;gap:2px;min-width:90px}
.summary-strip strong{font-size:15px}
.table-wrap{overflow:auto;background:var(--panel);border:1px solid var(--line);border-radius:10px}
table{width:100%;border-collapse:collapse;min-width:620px}
th,td{text-align:left;padding:10px 12px;border-bottom:1px solid var(--line);vertical-align:top}
th{font-size:11px;letter-spacing:.07em;text-transform:uppercase;color:var(--muted);background:#f8fafc;position:sticky;top:0;z-index:1}
tr:last-child td{border-bottom:0}
td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.pill{display:inline-block;border-radius:999px;padding:2px 8px;font-size:11px;font-weight:700;letter-spacing:.03em;background:#eef1f4;color:#556270;text-transform:uppercase}
.pill.pass{background:#e4f4ea;color:var(--ok)}
.pill.review,.pill.see-report{background:#fff3d8;color:var(--warn)}
.pill.fail{background:#fde8e7;color:var(--bad)}
.pill.pending{background:#eef1f4;color:#556270}
.pill.placed{background:#e4f4ea;color:var(--ok)}
.pill.DNP{background:#fff3d8;color:var(--warn)}
.board-view{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px;margin:12px 0 18px}
.board-toolbar,.layer-toolbar{display:flex;gap:6px;flex-wrap:wrap;align-items:center;margin-bottom:8px}
.board-toolbar button,.layer-toolbar button{padding:5px 10px;font-size:12px}
.layer-toolbar button.active{background:var(--accent2);border-color:#9db3c6;color:var(--accent)}
.board-canvas{position:relative;background:#fff;border:1px solid #edf0f3;border-radius:8px;overflow:hidden;min-height:320px;display:grid;place-items:center}
.board-canvas svg{display:block;width:100%;height:min(70vh,760px);touch-action:none;cursor:grab}
.board-canvas svg:active{cursor:grabbing}
.metric-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;margin:12px 0 18px}
.metric{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px;display:flex;flex-direction:column;gap:2px}
.metric span{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.metric strong{font-size:17px}
.image-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:14px;margin:14px 0 22px}
.image-card{margin:0;background:var(--panel);border:1px solid var(--line);border-radius:10px;overflow:hidden}
.image-card img{display:block;width:100%;height:auto;background:#fff}
.image-card .svg-card{background:#fff;padding:8px}
.image-card .svg-card svg{display:block;width:100%;height:auto}
.image-card figcaption{padding:8px 10px;font-size:11px;color:var(--muted);border-top:1px solid var(--line);font-family:ui-monospace,Consolas,monospace}
.schematic-view{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px;margin:12px 0 18px}
.schematic-tabs{display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px}
.schematic-tabs button{padding:5px 10px;font-size:12px}
.schematic-tabs button.active{background:var(--accent2);border-color:#9db3c6;color:var(--accent)}
.schematic-tools{display:flex;gap:10px;flex-wrap:wrap;align-items:center;justify-content:space-between;margin-bottom:8px}
.schematic-toolbar{display:flex;gap:6px;align-items:center}
.schematic-toolbar button{padding:5px 10px;font-size:12px}
.schematic-zoom-readout{font:12px ui-monospace,Consolas,monospace;color:var(--muted);min-width:42px;text-align:right}
.schematic-hint{font-size:11px;color:var(--muted)}
.schematic-frame{background:#fff;border:1px solid #edf0f3;border-radius:8px;padding:6px;overflow:hidden}
.schematic-page{display:none;width:100%;height:auto}
.schematic-page.active{display:block}
.schematic-page svg{display:block;width:100%;height:auto;touch-action:none;cursor:grab}
.schematic-page svg:active{cursor:grabbing}
.schematic-caption{padding:8px 2px 0;font-size:11px;color:var(--muted);font-family:ui-monospace,Consolas,monospace}
.details,.verification-card{background:var(--panel);border:1px solid var(--line);border-radius:10px;margin:10px 0;overflow:hidden}
.details summary,.verification-card summary{cursor:pointer;padding:10px 12px;display:flex;justify-content:space-between;gap:12px;align-items:center;font-weight:600}
.verification-card summary span{display:flex;flex-direction:column;gap:2px;font-weight:400}
.verification-card summary strong{font-weight:700}
.verification-card p{margin:0;padding:0 12px 10px;color:var(--muted)}
pre{margin:0;padding:12px;background:#0f1720;color:#dbe7f3;overflow:auto;max-height:420px;font:12px/1.5 ui-monospace,Consolas,monospace}
.pending{border:1px dashed #c5d0da;background:#fbfcfd;border-radius:10px;padding:16px;color:var(--muted)}
.note{font-size:12px;color:var(--muted);margin:6px 0 18px}
.pdn-controls{display:flex;gap:12px;flex-wrap:wrap;align-items:end;background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:12px;margin:10px 0}
.pdn-controls label{display:flex;flex-direction:column;gap:4px;font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:var(--muted)}
.pdn-controls select{border:1px solid var(--line);border-radius:8px;padding:7px 9px;font:inherit;background:#fff;min-width:140px}
.pdn-summary{margin:12px 0}
.pdn-board{margin:12px 0}
.pdn-legend{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:8px 0 4px}
.pdn-legend-bar{height:12px;flex:1;min-width:220px;border-radius:6px;border:1px solid #cbd5df}
.pdn-legend-labels{display:flex;gap:10px;align-items:center;font-size:12px;color:var(--muted);min-width:180px;justify-content:flex-end}
.pdn-readout{font:12px ui-monospace,Consolas,monospace;color:var(--muted);margin:4px 0 14px;min-height:18px}
.pdn-result-details{display:none}
.pdn-result-details.active{display:block}
.pdn-outdated{background:#fff8e8;border:1px solid #ead9b0;border-radius:10px;padding:10px 12px;margin:12px 0;color:#7a5a14}
.pdn-outdated summary{cursor:pointer;font-weight:600}
.pdn-outdated ul{margin:8px 0 0;padding-left:20px}
.pill.qualified{background:#e4f4ea;color:var(--ok)}
.pill.unqualified,.pill.failed{background:#fff3d8;color:var(--warn)}
.table-tools{display:flex;gap:10px;flex-wrap:wrap;align-items:center;margin-bottom:10px}
.table-tools input,.table-tools select{border:1px solid var(--line);border-radius:8px;padding:8px 10px;font:inherit;background:#fff}
.table-tools input{min-width:280px;flex:1}
@media(max-width:900px){.layout{grid-template-columns:1fr}nav{display:flex;overflow:auto;border-right:0;border-bottom:1px solid var(--line);padding:8px}nav button{white-space:nowrap;width:auto}main{padding:18px}header{position:static}.brand h1{font-size:17px}}
@media print{header,nav,.board-toolbar,.layer-toolbar,.actions{display:none!important}.layout{display:block}section{display:block!important;page-break-before:always}.board-canvas svg{height:420px}}
</style>
</head>
<body>
<header>
  <div class="brand">
    <span>KiCad Scene</span>
    <h1>__TITLE__</h1>
    <p>__SUBTITLE__ · generated __GENERATED__</p>
  </div>
  <div class="actions">
    <button class="primary" onclick="downloadReview()">Export review</button>
    <button onclick="window.print()">Print</button>
  </div>
</header>
<div class="layout">
  <nav>__NAV__</nav>
  <main>
    __SUMMARY__
    __SECTIONS__
  </main>
</div>
<script>
const sections=[...document.querySelectorAll('main section')];
const navButtons=[...document.querySelectorAll('nav button')];
function showSection(id){
  let found=false;
  for(const section of sections){const active=section.dataset.section===id;section.classList.toggle('active',active);if(active)found=true;}
  for(const button of navButtons)button.classList.toggle('active',button.dataset.section===id);
  if(found){history.replaceState(null,'','#'+id);window.scrollTo({top:0,behavior:'auto'});}
}
for(const button of navButtons)button.addEventListener('click',()=>showSection(button.dataset.section));
if(location.hash&&document.querySelector('section[data-section="'+location.hash.slice(1)+'"]'))showSection(location.hash.slice(1));
function initBoard(view){
  const svg=view.querySelector('svg');if(!svg)return;
  const original=svg.getAttribute('viewBox');if(!original)return;
  let [x,y,w,h]=original.split(/\s+/).map(Number);
  function apply(){svg.setAttribute('viewBox',`${x} ${y} ${w} ${h}`);}
  view.querySelectorAll('[data-zoom]').forEach(button=>button.addEventListener('click',()=>{
    const action=button.dataset.zoom;
    if(action==='fit'){[x,y,w,h]=original.split(/\s+/).map(Number);apply();return;}
    const factor=action==='in'?0.8:1.25;const cx=x+w/2,cy=y+h/2;w*=factor;h*=factor;x=cx-w/2;y=cy-h/2;apply();
  }));
  let drag=null;
  svg.addEventListener('pointerdown',event=>{drag={x:event.clientX,y:event.clientY,box:[x,y,w,h]};svg.setPointerCapture(event.pointerId);});
  svg.addEventListener('pointermove',event=>{
    if(!drag)return;const rect=svg.getBoundingClientRect();const dx=(event.clientX-drag.x)/rect.width*drag.box[2];const dy=(event.clientY-drag.y)/rect.height*drag.box[3];x=drag.box[0]-dx;y=drag.box[1]-dy;apply();
  });
  svg.addEventListener('pointerup',()=>{drag=null;});
  svg.addEventListener('pointercancel',()=>{drag=null;});
  const toolbar=view.querySelector('.layer-toolbar');
  if(toolbar){
    toolbar.querySelectorAll('[data-layer]').forEach(button=>button.addEventListener('click',()=>{
      toolbar.querySelectorAll('button').forEach(item=>item.classList.toggle('active',item===button));
      const layer=button.dataset.layer;
      svg.querySelectorAll('[data-layer]').forEach(group=>{group.style.display=(layer==='all'||group.dataset.layer===layer)?'':'none';});
      svg.querySelectorAll('[data-layers]').forEach(group=>{group.style.display=(layer==='all'||group.dataset.layers.split(/\s+/).includes(layer))?'':'none';});
    }));
  }
}
document.querySelectorAll('.board-view').forEach(initBoard);
const pdnNode=document.getElementById('pdn-data');
if(pdnNode){
  const pdnData=JSON.parse(pdnNode.textContent);
  const pdnState={scenario:null,quantity:null,layer:null,net:null,readout:null};
  const pdnScenario=document.getElementById('pdn-scenario');
  const pdnQuantity=document.getElementById('pdn-quantity');
  const pdnLayer=document.getElementById('pdn-layer');
  const pdnNet=document.getElementById('pdn-net');
  const pdnSvg=document.querySelector('#pdn-board-canvas svg');
  const pdnHeat=document.getElementById('pdn-heatmap');
  function pdnResult(){return (pdnData.results||[]).find(item=>item.scenario===pdnState.scenario);}
  function decodeFloat32(b64){
    const raw=atob(b64);const bytes=new Uint8Array(raw.length);
    for(let i=0;i<raw.length;i++)bytes[i]=raw.charCodeAt(i);
    const view=new DataView(bytes.buffer);return Array.from({length:bytes.length/4},(_,i)=>view.getFloat32(i*4,true));
  }
  function pdnImage(){
    const result=pdnResult();if(!result)return null;
    return result.images[`${pdnState.quantity}|${pdnState.layer}|${pdnState.net}`]||null;
  }
  function pdnSyncOptions(){
    const result=pdnResult();if(!result)return;
    const layers=result.layers||[];const nets=result.nets||[];
    pdnLayer.replaceChildren(...layers.map(layer=>new Option(layer,layer)));
    pdnNet.replaceChildren(...nets.map(net=>new Option(net.name,net.name)));
    if(!layers.includes(pdnState.layer))pdnState.layer=layers[0]||'';
    if(!nets.some(net=>net.name===pdnState.net))pdnState.net=nets[0]?.name||'';
    pdnLayer.value=pdnState.layer;pdnNet.value=pdnState.net;
  }
  function pdnUpdate(){
    const result=pdnResult();if(!result)return;
    const image=pdnImage();
    const copperPath=document.getElementById('pdn-copper-path');
    const pathData=pdnData.copper_paths?.[`${pdnState.layer}|${pdnState.net}`]||'';
    copperPath?.setAttribute('d',pathData);
    document.getElementById('pdn-copper-background')?.setAttribute('d',pathData);
    if(pdnHeat){
      if(image){pdnHeat.setAttribute('href',image.png);pdnHeat.style.display='';}
      else{pdnHeat.setAttribute('href','');pdnHeat.style.display='none';}
      const mesh=result.mesh||{};
      if(mesh.origin_mm&&mesh.shape){
        pdnHeat.setAttribute('x',mesh.origin_mm[0]);
        pdnHeat.setAttribute('y',mesh.origin_mm[1]);
        pdnHeat.setAttribute('width',mesh.shape[0]*mesh.cell_mm);
        pdnHeat.setAttribute('height',mesh.shape[1]*mesh.cell_mm);
      }
    }
    pdnLayer.value=pdnState.layer;pdnNet.value=pdnState.net;pdnQuantity.value=pdnState.quantity;
    document.querySelectorAll('#pdn-board-canvas [data-pdn-net]').forEach(group=>{
      const netMatch=pdnState.net===''||group.dataset.pdnNet===pdnState.net;
      const layerMatch=!group.dataset.pdnLayer||group.dataset.pdnLayer===pdnState.layer;
      group.style.display=(netMatch&&layerMatch&&group.dataset.pdnScenario===result.scenario)?'':'none';
    });
    const inner=result.summary.summary||{};
    const worst=inner.worst_load||{};
    const worstNode=document.getElementById('pdn-worst');
    if(worstNode)worstNode.textContent=`${worst.id||'—'} · ${Number(worst.drop_mv||0).toFixed(3)} mV`;
    const lossNode=document.getElementById('pdn-loss');
    if(lossNode)lossNode.textContent=`${(Number(inner.total_loss_w||0)*1000).toFixed(3)} mW`;
    const conv=result.summary.convergence||{};
    const convNode=document.getElementById('pdn-convergence');
    if(convNode)convNode.textContent=conv.converged?'converged':'not converged';
    const statusNode=document.getElementById('pdn-status');
    if(statusNode){
      statusNode.replaceChildren();
      const pill=document.createElement('span');pill.className='pill '+String(result.summary.status||'unknown');pill.textContent=result.summary.status==='unqualified'?'unqualified (diagnostic only)':(result.summary.status||'unknown');statusNode.appendChild(pill);
    }
    document.querySelectorAll('[data-pdn-details]').forEach(node=>node.classList.toggle('active',node.dataset.pdnDetails===result.scenario));
    const minNode=document.getElementById('pdn-legend-min');
    if(minNode)minNode.textContent=image?Number(image.scale_min??0).toPrecision(4):'—';
    const maxNode=document.getElementById('pdn-legend-max');
    const unitNode=document.getElementById('pdn-legend-unit');
    if(maxNode)maxNode.textContent=image?Number(image.scale_max).toPrecision(4):'—';
    if(unitNode)unitNode.textContent=image?image.unit:'';
    pdnState.readout=image?{...image.readout,unit:image.unit,decoded:decodeFloat32(image.readout.values)}:null;
    const readoutNode=document.getElementById('pdn-readout');
    if(readoutNode)readoutNode.textContent=image?'Move over the board to inspect a value.':'No heatmap for this quantity, layer and net.';
  }
  function pdnInit(){
    pdnState.scenario=pdnScenario?.value||'';
    pdnState.quantity=pdnQuantity?.value||'';
    pdnState.layer=pdnLayer?.value||'';
    pdnState.net=pdnNet?.value||'';
    pdnSyncOptions();
    pdnUpdate();
  }
  pdnScenario?.addEventListener('change',()=>{pdnState.scenario=pdnScenario.value;pdnSyncOptions();pdnUpdate();});
  pdnQuantity?.addEventListener('change',()=>{pdnState.quantity=pdnQuantity.value;pdnUpdate();});
  pdnLayer?.addEventListener('change',()=>{pdnState.layer=pdnLayer.value;pdnUpdate();});
  pdnNet?.addEventListener('change',()=>{pdnState.net=pdnNet.value;pdnUpdate();});
  if(pdnSvg){
    pdnSvg.addEventListener('pointermove',event=>{
      const readout=pdnState.readout;
      const node=document.getElementById('pdn-readout');
      if(!readout||!node)return;
      const point=pdnSvg.createSVGPoint();point.x=event.clientX;point.y=event.clientY;
      const local=point.matrixTransform(pdnSvg.getScreenCTM().inverse());
      const stepX=readout.step_x*readout.cell_mm;const stepY=readout.step_y*readout.cell_mm;
      const gx=Math.floor((local.x-readout.origin_mm[0])/stepX);const gy=Math.floor((local.y-readout.origin_mm[1])/stepY);
      if(gx<0||gy<0||gx>=readout.shape[0]||gy>=readout.shape[1]){node.textContent='Outside the analysis grid.';return;}
      const path=document.getElementById('pdn-copper-background');
      const value=readout.decoded[gy*readout.shape[0]+gx];
      if(!Number.isFinite(value)||(path?.isPointInFill&&!path.isPointInFill(local))){
        node.textContent='No solved copper at this location.';return;
      }
      node.textContent=`${value.toPrecision(4)} ${readout.unit} at ${local.x.toFixed(2)}, ${local.y.toFixed(2)} mm`;
    });
    pdnSvg.addEventListener('pointerleave',()=>{const node=document.getElementById('pdn-readout');if(node)node.textContent='Move over the board to inspect a value.';});
  }
  pdnInit();
}
function initSchematic(view){
  const frame=view.querySelector('.schematic-frame');
  const pages=[...view.querySelectorAll('.schematic-page')];
  const readout=view.querySelector('.schematic-zoom-readout');
  const states=pages.map(page=>{
    const svg=page.querySelector('svg');const original=svg?.getAttribute('viewBox');
    if(!original)return null;
    const base=original.split(/\s+/).map(Number);
    const content=(svg.dataset.content||'').split(/\s+/).filter(Boolean).map(Number);
    return {svg,base,box:base.slice(),content:content.length===4?content:null};
  });
  let active=Math.max(0,pages.findIndex(page=>page.classList.contains('active')));
  function apply(state){
    if(!state||!state.box[2])return;
    state.svg.setAttribute('viewBox',state.box.map(value=>Number(value.toFixed(4))).join(' '));
    if(readout)readout.textContent=Math.round(100*state.base[2]/state.box[2])+'%';
  }
  function zoom(state,factor){
    if(!state)return;
    const [x,y,w,h]=state.box,baseWidth=state.base[2],baseHeight=state.base[3];
    const width=Math.min(baseWidth*8,Math.max(baseWidth/8,w*factor));
    const height=width*baseHeight/baseWidth;
    const cx=x+w/2,cy=y+h/2;
    state.box=[cx-width/2,cy-height/2,width,height];apply(state);
  }
  function fit(state){if(state){state.box=state.base.slice();apply(state);}}
  const measured=Math.max(frame?.clientWidth||0,...states.map(state=>state?.svg.clientWidth||0));
  const available=Math.max((measured||1100)-12,320);
  states.forEach(state=>{
    if(!state)return;
    const sheetWidth=state.base[2],sheetHeight=state.base[3];
    const content=state.content||[0,0,sheetWidth,sheetHeight];
    const contentWidth=Math.max(content[2],1),contentHeight=Math.max(content[3],1);
    const width=Math.min(sheetWidth,Math.max(contentWidth*1.12,1.27*available/12));
    const height=width*sheetHeight/sheetWidth;
    const centerX=content[0]+contentWidth/2,centerY=content[1]+contentHeight/2;
    const x=Math.min(Math.max(centerX-width/2,0),Math.max(sheetWidth-width,0));
    const y=Math.min(Math.max(centerY-height/2,0),Math.max(sheetHeight-height,0));
    state.box=[x,y,width,height];apply(state);
  });
  view.querySelectorAll('[data-schematic-zoom]').forEach(button=>button.addEventListener('click',()=>{
    const state=states[active];if(!state)return;
    const action=button.dataset.schematicZoom;
    if(action==='fit'){fit(state);return;}
    zoom(state,action==='in'?0.8:1.25);
  }));
  pages.forEach((page,index)=>{
    const state=states[index],svg=state?.svg;if(!svg)return;
    let drag=null;
    svg.addEventListener('pointerdown',event=>{drag={x:event.clientX,y:event.clientY,box:state.box.slice()};svg.setPointerCapture(event.pointerId);});
    svg.addEventListener('pointermove',event=>{
      if(!drag)return;const rect=svg.getBoundingClientRect();
      state.box=[drag.box[0]-(event.clientX-drag.x)/rect.width*drag.box[2],
                 drag.box[1]-(event.clientY-drag.y)/rect.height*drag.box[3],state.box[2],state.box[3]];
      apply(state);
    });
    svg.addEventListener('pointerup',()=>{drag=null;});
    svg.addEventListener('pointercancel',()=>{drag=null;});
  });
  const tabs=view.querySelector('.schematic-tabs');
  tabs?.querySelectorAll('button').forEach((button,index)=>button.addEventListener('click',()=>{
    active=Number(button.dataset.schematic);
    pages.forEach(page=>page.classList.toggle('active',page.dataset.index===button.dataset.schematic));
    tabs.querySelectorAll('button').forEach(item=>item.classList.toggle('active',item===button));
    view.querySelector('.schematic-caption').textContent=button.textContent;
    apply(states[active]);
  }));
  apply(states[active]);
}
document.querySelectorAll('.schematic-view').forEach(initSchematic);
const search=document.getElementById('component-search');
const side=document.getElementById('component-side');
const table=document.getElementById('component-table');
const count=document.getElementById('component-count');
function filterComponents(){
  if(!table)return;const query=(search?.value||'').trim().toLowerCase();const wanted=(side?.value||'').toLowerCase();let shown=0;
  for(const row of table.querySelectorAll('tbody tr')){const match=(!query||row.dataset.search.includes(query))&&(!wanted||row.dataset.side.toLowerCase()===wanted);row.style.display=match?'':'none';if(match)shown++;}
  if(count)count.textContent=`${shown} of ${table.querySelectorAll('tbody tr').length} shown`;
}
if(search)search.addEventListener('input',filterComponents);
if(side)side.addEventListener('change',filterComponents);
filterComponents();
function downloadReview(){
  const clone=document.documentElement.cloneNode(true);
  const html='<!doctype html>\n'+clone.outerHTML;
  const blob=new Blob([html],{type:'text/html'});
  const link=document.createElement('a');link.href=URL.createObjectURL(blob);link.download='__STEM__.review.html';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),2000);
}
</script>
</body>
</html>'''
