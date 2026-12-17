"""Experimental paired Specctra search with protected copper held immutable.

Run both SES exports from the same DSN with identical settings apart from
autorouting. Disable optimizer and fanout for both. A control is generated
by the local Freerouting process, not supplied by the routing agent.
This module emits a candidate only, never accepts an engineering milestone.
"""
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from kicad_scene.routing.freerouting import import_session, _track_key, _via_key
from kicad_scene.routing.geometry import audit
from kicad_scene.sexpr import child_all, parse_file


def _session_rows(path, name):
    root = parse_file(path)
    if root[:2] != ["session", name] or child_all(root, "base_design") != [["base_design", name]]:
        raise ValueError("wrong session design identity")
    tables = child_all(root, "routes")
    if len(tables) != 1 or child_all(tables[0], "resolution") != [["resolution", "um", "10"]]:
        raise ValueError("paired search requires exactly one session at the expected resolution")
    networks = child_all(tables[0], "network_out")
    if len(networks) != 1:
        raise ValueError("invalid session network table")
    def coordinates(values):
        result = tuple(Decimal(v) for v in values)
        if not all(v.is_finite() and abs(v) <= 100_000_000 for v in result):
            raise ValueError("invalid or excessive coordinate")
        return result
    records = Counter()
    nets_seen = set()
    for net in networks[0][1:]:
        if len(net) < 2 or net[0] != "net" or net[1] in nets_seen:
            raise ValueError("malformed or duplicate net")
        nets_seen.add(net[1])
        for item in net[2:]:
            if item[:1] == ["wire"]:
                paths = child_all(item, "path")
                if len(paths) != 1 or len(paths[0]) < 7 or len(paths[0]) % 2 == 0:
                    raise ValueError("unsupported path")
                p = paths[0]
                width, *flat = coordinates(p[2:])
                if width <= 0:
                    raise ValueError("invalid track width")
                points = list(zip(flat[::2], flat[1::2]))
                for a,b in zip(points,points[1:]):
                    if a != b:
                        records[(net[1], "wire", p[1], width, *sorted((a,b)))]+=1
            elif item[:1] == ["via"] and len(item) >= 4:
                records[(net[1], "via", item[1], *coordinates(item[2:4]))]+=1
            else:
                raise ValueError("unsupported session item")
    return records


def _mm(point):
    x, y = point
    return [float(x / 10000), -float(y / 10000)]


def _key(record, mapping):
    net, kind, layer_or_stack, *data = record
    name = mapping["nets"][net]
    if kind == "wire":
        width, a, b = data
        return _track_key(dict(net=name, layer=mapping["layers"][layer_or_stack],
                               width_mm=float(width/10000), a=_mm(a), b=_mm(b)))
    diameter, drill = mapping["vias"][layer_or_stack]
    return _via_key(dict(net=name,at=_mm(data),diameter_mm=diameter,drill_mm=drill))


def import_scoped_echo(board, policy, mapping, control_ses, routed_ses, *,
                       required_connected_nets=None):
    """Apply the delta from the matched control, letting strict import validate it.

    No control-only geometry can reach the returned board. The control and
    trial must echo every original representable track and via, and the trial
    may not change even one protected record at session resolution.

    Optionally return a candidate only when every explicitly listed signal
    net has all its pads connected in the independent physical audit. This
    gate is not native DRC or a proof of congestion. Protected members of
    the group must already be closed on the authoritative input.
    """
    control = _session_rows(control_ses, mapping["name"])
    routed = _session_rows(routed_ses, mapping["name"])
    if control - routed:
        raise ValueError("route search omitted or changed an echoed item")
    delta = routed - control
    if delta.keys() & control.keys() or any(count != 1 for count in delta.values()):
        raise ValueError("route search duplicated a session record")
    protected = set(policy.get("protected_nets", ()))
    if not protected:
        raise ValueError("explicit protected nets required for this experiment")
    for rec in control.keys() | routed.keys():
        _key(rec, mapping)  # Check every net, layer and via stack, even dropped ones.
    required = None
    if required_connected_nets is not None:
        if isinstance(required_connected_nets, str):
            raise ValueError("required connected nets must be a collection of net names")
        requested = tuple(required_connected_nets)
        if not requested or any(not isinstance(net, str) or not net for net in requested):
            raise ValueError("required connected nets must be a nonempty collection of net names")
        required = set(requested)
        pad_counts = Counter(pad.get("net") for pad in board["pads"])
        if (len(required) != len(requested) or not required <= set(board["nets"])
                or any(pad_counts[net] < 2 for net in required)):
            raise ValueError("required connected nets must be unique board nets with at least two pads")
    if any(mapping["nets"][rec[0]] in protected for rec in delta):
        raise ValueError("route search added an unmatched protected item")
    fixed_members = (required or set()) & protected
    if fixed_members:
        input_nets = audit(board)["nets"]
        fixed_open = sorted(n for n in fixed_members if input_nets.get(n, {}).get("components") != 1)
        if fixed_open:
            raise ValueError("required protected nets must be connected in the input: "
                             + ", ".join(fixed_open))
    dropped = set(mapping.get("collapsed_track_ids", ()))
    required_t = {_track_key(t) for t in board["tracks"] if t["id"] not in dropped}
    required_v = {_via_key(v) for v in board["vias"]}
    retained = [rec for rec in control if _key(rec,mapping) in
                (required_t if rec[1]=="wire" else required_v)]
    rows = {}
    for rec in retained + list(delta):
        net, kind, layer_or_stack, *data = rec
        bucket = rows.setdefault(net, [])
        if kind == "wire":
            w, a, b = data
            bucket.append(f"(wire (path {json.dumps(layer_or_stack)} {w} {a[0]} {a[1]} {b[0]} {b[1]}))")
        else:
            x,y=data
            bucket.append(f"(via {json.dumps(layer_or_stack)} {x} {y})")
    body = " ".join(f"(net {json.dumps(net)} {' '.join(items)})" for net,items in rows.items())
    name = json.dumps(mapping["name"])
    with TemporaryDirectory(prefix="kicad-scene-echo-") as tmp:
        path = Path(tmp)/"scoped.ses"
        path.write_text(f"(session {name} (base_design {name}) (routes (resolution um 10) (network_out {body})))",
                        encoding="utf-8")
        candidate = import_session(board, policy, mapping, path)
    report = {"echo_items":sum(control.values()),
              "routed_items":sum(routed.values()), "delta_items":sum(delta.values())}
    if required is not None:
        nets = audit(candidate)["nets"]
        open_nets = sorted(n for n in required if nets.get(n, {}).get("components") != 1)
        if open_nets:
            connected = sorted(required.difference(open_nets))
            raise ValueError(f"incomplete required routing group: open {', '.join(open_nets)}; "
                             f"connected {', '.join(connected) or '(none)'}")
        report["required_connected_nets"] = sorted(required)
    return candidate, report
