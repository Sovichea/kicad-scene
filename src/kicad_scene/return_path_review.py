"""Opt-in centerline witness against selected, stored native reference-zone fill."""
from hashlib import sha256
import json
from pathlib import Path

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from . import pcb_model, sexpr


def _intervals(line, copper):
    def lines(g):
        if g.geom_type == "LineString" and not g.is_empty:
            yield g
        elif hasattr(g, "geoms"):
            for part in g.geoms:
                yield from lines(part)

    gaps = []
    for piece in lines(line.difference(copper)):
        a, b = sorted(line.project(Point(p)) for p in (piece.coords[0], piece.coords[-1]))
        if a < b:
            gaps.append({
                "route_distance_interval_mm": [a, b],
                "start_xy_mm": list(line.interpolate(a).coords[0]),
                "end_xy_mm": list(line.interpolate(b).coords[0]),
                "length_mm": b - a,
            })
    return sorted(gaps, key=lambda row: row["route_distance_interval_mm"])


def review(board_path, intent):
    """Return geometric observations only; even full coverage is not approval."""
    path = Path(board_path)
    digest = sha256(path.read_bytes()).hexdigest()
    report = {
        "schema": "pcb-return-path-witness-report/1",
        "candidate_sha256": digest,
        "approval": False,
        "scope": "Explicit straight native spans over selected adjoining-layer stored zone fill only.",
        "not_evaluated": [
            "reference connectivity and source/load ties", "trace-width corridor",
            "via transfers", "coplanar return", "detours and copper necks",
            "fill freshness beyond supplied provenance", "SI, impedance or RF",
        ],
        "spans": [],
    }
    required = ("candidate_sha256", "native_refill_provenance", "spans")
    if not isinstance(intent, dict) or intent.get("schema") != "pcb-return-path-witness/1" or any(
        not intent.get(key) for key in required
    ) or not isinstance(intent.get("native_refill_provenance"), str) or not isinstance(intent.get("spans"), list):
        return dict(report, status="BLOCKED_DESIGN_METADATA", reason="Expected explicit witness schema, board SHA, refill provenance and spans.")
    if intent["candidate_sha256"] != digest:
        return dict(report, status="BLOCKED_GEOMETRY", reason="PCB digest differs from the declared refilled input.")
    board = pcb_model.load(path)
    tree = sexpr.parse_file(path)
    if sha256(path.read_bytes()).hexdigest() != digest:
        return dict(report, status="BLOCKED_GEOMETRY", reason="Native input changed during review.")
    tracks = {t.id: t for t in board.tracks}
    native = {
        sexpr.value(n, "uuid"): n for kind in ("segment", "arc")
        for n in sexpr.child_all(tree, kind)
    }
    zones = {z.id: z for z in board.zones}
    raw_zones = {sexpr.value(n, "uuid"): n for n in sexpr.child_all(tree, "zone")}
    cache = {}
    for span in intent["spans"]:
        if not isinstance(span, dict):
            report["spans"].append(dict(status="BLOCKED_DESIGN_METADATA", reason="Span must be an object."))
            continue
        row = {k: span.get(k) for k in (
            "net", "track_uuid", "signal_layer", "reference_layer", "reference_net", "reference_zone_uuids", "rationale"
        )}
        report["spans"].append(row)

        def blocked(reason, state="BLOCKED_DESIGN_METADATA"):
            row.update(status=state, reason=reason)

        ids = row["reference_zone_uuids"]
        if not all(isinstance(v, str) and v.strip() for k, v in row.items() if k != "reference_zone_uuids") or not (
            isinstance(ids, list) and ids and all(isinstance(i, str) and i for i in ids) and len(set(ids)) == len(ids)
        ):
            blocked("Declare exact track identity, signal and reference nets/layers, reference-zone UUIDs and rationale.")
            continue
        signal, ref = row["signal_layer"], row["reference_layer"]
        layers = board.copper_layers
        if signal not in layers or ref not in layers or abs(layers.index(signal) - layers.index(ref)) != 1:
            blocked("Reference must be an explicitly selected adjacent copper layer.")
            continue
        tid = row["track_uuid"]
        t, node = tracks.get(tid), native.get(tid)
        if t is None or node is None or t.net != row["net"] or t.layer != signal:
            blocked("Track UUID, net or layer does not match this PCB.", "BLOCKED_GEOMETRY")
            continue
        if t.arc:
            blocked("Native arcs are unsupported by this exact straight-span witness.", "BLOCKED_GEOMETRY")
            continue
        key = (ref, row["reference_net"], tuple(ids))
        if key not in cache:
            fills = []
            for zid in ids:
                z, raw = zones.get(zid), raw_zones.get(zid)
                if z is None or raw is None or z.is_keepout or z.net != row["reference_net"] or ref not in z.layers:
                    fills = []
                    break
                expected = [p for p in sexpr.child_all(raw, "filled_polygon") if sexpr.value(
                    p, "layer", z.layers[0] if len(z.layers) == 1 else ""
                ) == ref]
                actual = [g for layer, g in zip(z.fill_layers, z.fills) if layer == ref]
                if not expected or len(expected) != len(actual) or any(g.is_empty or not g.is_valid for g in actual):
                    fills = []
                    break
                fills.extend(actual)
            cache[key] = unary_union(fills) if fills else None
        copper = cache[key]
        if copper is None or not copper.is_valid or copper.is_empty:
            blocked("Selected reference zone is unmatched, unfilled or undecodable on the declared layer.", "BLOCKED_GEOMETRY")
            continue
        a, b = (sexpr.floats(node, attr) for attr in ("start", "end"))
        if len(a) != 2 or len(b) != 2 or a == b:
            blocked("Native straight span has no supported nonzero centerline.", "BLOCKED_GEOMETRY")
            continue
        line = LineString([a, b])
        gaps = _intervals(line, copper)
        row.update(status="REFERENCE_GAP_OBSERVED" if gaps else "NO_CENTERLINE_GAP_OBSERVED",
                   track_length_mm=line.length, track_width_mm=t.width, gap_intervals=gaps,
                   uncovered_length_mm=sum(g["length_mm"] for g in gaps),
                   longest_uncovered_interval_mm=max((g["length_mm"] for g in gaps), default=0.0))
    report["native_refill_provenance"] = intent["native_refill_provenance"]
    report["status"] = next(
        (s for s in ("BLOCKED_GEOMETRY", "BLOCKED_DESIGN_METADATA", "REVIEW")
         if s == "REVIEW" or any(r["status"] == s for r in report["spans"])), "REVIEW"
    )
    return report


def command(args):
    intent = json.loads(Path(args.intent).read_text(encoding="utf-8"))
    report = review(args.input, intent)
    payload = json.dumps(report, indent=2, allow_nan=False)
    if args.output:
        with Path(args.output).open("x", encoding="utf-8") as output:
            output.write(payload + "\n")
    else:
        print(payload)
    return 2 if report["status"].startswith("BLOCKED") else 1 if any(
        row["status"] == "REFERENCE_GAP_OBSERVED" for row in report["spans"]
    ) else 0
