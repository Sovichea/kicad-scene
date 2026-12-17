"""Plan an experimental vertical guide seam rewrite; never change the source PCB."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import uuid

from shapely.geometry import Point
from shapely.ops import unary_union
from shapely.strtree import STRtree

from kicad_scene import sexpr
from kicad_scene.pcb_model import load
from kicad_scene.track_geometry import track_copper

TOL = 1e-7


def is_v(a, b):
    return abs(a[0] - b[0]) <= TOL and abs(a[1] - b[1]) > TOL


def is_d(a, b):
    dx, dy = (abs(a[i] - b[i]) for i in (0, 1))
    return dx > TOL and abs(dx - dy) <= TOL


def discover(tree, board, nets, layer, seam, clearance):
    """Find one unbranched, downward-going D45/V/D45/[V] launch per net."""
    segments = defaultdict(list)
    for t in sexpr.child_all(tree, "segment"):
        net = sexpr.value(t, "net")
        if net not in nets or sexpr.value(t, "layer") != layer:
            continue
        a, b = [tuple(map(float, sexpr.child(t, k)[1:])) for k in ("start", "end")]
        segments[net].append((a, b, str(sexpr.value(t, "uuid")), float(sexpr.value(t, "width"))))
    lanes = []
    for net in nets:
        edges = defaultdict(list)
        for a, b, ident, w in segments[net]:
            edges[a].append((b, ident, w))
            edges[b].append((a, ident, w))
        candidates = []
        for g, adj in edges.items():
            if abs(g[1] - seam) > TOL or len(adj) != 2:
                continue
            down_rows = [r for r in adj if r[0][1] > g[1] and is_v(g, r[0])]
            up_rows = [r for r in adj if r[0][1] < g[1]]
            if len(down_rows) != 1 or len(up_rows) != 1:
                continue
            guide = down_rows[0]
            width = guide[2]
            p = g
            removed = []
            cursor = up_rows[0]
            # Consume one collinear entrance tail only; never consume the guide.
            if is_v(g, cursor[0]):
                p, ident, w = cursor
                if w != width or len(edges[p]) != 2:
                    continue
                removed.append(ident)
                cursor, = [r for r in edges[p] if r[0] != g]
            old_up, ident, w = cursor
            if (w != width or not is_d(p, old_up) or old_up[1] >= p[1]
                    or abs(old_up[0] - p[0]) >= width + clearance or len(edges[old_up]) != 2):
                continue
            removed.append(ident)
            elbow, ident, w = next(r for r in edges[old_up] if r[0] != p)
            if w != width or not is_v(old_up, elbow) or elbow[1] >= old_up[1] or len(edges[elbow]) != 2:
                continue
            removed.append(ident)
            start, ident, w = next(r for r in edges[elbow] if r[0] != old_up)
            if w != width or not is_d(elbow, start) or start[1] >= elbow[1]:
                continue
            removed.append(ident)
            candidates.append(dict(net=net, g=g, start=start, elbow=elbow, removed=removed,
                                   guide=guide[1], width=width, old_station=p[1]))
        if len(candidates) != 1:
            raise ValueError(f"{net}: expected exactly one supported short jog at the specified seam")
        lanes.append(candidates[0])
    removed = {ident for lane in lanes for ident in lane["removed"]}
    # An unexpected same-net touch may be a junction not captured by endpoint graph.
    objects = board.copper_objects()
    for lane in lanes:
        touched = set(lane["removed"])
        for obj in objects:
            if obj.id not in touched:
                continue
            for fixed in objects:
                if fixed.id in removed or fixed.net != obj.net or layer not in fixed.layers:
                    continue
                if fixed.kind not in {"pad", "track", "via"} or not fixed.geometry.intersects(obj.geometry):
                    continue
                anchors = (Point(lane["start"]), Point(lane["g"]))
                overlap = obj.geometry.intersection(fixed.geometry)
                if not any(
                    (fixed.kind in {"pad", "via"} and fixed.geometry.covers(p))
                    or p.buffer(2 * lane["width"]).covers(overlap) for p in anchors
                ):
                    raise ValueError(f"{lane['net']}: same-net attachment inside proposed rewrite: {obj.id} {fixed.id} {overlap.bounds}")
    return sorted(lanes, key=lambda lane: lane["g"][0])


def search(board, lanes, layer, clearance, step, max_shift, turn_window, *, refill_nets=(),
           edge_clearance=None):
    """Sweep common x translations and a shared staggered diagonal station."""
    removed = {ident for lane in lanes for ident in lane["removed"]}
    fixed = [obj for obj in board.copper_objects()
             if obj.id not in removed and layer in obj.layers and obj.kind in {"track", "pad", "via"}]
    if any(obj.geometry.is_empty or not obj.geometry.is_valid for obj in fixed) or not board.outline_closed:
        raise ValueError("unsupported fixed copper or board outline")
    edge = board.outline.buffer(-(clearance if edge_clearance is None else edge_clearance))
    if edge.is_empty or board.unsupported:
        raise ValueError("unsupported native board geometry or empty constrained outline")
    blockers = []
    for z in board.zones:
        if layer not in z.layers:
            continue
        blocked = z.is_keepout and z.keepout.get("tracks", "not_allowed") != "allowed"
        reserved = not z.is_keepout and z.net not in refill_nets
        if blocked or reserved:
            if z.outline is None or not z.outline.is_valid:
                raise ValueError("unsupported zone or track keepout geometry")
            blockers.append((z.net if reserved else None, z.outline, clearance if reserved else 0.0))
    tree = STRtree([obj.geometry for obj in fixed])
    if len({lane["width"] for lane in lanes}) != 1:
        raise ValueError("differing widths are not supported by this experimental planner")
    width = lanes[0]["width"]
    pitch = width + clearance
    seam = lanes[0]["g"][1]

    def copper(lane, xy):
        rows = [dict(net=lane["net"], layer=layer, width_mm=width, a=a, b=b)
                for a, b in zip(xy, xy[1:])]
        return rows, unary_union([track_copper(row) for row in rows])

    def fixed_ok(lane, g):
        if not edge.covers(g) or any(
            net != lane["net"] and (g.intersects(outline) if margin == 0 else g.distance(outline) < margin - TOL)
            for net, outline, margin in blockers
        ):
            return False
        for i in tree.query(g.buffer(clearance + TOL)):
            obj = fixed[i]
            if obj.net != lane["net"] and g.distance(obj.geometry) < clearance - TOL:
                return False
            if obj.net == lane["net"] and g.intersects(obj.geometry):
                if not any((obj.kind in {"pad", "via"} and obj.geometry.covers(Point(p)))
                           or Point(p).buffer(2 * width).covers(g.intersection(obj.geometry))
                           for p in (lane["start"], lane["g"])):
                    return False
        return True

    nshift, nstation = int(max_shift / step + TOL), int(turn_window / step + TOL)
    if nshift < 1 or nstation < 2 or nshift * nstation * len(lanes) > 30000:
        raise ValueError("search bounds are empty or too large")
    tested = 0
    for shift_i in range(nshift + 1):
        for sign in (1, -1) if shift_i else (1,):
            shift = shift_i * step * sign
            x_up = [round(l["elbow"][0] + shift, 6) for l in lanes]
            # One common bend direction, with material lateral travel in each lane.
            deltas = [x - l["g"][0] for x, l in zip(x_up, lanes)]
            if min(map(abs, deltas)) < pitch - TOL or not (min(deltas) > 0 or max(deltas) < 0):
                continue
            turn_dir = 1 if min(deltas) > 0 else -1
            # For diagonals, spacing along x/y intercept is pitch*sqrt(2).
            # A common end station alone would squeeze diagonals by sqrt(2).
            stagger = math.ceil((math.sqrt(2) - 1) * pitch / step) * step
            for station_i in range(1, nstation + 1):
                trial = []
                for k, (l, x, d) in enumerate(zip(lanes, x_up, deltas)):
                    start, elbow, guide = (l[k] for k in ("start", "elbow", "g"))
                    end_y = round(seam - station_i * step + turn_dir * k * stagger, 6)
                    bend_y = round(end_y - abs(d), 6)
                    entry_y = round(elbow[1] + (x - elbow[0]) * math.copysign(1, elbow[0] - start[0]), 6)
                    if not start[1] < entry_y < bend_y < end_y < guide[1] - TOL:
                        break
                    xy = (start, (x, entry_y), (x, bend_y), (guide[0], end_y), guide)
                    if not is_d(*xy[:2]) or not is_d(*xy[2:4]):
                        break
                    rows, g = copper(l, xy)
                    if not fixed_ok(l, g) or any(g.distance(prev) < clearance - TOL for _, prev in trial):
                        break
                    trial.append((rows, g))
                tested += 1
                if len(trial) == len(lanes):
                    return [r for rows, _ in trial for r in rows], tested, shift
    raise ValueError(f"no legal parallel guide-seam candidate in bounded search ({tested} stations tested)")


def apply_native(text, remove, tracks, digest):
    # Stitch source text, preserving all unrelated chunks byte-for-byte.
    parts = re.split(r"(?m)(?=^\t\([a-z_]+\b)", text)
    ids = Counter()
    rest = []
    for part in parts:
        if part.startswith("\t(segment"):
            found = re.search(r'\(uuid "([^"]+)"\)', part)
            if found and found[1] in remove:
                ids[found[1]] += 1
                continue
        rest.append(part)
    if ids != Counter({i: 1 for i in remove}):
        raise ValueError("native segment layout unsupported or selected UUIDs not unique")
    lines = []
    for row in tracks:
        start, end = row["a"], row["b"]
        ident = uuid.uuid5(uuid.NAMESPACE_URL, "group-guide-seam:" + digest + json.dumps(row, sort_keys=True))
        lines.append(f'\t(segment (start {start[0]} {start[1]}) (end {end[0]} {end[1]}) '
                     f'(width {row["width_mm"]}) (layer {json.dumps(row["layer"])}) '
                     f'(net {json.dumps(row["net"], ensure_ascii=False)}) (uuid "{ident}"))\n')
    return "".join(rest).rstrip()[:-1] + "".join(lines) + ")\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("--net", action="append", required=True)
    ap.add_argument("--layer", default="F.Cu")
    ap.add_argument("--seam-y", required=True, type=float)
    ap.add_argument("--clearance", required=True, type=float)
    ap.add_argument("--reserve", type=float, default=0.0, help="Optional extra copper-clearance margin in mm.")
    ap.add_argument("--edge-clearance", type=float, help="Explicit board-edge clearance, in mm.")
    ap.add_argument("--refill-net", action="append", default=[],
                    help="Permit existing zone outlines on this net to be crossed, subject to native refill.")
    ap.add_argument("--step", type=float, default=.025)
    ap.add_argument("--max-shift", type=float, default=1.0)
    ap.add_argument("--turn-window", type=float, default=2.0)
    ap.add_argument("-o", required=True, type=Path)
    args = ap.parse_args()
    if not 2 <= len(set(args.net)) == len(args.net) <= 8 or not all(
        math.isfinite(v) and v > 0 for v in (args.clearance, args.step, args.max_shift, args.turn_window)
    ) or not math.isfinite(args.seam_y) or not math.isfinite(args.reserve) or args.reserve < 0 or (
        args.edge_clearance is not None and (not math.isfinite(args.edge_clearance) or args.edge_clearance <= 0)
    ):
        ap.error("require 2 to 8 distinct nets and finite positive search constraints")
    try:
        source = args.source.read_bytes()
        digest = hashlib.sha256(source).hexdigest()
        tree = sexpr.parse_file(args.source)
        board = load(args.source)
        lanes = discover(tree, board, args.net, args.layer, args.seam_y, args.clearance)
        if not set(args.refill_net) <= set(board.nets) or set(args.refill_net) & set(args.net):
            raise ValueError("refill net must be a known, unrelated zone net")
        tracks, tested, shift = search(board, lanes, args.layer, args.clearance + args.reserve, args.step,
                                       args.max_shift, args.turn_window, refill_nets=args.refill_net,
                                       edge_clearance=args.edge_clearance)
        candidate = apply_native(source.decode("utf-8"), {i for l in lanes for i in l["removed"]}, tracks, digest)
        with args.o.open("x", encoding="utf-8") as f:
            f.write(candidate)
    except (ValueError, OSError) as exc:
        ap.error(str(exc))
    print(json.dumps(dict(input_sha256=digest, output_sha256=hashlib.sha256(candidate.encode()).hexdigest(),
                          lanes=lanes, tracks=tracks, tested_stations=tested, x_shift_mm=shift,
                          clearance_mm=args.clearance, reserve_mm=args.reserve, refill_nets=args.refill_net), indent=2))


if __name__ == "__main__":
    main()
