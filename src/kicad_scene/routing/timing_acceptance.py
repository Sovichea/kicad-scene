"""Read-only acceptance of explicitly bounded native planar trace lengths."""
from collections import Counter, defaultdict
from dataclasses import dataclass
from hashlib import sha256
import json
import math
from pathlib import Path

from shapely.geometry import Point
from shapely.strtree import STRtree

from .. import pcb, pcb_model, sexpr
from ..track_geometry import ARC_ERROR_MM, track_centerline, track_length

SCHEMA = "pcb-route-timing-acceptance/1"
REPORT = "pcb-route-timing-acceptance-report/1"
MEASURE = "planar_copper_centerline_mm"
SCALE = 1_000_000
EPS_MM = 1e-9
ARC_GUARD = 2 * ARC_ERROR_MM + 1e-6


class Unmeasurable(ValueError):
    """A physical trace length cannot safely be attributed to this intent."""


def _fields(data, required, optional=()):
    if not isinstance(data, dict) or not set(required) <= set(data) or set(data) - set(required) - set(optional):
        raise ValueError("timing intent requires " + ", ".join(required) + "; optional: " + ", ".join(optional))


def _name(value):
    if not isinstance(value, str) or not value.strip() or value.strip() != value or any(ord(c) < 32 for c in value):
        raise ValueError("expected exact, nonempty native identity")
    return value


def _length(value, *, allow_zero=False):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0 or (value == 0 and not allow_zero):
        raise ValueError("expected a positive finite length in mm (nonnegative for matching)")
    return value


def validate_intent(intent, *, expected_nets=None):
    """Fail closed if a caller omitted or did not bound an identified timing member."""
    _fields(intent, ("schema", "group", "measure", "basis", "members"), ("matching",))
    if intent["schema"] != SCHEMA or intent["measure"] != MEASURE:
        raise ValueError("timing intent must explicitly select native planar copper centerline mm")
    _name(intent["group"])
    _fields(intent["basis"], ("kind", "note"))
    if intent["basis"]["kind"] not in ("declared_requirement", "inferred_benchmark"):
        raise ValueError("distinguish actual requirements from inferred benchmark targets")
    _name(intent["basis"]["note"])
    rows = intent["members"]
    if not isinstance(rows, list) or not 1 <= len(rows) <= 96:
        raise ValueError("declare one to 96 timing members")
    nets, pins = set(), set()
    for row in rows:
        _fields(row, ("net", "from", "to", "min_mm", "max_mm"))
        name = _name(row["net"])
        if name in nets:
            raise ValueError("duplicate exact timing net")
        nets.add(name)
        for key in ("from", "to"):
            _fields(row[key], ("ref", "pad"))
            pin = (_name(row[key]["ref"]), _name(row[key]["pad"]))
            if pin in pins:
                raise ValueError("duplicate physical terminal in timing intent")
            pins.add(pin)
        if _length(row["min_mm"]) > _length(row["max_mm"]):
            raise ValueError("timing minimum exceeds maximum")
    if expected_nets is not None and not set(expected_nets) <= nets:
        raise ValueError("timing intent does not cover all candidate group nets")
    if "matching" in intent:
        _fields(intent["matching"], ("max_span_mm",))
        _length(intent["matching"]["max_span_mm"], allow_zero=True)
        if len(nets) < 2:
            raise ValueError("matching needs at least two declared members")


def _pos(values):
    vals = list(values)
    if len(vals) < 2 or any(not math.isfinite(float(v)) for v in vals[:2]):
        raise Unmeasurable("missing native coordinate")
    return tuple(round(float(v) * SCALE) for v in vals[:2])


def _mm(values):
    return tuple(v / SCALE for v in values)


@dataclass(frozen=True)
class Track:
    id: str
    a: tuple
    b: tuple
    length: float
    shape: object
    kind: str


def _native(node, index, layers):
    kind = sexpr.tag(node)
    uid = str(sexpr.value(node, "uuid") or sexpr.value(node, "tstamp") or f"{kind}:{index}")
    if kind == "via":
        at = _pos(sexpr.floats(node, "at"))
        span = pcb_model._layer_range(list(sexpr.values(node, "layers")), layers)
        width, drill = (float(sexpr.value(node, name, 0)) for name in ("size", "drill"))
        if len(span) < 2 or not (math.isfinite(width) and math.isfinite(drill) and width > drill > 0):
            raise Unmeasurable("invalid native via")
        return uid, at, span, width
    layer = sexpr.value(node, "layer")
    a, b = (_pos(sexpr.floats(node, key)) for key in ("start", "end"))
    width = float(sexpr.value(node, "width", 0))
    if a == b or layer not in layers or not math.isfinite(width) or width <= 0:
        raise Unmeasurable("invalid native trace endpoints, width, or layer")
    track = dict(a=_mm(a), b=_mm(b), width_mm=width)
    if kind == "arc":
        track["mid"] = _mm(_pos(sexpr.floats(node, "mid")))
    return Track(uid, (layer, *a), (layer, *b), track_length(track), track_centerline(track), kind)


def _crossings(tracks):
    layers = defaultdict(list)
    for t in tracks:
        layers[t.a[0]].append(t)
    for group in layers.values():
        tree = STRtree([t.shape for t in group])
        for i, a in enumerate(group):
            for j in map(int, tree.query(a.shape, predicate="dwithin", distance=ARC_GUARD)):
                if j <= i:
                    continue
                b = group[j]
                shared = {a.a, a.b} & {b.a, b.b}
                crossed = a.shape.intersection(b.shape)
                if (len(shared) == 1 and crossed.length <= ARC_GUARD and
                        (crossed.is_empty or Point(_mm(next(iter(shared))[1:])).buffer(ARC_GUARD).covers(crossed))):
                    continue
                if not shared and crossed.is_empty and (
                        a.kind != "arc" and b.kind != "arc" or a.shape.distance(b.shape) > ARC_GUARD):
                    continue
                raise Unmeasurable("same-layer centerlines cross or overlap outside one shared endpoint")


def _pad(by_pin, address, exact_net, layers):
    found = by_pin.get((address["ref"], address["pad"]), ())
    if len(found) != 1:
        raise Unmeasurable("missing or ambiguous exact native footprint/pad identity")
    p = found[0]
    if (p.net != exact_net or not p.terminal or p.status != "exact" or not set(p.layers) <= set(layers)
            or not p.geometry.covers(Point(_mm(_pos(p.at))))):
        raise Unmeasurable("declared native pad is not an exact copper terminal on that exact net")
    return p


def _measure(board, by_pin, net_pads, row, objects):
    name = row["net"]
    pads = [_pad(by_pin, row[k], name, board.copper_layers) for k in ("from", "to")]
    if len(net_pads.get(name, ())) != 2:
        raise Unmeasurable("expected exactly two native terminals; additional loads are not inferred")
    if any(z.net == name and not z.is_keepout for z in board.zones):
        raise Unmeasurable("same-net area copper makes a unique trace path unsupported")
    if not objects or len(objects) > 12_000:
        raise Unmeasurable("no native route or exceeded bounded inspection size")
    tracks, vias = [], []
    for i, node in objects:
        r = _native(node, i, board.copper_layers)
        (tracks if isinstance(r, Track) else vias).append(r)
    ids = [t.id for t in tracks] + [v[0] for v in vias]
    if not tracks or len(set(ids)) != len(ids):
        raise Unmeasurable("no trace path or duplicate native routed object identity")
    _crossings(tracks)
    graph, occupied = defaultdict(list), defaultdict(set)

    def add(a, b, length, uid, kind):
        graph[a].append((b, length, uid, kind))
        graph[b].append((a, length, uid, kind))

    for t in tracks:
        add(t.a, t.b, t.length, t.id, t.kind)
        for endpoint in (t.a, t.b):
            occupied[endpoint[1:]].add(endpoint[0])
    terminals = []
    for pad in pads:
        at = _pos(pad.at)
        choices = sorted(set(pad.layers) & occupied[at])
        if len(choices) != 1:
            raise Unmeasurable("each native pad needs one centered trace endpoint on one copper layer")
        terminals.append((choices[0], *at))
    if terminals[0] == terminals[1]:
        raise Unmeasurable("declared pads resolve to one trace port")
    sites = set()
    for uid, at, span, diameter in vias:
        if at in sites:
            raise Unmeasurable("coincident or stacked via topology is unsupported")
        sites.add(at)
        ports = sorted(occupied[at] & set(span))
        if len(ports) != 2:
            raise Unmeasurable("a native via must serve exactly two explicit trace endpoints")
        point = Point(_mm(at))
        if any(t.a[0] in span and at not in (t.a[1:], t.b[1:]) and t.shape.distance(point) <= diameter/2 for t in tracks):
            raise Unmeasurable("native via intersects an unported same-net trace")
        add((ports[0], *at), (ports[1], *at), 0.0, uid, "via")
    if {k for k,v in graph.items() if len(v)==1} != set(terminals) or any(len(v) not in (1,2) for v in graph.values()):
        raise Unmeasurable("native route has a branch, open, or ambiguous endpoint")
    at, finish = terminals
    seen, lengths, route_ids, layers = set(), [], [], set()
    via_count, prior = 0, None
    while at not in seen:
        seen.add(at)
        if at == finish:
            break
        opts = [e for e in graph[at] if e[0] != prior]
        if len(opts) != 1:
            raise Unmeasurable("native route is not one unique continuous path")
        nxt, length, uid, kind = opts[0]
        route_ids.append(uid)
        if kind == "via":
            via_count += 1
        else:
            lengths.append(length)
            layers.add(at[0])
        prior, at = at, nxt
    if at != finish or len(seen) != len(graph) or len(route_ids) != len(ids):
        raise Unmeasurable("unmeasured same-net spur, isolated island, or loop")
    return math.fsum(lengths), route_ids, sorted(layers), len(lengths), via_count


def inspect_native_bytes(data, intent, *, origin=None):
    """Measure the exact native bytes under consideration for publication."""
    validate_intent(intent)
    tree = sexpr.parse(data.decode("utf-8"))
    if sexpr.tag(tree) != "kicad_pcb":
        raise ValueError("timing acceptance requires a native KiCad board")
    board = pcb_model._from_kicad(tree, Path(origin or "native-timing-candidate.kicad_pcb"))
    defs = [n for n in sexpr.child_all(tree,"net") if len(n)>=3]
    nets = {str(n[1]):str(n[2]) for n in defs}
    if len(nets) != len(defs):
        raise ValueError("ambiguous duplicate native net code")
    duplicate_names = {n for n,k in Counter(nets.values()).items() if k>1}
    selected = {row["net"] for row in intent["members"]}
    objects, by_pin, net_pads = defaultdict(list), defaultdict(list), defaultdict(list)
    for j,n in enumerate(tree[1:]):
        if sexpr.tag(n) in ("segment","arc","via"):
            name = pcb._net_name(n,nets)
            if name in selected:
                objects[name].append((j,n))
    for pad in board.pads:
        by_pin[pad.part,pad.number].append(pad)
        if pad.net in selected:
            net_pads[pad.net].append(pad)
    rows,lengths=[],[]
    for m in intent["members"]:
        row=dict(m)
        try:
            if m["net"] in duplicate_names:
                raise Unmeasurable("multiple native net codes share the same exact name")
            length,ids,layers,n,vias=_measure(board,by_pin,net_pads,m,objects[m["net"]])
        except (ValueError,TypeError,OverflowError) as e:
            row.update(status="unmeasurable",reason=str(e),physical_length_mm=None)
        else:
            lengths.append(length)
            fits=m["min_mm"]-EPS_MM<=length<=m["max_mm"]+EPS_MM
            row.update(status="within_limits" if fits else "outside_limits",physical_length_mm=round(length,9),
                       path_object_ids=ids,route_track_count=n,route_layers=layers,via_transitions=vias,
                       via_barrel_length="not_evaluated")
        rows.append(row)
    matching={"status":"not_requested"}
    if "matching" in intent:
        cap=intent["matching"]["max_span_mm"]
        observed=max(lengths)-min(lengths) if len(lengths)==len(rows) else None
        matching=dict(status="not_evaluated" if observed is None else (
                      "within_limits" if observed<=cap+EPS_MM else "outside_limits"),
                      max_span_mm=cap,observed_span_mm=round(observed,9) if observed is not None else None)
    ok=all(row["status"]=="within_limits" for row in rows) and matching["status"] in {"not_requested","within_limits"}
    return dict(schema=REPORT,status="within_limits" if ok else "rejected",
                group=intent["group"],measure=MEASURE,basis=intent["basis"],members=rows,matching=matching,
                board_sha256=sha256(data).hexdigest(),
                intent_sha256=sha256(json.dumps(intent,sort_keys=True,allow_nan=False,ensure_ascii=False,
                                                  separators=(",",":")).encode()).hexdigest(),
                propagation_delay="not_evaluated",impedance="not_evaluated",return_reference_geometry="not_evaluated")


def inspect(input_path,intent):
    path=Path(input_path)
    if path.suffix.lower() != ".kicad_pcb":
        raise ValueError("timing acceptance requires native .kicad_pcb input")
    return inspect_native_bytes(path.read_bytes(),intent,origin=path)
