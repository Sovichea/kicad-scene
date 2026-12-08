"""Read-only physical bundle discovery and placement-review SVG.

This is a lower-bound screening tool, not a router or proof of feasibility.
All geometry is taken from an actual placed pcb-geometry/1 snapshot.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from html import escape
import json
import math
from pathlib import Path

from .geometry import clearance, digest, shape, validate


def discover(board):
    validate(board)
    by_net = defaultdict(list)
    for p in board["pads"]:
        if p["net"] is not None:
            by_net[p["net"]].append(p)
    pairs = defaultdict(list)
    for net, pads in by_net.items():
        if len(pads) == 2 and pads[0]["part"] != pads[1]["part"]:
            a, b = sorted(pads, key=lambda p: p["part"])
            pairs[a["part"], b["part"]].append((net, a, b))
    parts = {p["id"]: p for p in board["parts"]}
    nominal = (board.get("constraints") or {}).get("net_nominal", {})
    groups = []
    for (a, b), rows in sorted(pairs.items()):
        if len(rows) < 2:
            continue
        x1, y1 = parts[a]["origin"]
        x2, y2 = parts[b]["origin"]
        length = math.hypot(x2-x1, y2-y1)
        if length == 0:
            continue
        tx, ty = -(y2-y1)/length, (x2-x1)/length
        def order(idx):
            return sorted(rows, key=lambda r: (r[idx]["at"][0]*tx+r[idx]["at"][1]*ty, r[0]))
        left, right = order(1), order(2)
        ranks = {r[0]: i for i, r in enumerate(right)}
        perm = [ranks[r[0]] for r in left]
        inv = sum(x > y for i, x in enumerate(perm) for y in perm[i+1:])
        maximum = len(rows)*(len(rows)-1)//2
        def ambiguous(seq, idx):
            coords = [r[idx]["at"][0]*tx+r[idx]["at"][1]*ty for r in seq]
            return any(abs(x-y)<1e-8 for x,y in zip(coords,coords[1:]))
        tied = ambiguous(left,1) or ambiguous(right,2)
        widths = [nominal.get(r[0],{}).get("track_width") for r in left]
        corridors = {}
        for layer in board["layers"]:
            if any(w is None or w <= 0 for w in widths):
                corridors[layer] = None
                continue
            # Use the approved nominal widths, not fabrication minimums.
            spaces = [clearance(board,x[0],y[0],layer) for x,y in zip(left,left[1:])]
            edges = [max(clearance(board,r[0],r[0],layer) for r in left)]*2
            corridors[layer] = sum(widths)+sum(spaces)+sum(edges)
        groups.append({
            "parts": [a,b], "nets": [r[0] for r in left],
            "source_order": [{"net":r[0],"pad":r[1]["id"],"pin":r[1]["pin"]} for r in left],
            "target_order": [{"net":r[0],"pad":r[2]["id"],"pin":r[2]["pin"]} for r in right],
            "order_ambiguous": tied,
            "order_inversions": None if tied else inv,
            "reversed_order_inversions": None if tied else maximum-inv,
            "suggestion": ("inspect multi-row pad escapes" if tied else
                           "preserve order" if inv == 0 else
                           "evaluate permitted connector rotation" if inv == maximum else
                           "evaluate authorized pin reassignment or layer transitions"),
            "common_pad_layers": sorted(set.intersection(*(set(p["layers"]) for r in rows for p in r[1:]))),
            "corridor_lower_bound_mm": corridors,
            "ordered_group_size_supported": len(rows)<=8,
            "length_matching_inferred": False,
        })
    return groups


def analyze(board):
    groups = discover(board)
    outline = shape(board["outline"])
    envelopes = [shape(p["envelope"]) for p in board["parts"]]
    from .tuning_windows import review as tuning_review
    return {"tuning_windows": tuning_review(board), "schema": "pcb-placement-screen/1", "baseline_digest": digest(board),
            "outline_area_mm2": outline.area,
            "envelope_area_sum_mm2": sum(g.area for g in envelopes),
            "outside_outline": [p["id"] for p,g in zip(board["parts"],envelopes) if not outline.covers(g)],
            "overlapping_envelopes": [[p["id"],q["id"]] for i,(p,g) in enumerate(zip(board["parts"],envelopes))
                                      for q,h in zip(board["parts"][i+1:],envelopes[i+1:])
                                      if g.intersection(h).area>1e-9],
            "groups":groups,
            "limitations":["envelope area is not routability or assembly proof",
                           "overlap is a review flag, not a side-aware courtyard verdict",
                           "corridor estimates exclude obstacles, turns, escape and via capacity",
                           "no automatic pin reassignment, placement change or length matching"]}


def render_svg(board, report):
    if report["baseline_digest"] != digest(board):
        raise ValueError("placement report is stale")
    bounds = shape(board["outline"]).bounds
    x,y,X,Y = bounds
    margin = max(X-x,Y-y)*.06 or 1
    w,h = X-x+2*margin,Y-y+2*margin
    font = max(w,h)*.016
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{x-margin} {y-margin} {w} {h}">',
           '<title>Placement screening: dashed bundle axes are not routes</title>']
    def polygon(geometry, fill, stroke, width, opacity=1):
        rings = [geometry.exterior,*geometry.interiors]
        d = " ".join("M "+" L ".join(f"{a},{b}" for a,b in ring.coords)+" Z" for ring in rings)
        out.append(f'<path d="{d}" fill="{fill}" fill-rule="evenodd" stroke="{stroke}" stroke-width="{width}" opacity="{opacity}"/>')
    polygon(shape(board["outline"]), "#eef1ef","#34473c",.1)
    for k in board["keepouts"]:
        polygon(shape(k["shape"]),"#e4b4b4","#a44242",.08,.6)
    from .tuning_windows import svg_overlay
    out.extend(svg_overlay(board))
    parts = {p["id"]:p for p in board["parts"]}
    for g in report["groups"]:
        a,b=(parts[r]["origin"] for r in g["parts"])
        out.append(f'<path d="M {a[0]},{a[1]} L {b[0]},{b[1]}" fill="none" stroke="#437cac" stroke-width=".18" stroke-dasharray=".5 .3"/>')
    for p in board["parts"]:
        polygon(shape(p["envelope"]),"#c7d1da","#526778",.07,.6)
    for p in board["pads"]:
        polygon(shape(p["shape"]),"#bc9459","#97713e",.04)
    for p in board["parts"]:
        a,b=p["origin"]
        out.append(f'<text x="{a}" y="{b}" font-size="{font}" text-anchor="middle" fill="#172d38">{escape(p["id"])}</text>')
    return "\n".join(out+["</svg>"])+"\n"


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("geometry",help="placed pcb-geometry/1 JSON")
    parser.add_argument("--svg",required=True)
    parser.add_argument("--output",required=True)
    parser.add_argument("--policy", help="approved diagnostic placement preflight policy JSON")
    parser.add_argument("--trial-svg", help="layer-separated diagnostic copper review SVG (requires --policy)")
    parser.add_argument("--compare-outlines", action="store_true", help="trial permitted rectangular outline alternatives")
    args=parser.parse_args(argv)
    paths = [Path(args.geometry), Path(args.output), Path(args.svg)]
    paths += [Path(x) for x in (args.policy, args.trial_svg) if x]
    if len({p.resolve() for p in paths}) != len(paths):
        parser.error("input, policy and output paths must be distinct")
    if (args.trial_svg or args.compare_outlines) and not args.policy:
        parser.error("trial outputs and outline comparison require --policy")
    board=json.loads(Path(args.geometry).read_text(encoding="utf-8"))
    report=analyze(board)
    if args.policy:
        from .preflight import evaluate, compare_outlines
        policy=json.loads(Path(args.policy).read_text(encoding="utf-8"))
        trial, evidence=(compare_outlines if args.compare_outlines else evaluate)(board, policy)
        report["preflight"]=evidence
        if args.trial_svg:
            from .checkpoint import checkpoint_state, render_review
            svg=render_review(trial, checkpoint_state(board, trial)).replace(
                "Routing checkpoint |", "Private placement trial (not accepted routing) |")
            Path(args.trial_svg).write_text(svg, encoding="utf-8")
    Path(args.output).write_text(json.dumps(report,indent=2,allow_nan=False)+"\n",encoding="utf-8")
    Path(args.svg).write_text(render_svg(board,report),encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
