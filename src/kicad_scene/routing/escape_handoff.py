"""Bounded, atomic, direction-aware joins of existing native straight escapes."""

from __future__ import annotations

from collections import Counter
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from math import dist, hypot
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import NAMESPACE_URL, UUID, uuid5

from shapely.geometry import LineString, Point, Polygon

from .. import constraint_bundle, drc, pcb_model, sexpr
from . import escape_fit
from .escape_launch import _rules_hashes
from .geometry import xy

SCHEMA = "pcb-escape-handoff/1"
REPORT = "pcb-escape-handoff-candidate/1"
EPS = 1e-6
ANGLE = 2 ** -.5 - 1e-5
MAX_STATES = 50_000
MAX_OPTIONS = 24
MAX_TRACKS = 16
MAX_WINDOW_DIAGONAL_MM = 35
TOKENS = re.compile(rb'"(?:\\.|[^"\\])*"|[^()"\s]+|[()]')


def _point(p):
    return tuple(round(a, 6) for a in xy(list(p) if isinstance(p, tuple) else p))


def _vector(a, b):
    return b[0] - a[0], b[1] - a[1]


def _unit(v):
    length = hypot(*v)
    if length == 0:
        raise ValueError("duplicate join point")
    return v[0] / length, v[1] / length


def _straight_45(a, b):
    x, y = map(abs, _vector(a, b))
    return min(x, y) <= EPS or abs(x - y) <= EPS


def _angle_ok(path, next_point):
    turns = [_unit(_vector(a, z)) for a, z in zip(path, path[1:] + [next_point])]
    return all(sum(x * z for x, z in zip(a, b)) >= ANGLE for a, b in zip(turns, turns[1:]))


def _simplify(points):
    result = []
    for point in points:
        if result and result[-1] == point:
            continue
        if len(result) >= 2:
            a = _unit(_vector(result[-2], result[-1]))
            b = _unit(_vector(result[-1], point))
            if all(abs(x - y) < EPS for x, y in zip(a, b)):
                result.pop()
        result.append(point)
    return result


def _routes(a, z):
    """Exact cardinal/diagonal joins; no projection onto an arbitrary routing grid."""
    dx, dy = _vector(a, z)
    if _straight_45(a, z):
        return [[a, z]]
    k = min(abs(dx), abs(dy))
    shift = (k if dx > 0 else -k, k if dy > 0 else -k)
    return [[a, _point((a[0] + shift[0], a[1] + shift[1])), z],
            [a, _point((z[0] - shift[0], z[1] - shift[1])), z]]


def _sites(origin, path):
    """Vertices and exact ray intersections on replaceable native segments."""
    for index, (a, z) in enumerate(zip(path, path[1:])):
        yield index, z
        vx, vy = _vector(a, z)
        for gx, gy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            denominator = gy * vx - gx * vy
            if abs(denominator) <= EPS:
                continue
            t = (gy * (origin[0] - a[0]) - gx * (origin[1] - a[1])) / denominator
            if EPS < t < 1 - EPS:
                yield index, _point((a[0] + vx * t, a[1] + vy * t))


def _polygon(points, label):
    if not isinstance(points, list) or not 3 <= len(points) <= 32:
        raise ValueError(f"{label} expects three to 32 XY vertices")
    p = Polygon([_point(i) for i in points])
    if not p.is_valid or p.is_empty or p.area < EPS:
        raise ValueError(f"invalid {label}")
    return p


def _uuid(value):
    parsed = UUID(str(value))
    if str(parsed) != value:
        raise ValueError("canonical modern native UUID required")
    return value


def _bounds(resolver, kind, layer, context, key):
    return [size for size, _, _ in escape_fit._conditional_limits(resolver, kind, layer, context, key)]


def _pair_clearance(resolver, a, b, layer):
    """Use both directions. Unknown native predicates contribute conservative limits."""
    vals = []
    for x, y in ((a, b), (b, a)):
        context = drc._context(x, resolver, layer, y)
        r = resolver.clearance(x.net, y.net, layer, context,
                               project_clearance=getattr(y, "local_clearance", None))
        if r is not None:
            vals.append(r.value)
        vals.extend(_bounds(resolver, "clearance", layer, context, "min"))
    return max(vals, default=0.0)


def _paths(tree, board, layer, specs):
    """Validate exact chains from fixed native vias to fixed continuation tracks."""
    tracks = {item.id: item for item in board.tracks if item.id}
    vias = {item.id: item for item in board.vias if item.id}
    if (len(tracks) != len([x for x in board.tracks if x.id]) or
            len(vias) != len([x for x in board.vias if x.id])):
        raise ValueError("ambiguous native track or via UUID")
    segments = {str(sexpr.value(node, "uuid")): node for node in sexpr.child_all(tree, "segment")}
    used, visited = set(), set()
    rows = []
    for m in specs:
        escape_fit._fields(m, ("net", "anchor_via", "movable_tracks", "continuation_track"))
        net = escape_fit._name(m["net"])
        if net in visited:
            raise ValueError("each group net must be unique")
        visited.add(net)
        anchor = vias.get(_uuid(m["anchor_via"]))
        if anchor is None or anchor.net != net or layer not in anchor.layers:
            raise ValueError(f"{net}: fixed via does not serve the requested layer and net")
        ids = m["movable_tracks"]
        if not isinstance(ids, list) or not 1 <= len(ids) <= MAX_TRACKS:
            raise ValueError(f"{net}: bounded list of movable tracks required")
        ids = [_uuid(u) for u in ids]
        tail = _uuid(m["continuation_track"])
        identity = [*ids, tail, anchor.id]
        if len(set(identity)) != len(identity) or set(identity) & used:
            raise ValueError("duplicated or shared route objects")
        used.update(identity)
        path = [_point(anchor.at)]
        row_tracks = []
        for ident in [*ids, tail]:
            t, node = tracks.get(ident), segments.get(ident)
            if (t is None or node is None or t.net != net or t.layer != layer or
                    t.arc or t.geometry is None or t.status != "exact"):
                raise ValueError(f"{net}: expected an exact, same-layer native straight track")
            if {sexpr.tag(x) for x in node[1:]} - {"start", "end", "width", "layer", "net", "uuid"}:
                raise ValueError(f"{net}: track carries native properties this bounded edit cannot preserve")
            p, q = [_point(sexpr.floats(node, key)) for key in ("start", "end")]
            if p == q or not _straight_45(p, q):
                raise ValueError(f"{net}: non-octilinear or zero-length track")
            if path[-1] not in (p, q):
                raise ValueError(f"{net}: ordered tracks do not form a chain from the fixed via")
            path.append(q if path[-1] == p else p)
            row_tracks.append(t)
        if len(set(path)) != len(path) or not LineString(path).is_simple:
            raise ValueError(f"{net}: input is not one simple local chain")
        width = row_tracks[0].width
        if width <= 0 or any(t.width != width for t in row_tracks):
            raise ValueError(f"{net}: mixed widths are not editable")
        rows.append({"net": net, "anchor": anchor.id, "movable": ids, "tail": tail,
                     "path": path[:-1], "next": path[-1], "width": width})
    return sorted(rows, key=lambda m: m["net"])


def _native_nodes(raw):
    """Find exact top-level spans, preserving all unrelated bytes."""
    stack = []
    for match in TOKENS.finditer(raw):
        part = match[0]
        if part == b"(":
            stack.append(match.start())
        elif part == b")":
            if not stack:
                raise ValueError("malformed native board")
            start = stack.pop()
            if len(stack) == 1:
                yield start, match.end()
    if stack:
        raise ValueError("malformed native board")


def _check_group_references(tree, removable):
    for group in sexpr.child_all(tree, "group"):
        if removable & set(map(str, sexpr.values(group, "members"))):
            raise ValueError("a movable segment belongs to a native group")
    for node in sexpr.child_all(tree, "generated"):
        if removable & set(map(str, sexpr.values(node, "members"))):
            raise ValueError("a movable segment belongs to a native generator")


def _options(row, fixed, resolver, board, layer, window, off_limits):
    path, nxt = row["path"], row["next"]
    width = row["width"]
    net = row["net"]
    radius = width / 2
    old = LineString(path)
    old_span = old.buffer(radius)
    if not window.covers(old_span):
        return [], "movable native copper extends outside the declared window"
    if any(old_span.intersects(area) for area in off_limits):
        return [], "moving the declared prefix could affect protected copper"
    target = pcb_model.Track("handoff", net, layer, width, None)
    ctx = drc._context(target, resolver, layer)
    minimum = resolver.minimum("track_width", layer=layer, net=net, context=ctx)
    if (width < max([minimum.value if minimum else 0,
                     *_bounds(resolver, "track_width", layer, ctx, "min")]) - EPS or
            width > min(_bounds(resolver, "track_width", layer, ctx, "max"), default=float("inf")) + EPS):
        return [], "track width could violate an effective native constraint"
    edge = resolver.minimum("edge_clearance", layer=layer, net=net, context=ctx)
    setback = max([edge.value if edge else 0, *_bounds(resolver, "edge_clearance", layer, ctx, "min")])
    boundary = board.outline.buffer(-(radius + setback + EPS))
    checked, prior_contacts = [], []
    tail_line = LineString([path[-1], nxt])
    for obj in fixed:
        if obj.id in (row["anchor"], row["tail"]):
            continue
        if obj.geometry is None:
            return [], "unsupported native copper on the edited layer"
        if obj.net == net:
            # A pre-existing contact near the fixed continuation may remain only
            # if the proposed copper preserves the contact area, not merely its net name.
            if old_span.intersects(obj.geometry):
                prior_contacts.append((obj.geometry, old_span.intersection(obj.geometry)))
                continue
            required = 0.0
        else:
            required = _pair_clearance(resolver, target, obj, layer)
        if window.distance(obj.geometry) <= required + EPS:
            checked.append((obj.geometry, required))
    def valid(points):
        if (not _angle_ok(points, nxt) or not all(_straight_45(a, z) for a, z in zip(points, points[1:])) or
                any(dist(a, z) < width - EPS for a, z in zip(points, points[1:]))):
            return None
        line = LineString(points)
        if not line.is_simple or not boundary.covers(line):
            return None
        if not line.intersection(tail_line).equals(Point(path[-1])):
            return None
        band = line.buffer(radius)
        if (not window.covers(band) or any(band.intersects(area) for area in off_limits) or
                any(line.distance(geom) <= radius + limit + EPS for geom, limit in checked)):
            return None
        for fixed_geometry, previous in prior_contacts:
            contact = band.intersection(fixed_geometry)
            if not contact.buffer(EPS).covers(previous) or not previous.buffer(EPS).covers(contact):
                return None
        return line
    possibilities = {}
    for index, z in sorted(set(_sites(path[0], path))):
        if z == path[0]:
            continue
        for shortcut in _routes(path[0], z):
            proposed = _simplify([*shortcut, *path[index + 1:]])
            if len(proposed) < 2:
                continue
            line = valid(proposed)
            if line is not None and line.length < old.length - EPS:
                possibilities[tuple(proposed)] = (line.length, line, True)
    original = valid(path)
    if original is not None:
        possibilities[tuple(path)] = (original.length, original, False)
    r = [(points, *outcome) for points, outcome in possibilities.items()]
    r.sort(key=lambda opt: (opt[1], len(opt[0]), opt[0]))
    return r[:MAX_OPTIONS], "no directed route fitting fixed copper and declared protection"


def propose(input_path, spec):
    """Return local geometric proposals; no output board and no native acceptance claim."""
    src = Path(input_path)
    if src.suffix != ".kicad_pcb":
        raise ValueError("a modern native .kicad_pcb is required")
    escape_fit._fields(spec, ("schema", "source_sha256", "layer", "window_mm", "protected_regions", "members"), ("timing_intent",))
    if spec["schema"] != SCHEMA:
        raise ValueError("unsupported escape-handoff schema")
    raw = src.read_bytes()
    fingerprint = sha256(raw).hexdigest()
    if spec["source_sha256"] != fingerprint:
        raise ValueError("source fingerprint does not match the declared handoff intent")
    rules = _rules_hashes(src)
    if src.with_suffix(".kicad_pro").name not in rules:
        raise ValueError("handoff requires the unchanged native .kicad_pro")
    window = _polygon(spec["window_mm"], "handoff window")
    lo_x, lo_y, hi_x, hi_y = window.bounds
    if hypot(hi_x - lo_x, hi_y - lo_y) > MAX_WINDOW_DIAGONAL_MM:
        raise ValueError("handoff window exceeds supported bounded local scope")
    if not isinstance(spec["members"], list) or not 2 <= len(spec["members"]) <= 8:
        raise ValueError("declare two to eight distinct group members")
    if "timing_intent" in spec:
        from .timing_acceptance import validate_intent
        expected = [escape_fit._name(m["net"]) for m in spec["members"]]
        validate_intent(spec["timing_intent"], expected_nets=expected)
    board, resolver = constraint_bundle.resolver_context(src)
    tree = sexpr.parse(raw.decode("utf-8"))
    if src.read_bytes() != raw or rules != _rules_hashes(src):
        raise ValueError("source or native rule files changed while reading")
    layer = spec["layer"]
    if not isinstance(layer, str) or layer not in board.copper_layers or not board.outline_closed or board.outline is None:
        raise ValueError("supported native copper layer and exact closed outline required")
    groups = spec["protected_regions"]
    if not isinstance(groups, list) or len(groups) > 32:
        raise ValueError("declare a bounded protected_regions list, including an explicit empty list if not applicable")
    region_ids, protected = set(), []
    for p in groups:
        escape_fit._fields(p, ("id", "layers", "polygon_mm"))
        ident = escape_fit._name(p["id"])
        layers = p["layers"]
        if (ident in region_ids or not isinstance(layers, list) or not layers or
                any(not isinstance(k, str) or k not in board.copper_layers for k in layers)):
            raise ValueError("invalid protected region identity or layer coverage")
        region_ids.add(ident)
        polygon = _polygon(p["polygon_mm"], "protected region")
        if layer in layers:
            protected.append(polygon)
    plane_zones = [z for z in board.zones if not z.is_keepout]
    report = {"schema": REPORT, "source_sha256": fingerprint, "source_rules_sha256": rules, "layer": layer,
              "status": "blocked", "native_verification": "required", "return_reference_geometry": "not_evaluated",
              "timing_acceptance": {"status": "not_evaluated"},
              "protected_regions_on_layer": len(protected), "conductive_zones": len(plane_zones), "members": []}
    if plane_zones and not groups:
        return dict(report, reason="conductive zones require explicit layer-scoped protected geometry")
    for z in board.zones:
        if layer not in z.layers:
            continue
        if z.is_keepout and z.keepout.get("tracks") != "not_allowed":
            continue
        if z.outline is None or not z.outline.is_valid:
            return dict(report, reason="native protected zone outline is unsupported on this layer")
        protected.append(z.outline)
    rows = _paths(tree, board, layer, spec["members"])
    removable = {t for m in rows for t in m["movable"]}
    _check_group_references(tree, removable)
    fixed = [x for x in board.copper_objects() if layer in x.layers and x.id not in removable]
    # Unsupported route/footprint/parser forms can conceal other copper; native DRC remains required too.
    if any(x.geometry is None for x in fixed):
        return dict(report, reason="native copper geometry unsupported on the edited layer")
    candidates = []
    for m in rows:
        options, reason = _options(m, fixed, resolver, board, layer, window, protected)
        if not options:
            return dict(report, failing_net=m["net"], reason=reason)
        candidates.append(options)
    # Most-constrained-first branch and bound. Preserve a hard global deterministic budget.
    order = sorted(range(len(rows)), key=lambda i: (len(candidates[i]), rows[i]["net"]))
    targets = [pcb_model.Track("handoff", r["net"], layer, r["width"], None) for r in rows]
    gaps = {(a, b): (rows[a]["width"] + rows[b]["width"]) / 2
            + _pair_clearance(resolver, targets[a], targets[b], layer) + EPS
            for a in range(len(rows)) for b in range(len(rows)) if a != b}
    best, current, visits, exhausted = None, {}, 0, False

    def visit(depth, length):
        nonlocal best, visits, exhausted
        if exhausted or best is not None and length > best[0][0] + EPS:
            return
        if depth == len(order):
            key = (round(length, 9), sum(len(current[i][0]) for i in order),
                   tuple(current[i][0] for i in range(len(rows))))
            if best is None or key < best[0]:
                best = key, dict(current)
            return
        index = order[depth]
        for option in candidates[index]:
            visits += 1
            if visits > MAX_STATES:
                exhausted = True
                return
            if all(option[2].distance(old[2]) > gaps[index, k] for k, old in current.items()):
                current[index] = option
                visit(depth + 1, length + option[1])
                del current[index]

    visit(0, 0.0)
    if exhausted or best is None:
        return dict(report, status="search_exhausted" if exhausted else "blocked",
                    bounded_states=visits, reason="no complete group established inside the bounded search")
    deltas = []
    for index, row in enumerate(rows):
        points, length, _, changed = best[1][index]
        deltas.append({"net": row["net"], "anchor_via": row["anchor"], "fixed_continuation_track": row["tail"],
                       "removed_tracks": row["movable"] if changed else [], "new_points_mm": [list(p) for p in points] if changed else [],
                       "trace_width_mm": row["width"], "saved_mm": round(LineString(row["path"]).length - length, 6)})
    changed = any(r["removed_tracks"] for r in deltas)
    return dict(report, status="proposed-local-handoff" if changed else "already-coherent",
                bounded_states=visits, members=deltas)


def _fresh_path(path, label):
    if not path.parent.is_dir():
        raise ValueError(f"{label} parent must be an existing directory")
    if path.exists() or path.is_symlink():
        raise ValueError(f"use a new {label} file")


def _check_report_path(path):
    if path.suffix != ".json":
        raise ValueError("use a new .json report file")
    _fresh_path(path, "report")


def _check_candidate_path(src, out):
    if src.name != out.name or src.resolve() == out.resolve():
        raise ValueError("use a new scratch board file with the same basename as the source")
    _fresh_path(out, "scratch board")


def _receipt_bytes(report):
    return (json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode("utf-8")


@contextmanager
def _staged_output(destination, payload):
    """Prepare and flush all bytes without exposing the final name."""
    temporary = None
    try:
        with NamedTemporaryFile(dir=destination.parent, prefix=".escape-handoff-", delete=False) as file:
            temporary = Path(file.name)
            if file.write(payload) != len(payload):
                raise OSError("short handoff output write")
            file.flush()
            os.fsync(file.fileno())
        yield temporary
    finally:
        if temporary is not None:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                # Scratch cleanup cannot change the publication outcome.
                pass


def _is_staged_output(destination, temporary):
    try:
        return os.path.samestat(destination.lstat(), temporary.lstat())
    except FileNotFoundError:
        return False


def write_report(path, report):
    """Publish an exclusive, complete report without a candidate PCB."""
    out = Path(path)
    _check_report_path(out)
    with _staged_output(out, _receipt_bytes(report)) as staged:
        os.link(staged, out)


def _publish_candidate(out, payload, report_path, receipt):
    with _staged_output(out, payload) as board:
        if report_path is None:
            os.link(board, out)
            return
        with _staged_output(report_path, _receipt_bytes(receipt)) as report:
            # No board can become visible unless the report's final link won.
            os.link(report, report_path)
            try:
                os.link(board, out)
            except BaseException:
                try:
                    if not _is_staged_output(out, board) and _is_staged_output(report_path, report):
                        report_path.unlink(missing_ok=True)
                except OSError as rollback_error:
                    raise OSError("candidate publication failed; report rollback also failed") from rollback_error
                raise


def materialize_candidate(input_path, output_path, spec, *, report_path=None):
    """Create a scratch candidate when positive; optionally publish a matched report first."""
    src, out = Path(input_path), Path(output_path)
    _check_candidate_path(src, out)
    receipt_path = Path(report_path) if report_path is not None else None
    if receipt_path is not None:
        _check_report_path(receipt_path)
        if out.resolve() == receipt_path.resolve():
            raise ValueError("report and candidate must be distinct files")
    report = propose(src, spec)
    timing_intent = spec.get("timing_intent")
    if report["status"] == "proposed-local-handoff":
        return _write_candidate(src, out, report, report_path=receipt_path, timing_intent=timing_intent)
    if report["status"] == "already-coherent" and timing_intent is not None:
        original = src.read_bytes()
        if sha256(original).hexdigest() != report["source_sha256"]:
            raise ValueError("native source changed before the timing check")
        report = _check_timing(original, src, report, timing_intent)
    if receipt_path is not None:
        write_report(receipt_path, report)
    return report


def _check_timing(payload, path, report, timing_intent):
    if timing_intent is None:
        return report
    from .timing_acceptance import inspect_native_bytes
    checked = inspect_native_bytes(payload, timing_intent, origin=path)
    if checked["status"] != "within_limits":
        # The nested timing digest identifies the inspected proposed bytes.
        # Do not provide a publication digest/count to suggest a board exists.
        diagnostic = {k: v for k, v in report.items()
                      if k not in {"candidate_sha256", "removed_native_tracks", "added_native_tracks"}}
        return dict(diagnostic, status="timing-rejected", members=[], timing_acceptance=checked,
                    reason="exact native route bytes did not satisfy declared timing acceptance")
    return dict(report, timing_acceptance=checked)


def _write_candidate(src, out, report, *, report_path=None, timing_intent=None):
    _check_candidate_path(src, out)
    if report["status"] != "proposed-local-handoff":
        raise ValueError("cannot publish a nonpositive group proposal")
    original = src.read_bytes()
    if sha256(original).hexdigest() != report["source_sha256"]:
        raise ValueError("native source changed before materialization")
    if _rules_hashes(src) != report["source_rules_sha256"] or _rules_hashes(out) != report["source_rules_sha256"]:
        raise ValueError("scratch destination requires byte-identical native project/rules")
    tree = sexpr.parse(original.decode("utf-8"))
    nets = {str(x[2]): str(x[1]) for x in sexpr.child_all(tree, "net") if len(x) >= 3}
    wanted = {uid for row in report["members"] for uid in row["removed_tracks"]}
    pieces, count, position = [], Counter(), 0
    for a, b in _native_nodes(original):
        if not re.match(rb'\(segment\s', original[a:b]):
            continue
        node = sexpr.parse(original[a:b].decode("utf-8"))
        ident = sexpr.value(node, "uuid")
        if ident in wanted:
            pieces.append(original[position:a])
            position = b
            count[ident] += 1
    if set(count) != wanted or max(count.values(), default=0) != 1:
        raise ValueError("cannot identify all and only distinct declared native segments")
    result, new_ids = [], []
    for m in report["members"]:
        ids = []
        ps = m["new_points_mm"]
        for index, (a, b) in enumerate(zip(ps, ps[1:])):
            uid = str(uuid5(NAMESPACE_URL, f"{report['source_sha256']}:handoff:{m['net']}:{index}:{a}:{b}"))
            n = nets.get(m["net"], json.dumps(m["net"], ensure_ascii=False))
            result.append(f'(segment (start {a[0]:.6f} {a[1]:.6f}) (end {b[0]:.6f} {b[1]:.6f}) '
                          f'(width {m["trace_width_mm"]:.6f}) (layer {json.dumps(report["layer"])}) (net {n}) (uuid "{uid}"))')
            ids.append(uid)
        new_ids.append(dict(m, added_tracks=ids))
    end = len(original.rstrip()) - 1
    if original[end:end + 1] != b")":
        raise ValueError("cannot edit malformed native board")
    payload = b"".join(pieces) + original[position:end] + ("\n  " + "\n  ".join(result) + "\n").encode() + original[end:]
    parsed = sexpr.parse(payload.decode())
    if sexpr.tag(parsed) != "kicad_pcb":
        raise ValueError("malformed native scratch candidate")
    receipt = dict(report, members=new_ids, candidate_sha256=sha256(payload).hexdigest(),
                   removed_native_tracks=len(wanted), added_native_tracks=len(result))
    receipt = _check_timing(payload, out, receipt, timing_intent)
    if receipt["status"] == "timing-rejected":
        if report_path is not None:
            write_report(report_path, receipt)
        return receipt
    _publish_candidate(out, payload, report_path, receipt)
    return receipt
