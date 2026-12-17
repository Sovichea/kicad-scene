"""Optional, read-only style review for short same-net steps in fixed routes."""
import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from kicad_scene import sexpr


def short_steps(tracks, max_length=0.25):
    """Find short interior steps between parallel, same-direction flanks."""
    tracks = tuple(tracks)
    incident = defaultdict(list)
    for ix, track in enumerate(tracks):
        key = track["net"], track["layer"]
        for end, other in [(track["a"], track["b"]), (track["b"], track["a"])]:
            incident[key, end].append((ix, other))
    warnings = []

    def angle(u, v):
        return abs(math.degrees(math.atan2(
            u[0]*v[1] - u[1]*v[0], u[0]*v[0] + u[1]*v[1])))

    for ix, track in enumerate(tracks):
        a, b = sorted((track["a"], track["b"]))
        d = math.dist(a, b)
        if not 0 < d < max_length:
            continue
        key = track["net"], track["layer"]
        neighbors = [incident.get((key, p), []) for p in (a, b)]
        if any(len(rows) != 2 for rows in neighbors):
            continue
        ((before_ix, before), (after_ix, after)) = [
            next(pair for pair in rows if pair[0] != ix) for rows in neighbors
        ]
        if before_ix == after_ix or before == a or after == b:
            continue
        u, v, w = [(q[0]-p[0], q[1]-p[1]) for p, q in
                   ((before, a), (a, b), (b, after))]
        left, right = angle(u, v), angle(v, w)
        if angle(u, w) <= 0.25 and min(left, right) > 20.0:
            warnings.append(dict(severity="warning", code="SHORT_PARALLEL_STEP",
                                 net=key[0], layer=key[1], a=a, b=b,
                                 track_id=track["id"], length_mm=d,
                                 deflections_deg=[round(left, 6), round(right, 6)],
                                 adjacent_track_ids=[tracks[before_ix]["id"], tracks[after_ix]["id"]]))
    return sorted(warnings, key=lambda x: (x["net"], x["layer"], x["a"], x["b"], x["track_id"]))


def read_native(path, nets, layer):
    board = sexpr.parse(path.read_text(encoding="utf-8"))
    numeric = {row[1]: row[2] for row in sexpr.child_all(board, "net") if len(row) == 3}
    tracks = []
    for row in sexpr.child_all(board, "segment"):
        net = sexpr.value(row, "net")
        net = numeric.get(net, net)
        if net in nets and sexpr.value(row, "layer") == layer:
            tracks.append(dict(net=net, layer=layer,
                               id=sexpr.value(row, "uuid") or sexpr.value(row, "tstamp"),
                               a=tuple(map(float, sexpr.child(row, "start")[1:])),
                               b=tuple(map(float, sexpr.child(row, "end")[1:]))))
    missing = nets - {t["net"] for t in tracks}
    if missing:
        raise ValueError(f"No straight tracks on {layer} for: {', '.join(sorted(missing))}")
    return tracks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("--net", action="append", required=True)
    parser.add_argument("--layer", required=True)
    args = parser.parse_args()
    try:
        warnings = short_steps(read_native(args.board, set(args.net), args.layer))
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(json.dumps({"style_warnings": warnings}, indent=2))


if __name__ == "__main__":
    main()
