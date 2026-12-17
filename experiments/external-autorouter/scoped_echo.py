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


def import_scoped_echo(board, policy, mapping, control_ses, routed_ses):
    """Apply the delta from the matched control, letting strict import validate it.

    No control-only geometry can reach the returned board. The control and
    trial must echo every original representable track and via, and the trial
    may not change even one protected record at session resolution.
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
    if any(mapping["nets"][rec[0]] in protected for rec in delta):
        raise ValueError("route search added an unmatched protected item")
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
    return candidate, {"echo_items":sum(control.values()),
                       "routed_items":sum(routed.values()),"delta_items":sum(delta.values())}
