"""Read-only planar differential-path measurements on pcb-geometry/1."""
from __future__ import annotations

from .track_geometry import track_centerline, track_copper

import heapq
import math
from collections import defaultdict

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from .routing.geometry import shape


def _section(board, spec, layer):
    net = spec["net"]
    tracks = [t for t in board["tracks"] if t["net"] == net]
    front = [t for t in tracks if t["layer"] == layer]
    vias = sum(v["net"] == net for v in board["vias"])
    pads = {}
    for key in ("from", "to"):
        matches = [p for p in board["pads"] if p["id"] == spec[key]
                   and p["net"] == net and layer in p["layers"]]
        if len(matches) != 1:
            raise ValueError(f"invalid terminal {spec[key]!r} on net {net}")
        pads[key] = shape(matches[0]["shape"])
    if spec["from"] == spec["to"]:
        raise ValueError("pair section endpoints must differ")
    center = unary_union([track_centerline(t) for t in front])
    graph = defaultdict(list)
    lines = [center] if center.geom_type == "LineString" else list(getattr(center, "geoms", []))
    for line in lines:
        for a, b in zip(line.coords, list(line.coords)[1:]):
            graph[a].append((math.dist(a, b), b))
            graph[b].append((math.dist(a, b), a))
    sources = {p for p in graph if pads["from"].covers(Point(p))}
    targets = {p for p in graph if pads["to"].covers(Point(p))}
    queue = [(0., p) for p in sorted(sources)]
    heapq.heapify(queue)
    visited = set()
    length = None
    while queue:
        d, p = heapq.heappop(queue)
        if p in visited:
            continue
        visited.add(p)
        if p in targets:
            length = d
            break
        for delta, q in graph[p]:
            if q not in visited:
                heapq.heappush(queue, (d+delta, q))
    return ({"net": net, "from": spec["from"], "to": spec["to"],
             "length_mm": length, "via_count": vias,
             "off_layer_tracks": len(tracks)-len(front),
             "widths_mm": sorted({t["width_mm"] for t in front})},
            center,
            unary_union([track_copper(t)
                         for t in front]))


def _number(spec, name, default=None):
    value = spec.get(name, default)
    if value is not None and (type(value) not in (int, float)
                              or not math.isfinite(value) or value < 0):
        raise ValueError(f"invalid {name}")
    return value


def audit(board, intent):
    if board.get("schema") != "pcb-geometry/1" or board.get("units") != "mm":
        raise ValueError("pair audit requires pcb-geometry/1 in mm")
    if intent.get("schema") != "pcb-pair-audit/1":
        raise ValueError("unsupported pair intent schema")
    results = []
    names = set()
    for pair in intent["pairs"]:
        name, layer = pair["name"], pair["layer"]
        if not name or name in names or layer not in board["layers"]:
            raise ValueError("invalid or duplicate pair name/layer")
        names.add(name)
        skew_limit = _number(pair, "max_skew_mm")
        if skew_limit is None:
            raise ValueError("max_skew_mm is required")
        spacing_limit = _number(pair, "min_spacing_mm")
        width_min = _number(pair, "min_width_mm")
        width_max = _number(pair, "max_width_mm")
        if width_min is not None and width_max is not None and width_min > width_max:
            raise ValueError("min_width_mm exceeds max_width_mm")
        issues, incomplete, sections = [], [], {}
        geometries, copper = {}, {}
        for side in ("positive", "negative"):
            if not pair[side]:
                raise ValueError("empty pair side")
            rows = [_section(board, section, layer) for section in pair[side]]
            sections[side] = [r[0] for r in rows]
            geometries[side] = unary_union([r[1] for r in rows])
            copper[side] = unary_union([r[2] for r in rows])
            for r in sections[side]:
                if r["length_mm"] is None:
                    issues.append(f"{r['net']}: no centerline path between specified lands")
                if r["via_count"] or r["off_layer_tracks"]:
                    issues.append(f"{r['net']}: vias or tracks outside required layer")
                if any((width_min is not None and w < width_min-1e-6)
                       or (width_max is not None and w > width_max+1e-6)
                       for w in r["widths_mm"]):
                    issues.append(f"{r['net']}: track width outside limits")
        if {r["net"] for r in sections["positive"]} & {r["net"] for r in sections["negative"]}:
            raise ValueError("pair sides share a net")
        lengths = {side: (None if any(r["length_mm"] is None for r in rows)
                          else sum(r["length_mm"] for r in rows))
                   for side, rows in sections.items()}
        skew = (abs(lengths["positive"]-lengths["negative"])
                if None not in lengths.values() else None)
        if skew is not None and skew > skew_limit+1e-6:
            issues.append("pair skew exceeds limit")
        spacing = (copper["positive"].distance(copper["negative"])
                   if not any(g.is_empty for g in copper.values()) else None)
        if spacing_limit is not None and spacing is not None and spacing < spacing_limit-1e-6:
            issues.append("minimum copper spacing below limit")
        reference = pair.get("reference")
        uncovered = None
        if reference:
            maximum = _number(reference, "max_uncovered_mm")
            if maximum is None:
                raise ValueError("reference max_uncovered_mm required")
            if reference["layer"] == layer or reference["layer"] not in board["layers"]:
                raise ValueError("invalid reference plane layer")
            filled = [shape(p["shape"]) for r in board["regions"]
                      if r["net"] == reference["net"] and r["layer"] == reference["layer"]
                      and r.get("fill_status") in ("generated", "stored")
                      for p in r.get("fills", [])]
            if not filled:
                incomplete.append("no stored/generated reference-plane polygons")
            else:
                plane = unary_union(filled)
                uncovered = {side: g.difference(plane).length for side, g in geometries.items()}
                if any(v > maximum+1e-6 for v in uncovered.values()):
                    issues.append("reference-plane projection exceeds uncovered-length limit")
        results.append({"name": name, "status": "fail" if issues else "incomplete" if incomplete else "pass",
                        "sections": sections, "lengths_mm": lengths, "skew_mm": skew,
                        "min_track_copper_spacing_mm": spacing,
                        "uncovered_centerline_mm": uncovered, "issues": issues,
                        "incomplete": incomplete})
    status = ("fail" if any(r["status"] == "fail" for r in results) else
              "incomplete" if not results or any(r["status"] == "incomplete" for r in results)
              else "pass")
    return {"schema": "pcb-pair-report/1", "status": status, "pairs": results,
            "scope": "Planar centerline paths between explicit pad IDs, track-only minimum spacing, optional reference projection including stubs. No impedance, coupled-length, maximum spacing, via delay, or SI certification. Sections across series components are caller-declared."}
