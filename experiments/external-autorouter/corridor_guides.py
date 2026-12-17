"""Bind reviewed existing corridor copper to one experimental Freerouting DSN."""
from __future__ import annotations

import argparse
from collections import Counter
from hashlib import sha256
import json
import math
from pathlib import Path

from shapely.ops import nearest_points

from kicad_scene import constraint_bundle, sexpr
from kicad_scene.routing import freerouting, power_reservation
from kicad_scene.routing.constraints import apply, validate as validate_constraints
from kicad_scene.routing.geometry import (
    audit, clearance, constraint_layer, copper, digest, shape, validate,
)
from kicad_scene.routing.intent import normalize_board_intent

SCHEMA = "pcb-scoped-corridor-guides/1"
REPORT = "pcb-scoped-corridor-preflight/1"


def hash_bytes(data):
    return sha256(data).hexdigest()


def unique_strings(values, label):
    if (not isinstance(values, list) or not values or any(
        not isinstance(v, str) or not v for v in values
    ) or len(set(values)) != len(values)):
        raise ValueError(f"{label} must be a nonempty list of unique strings")
    return set(values)


def wire_witnesses(dsn, mapping, tracks):
    """Confirm exact exporter projection per guide; do not rewrite DSN."""
    # The Specctra parser prologue contains an unescaped quote token, not
    # a KiCad string. The current exporter writes (wiring ...) last.
    start = dsn.rfind("\n (wiring ")
    if start < 0:
        raise ValueError("missing final DSN wiring section")
    wiring = sexpr.parse(dsn[start:dsn.rfind(")")].strip())
    nets = {name: token for token, name in mapping["nets"].items()}
    layers = {name: token for token, name in mapping["layers"].items()}
    wires = Counter()
    for row in sexpr.child_all(wiring, "wire"):
        path = sexpr.child(row, "path")
        if not path or len(path) != 7:
            raise ValueError("unexpected non-segment DSN wire")
        ends = tuple(sorted(tuple(int(v) for v in path[i:i + 2]) for i in (3, 5)))
        key = (sexpr.value(row, "net"), path[1], int(path[2]), ends)
        wires[key, sexpr.value(row, "type")] += 1
    result = []
    collapsed = set(mapping.get("collapsed_track_ids", ()))
    for track in tracks:
        key = freerouting._track_key(track)
        ends = tuple(sorted(tuple(map(int, point.split())) for point in key[3]))
        native_key = (nets[key[0]], layers[key[1]], key[2], ends)
        if (track["id"] in collapsed or ends[0] == ends[1] or
                wires[native_key, "protect"] != 1 or
                sum(v for (k, _), v in wires.items() if k == native_key) != 1):
            raise ValueError(f"guide does not have one unambiguous protected DSN wire: {track['id']}")
        result.append({"track_id": track["id"], "dsn_net": native_key[0],
                       "dsn_layer": native_key[1], "dsn_width_um": key[2],
                       "dsn_endpoints_um": ends, "type": "protect"})
    return result


def guide_preflight(board, policy, manifest):
    """Validate native guide ownership, scope and actual track clearance."""
    validate(board)
    if manifest.get("schema") != SCHEMA:
        raise ValueError("unsupported corridor guide manifest schema")
    scope = unique_strings(manifest.get("required_nets"), "required_nets")
    ids = unique_strings(manifest.get("guide_track_ids"), "guide_track_ids")
    if len(scope) < 2:
        raise ValueError("a coordinated corridor requires at least two nets")
    protected = set(policy.get("protected_nets", ()))
    if not protected or scope != set(board["nets"]) - protected:
        raise ValueError("all and only scoped signal nets must be unprotected")
    layer = manifest.get("layer")
    if layer not in (board["layers"][0], board["layers"][-1]):
        raise ValueError("experimental guide proof supports one outer signal layer")
    if set(policy.get("protected_layers", ())) != set(board["layers"]) - {layer}:
        raise ValueError("every other copper layer must be protected")
    minimum = manifest.get("minimum_clearance_mm")
    if type(minimum) not in (int, float) or not math.isfinite(minimum) or minimum <= 0:
        raise ValueError("an explicit positive clearance floor is required")
    index = {t["id"]: t for t in board["tracks"]}
    if ids - index.keys():
        raise ValueError("a guide track ID is not present in the prepared native board")
    guides = sorted((index[k] for k in ids), key=lambda t: t["id"])
    if {t["net"] for t in guides} != scope:
        raise ValueError("each scoped net must have guide copper and no protected guides are allowed")
    for net in sorted(scope):
        settings = policy["nets"][net]
        if set(settings["active_layers"]) != {layer} or settings["max_vias"] != 0:
            raise ValueError("only the selected layer and zero new vias are supported")
    rows = copper(board)[layer]
    guides_by_id = {r[0]: r[2] for r in rows if r[0] in ids and r[3] == "track"}
    keepouts = [shape(k["shape"]) for k in board["keepouts"] if layer in k["layers"]]
    rules = board["rules"]
    constraints = board.get("constraints") or {}
    edge = max(rules["edge_clearance_mm"], constraints.get("edge_clearance_mm") or 0.,
               (constraint_layer(board, layer) or {}).get("min_edge_clearance") or 0.)
    outline = shape(board["outline"]).buffer(-edge)
    reserved = power_reservation.resolve(board, policy)
    witnesses = []
    for t in guides:
        n, tid = t["net"], t["id"]
        if (t["layer"] != layer or "mid" in t or
                abs(t["width_mm"] - policy["nets"][n]["width_mm"]) > 1e-9):
            raise ValueError(f"invalid guide segment width, layer or kind: {tid}")
        g = guides_by_id[tid]
        if not outline.buffer(1e-9).covers(g) or any(g.intersects(k) for k in keepouts):
            raise ValueError(f"guide intersects board edge or a hard copper keepout: {tid}")
        options = []
        for other_id, other_net, other, kind, _ in rows:
            # Ordinary stored fills may be stale after editing a route seed.
            if kind == "region" or n == other_net:
                continue
            gap = max(minimum, clearance(board, n, other_net, layer))
            options.append((g.distance(other) - gap, other_id, other_net, other, gap))
        for zone, filled in reserved:
            if zone["layer"] == layer:
                gap = max(minimum, clearance(board, n, zone["net"], layer),
                          zone.get("connect_clearance", 0.))
                options.append((g.distance(filled) - gap, zone["id"], zone["net"], filled, gap))
        if not options:
            raise ValueError(f"guide has no measurable clearance witnesses: {tid}")
        slack, other_id, other_net, other, gap = min(options, key=lambda row: row[:2])
        if slack < -1e-9:
            raise ValueError(f"guide {tid} clearance to {other_id} is {gap + slack:.9f} mm, below {gap:.9f} mm")
        witnesses.append({"guide_id": tid, "net": n, "foreign_id": other_id,
                          "foreign_net": other_net, "clearance_mm": gap + slack,
                          "required_mm": gap, "slack_mm": slack,
                          "points_mm": [list(p.coords)[0] for p in nearest_points(g, other)]})
    topology = audit(board)["nets"]
    if any(topology[n]["terminals"] < 2 for n in scope):
        raise ValueError("every scoped net needs at least two physical terminals")
    components = {n: topology[n]["components"] for n in sorted(scope)}
    if all(v == 1 for v in components.values()):
        raise ValueError("all scoped nets are already connected")
    return guides, witnesses, components


def prepare(board_path, intent_path, guide_path):
    board_bytes = board_path.read_bytes()
    intent_bytes = intent_path.read_bytes()
    manifest = json.loads(guide_path.read_bytes())
    if manifest.get("snapshot_sha256") != hash_bytes(board_bytes):
        raise ValueError("stale prepared snapshot SHA-256")
    if manifest.get("intent_sha256") != hash_bytes(intent_bytes):
        raise ValueError("stale scoped intent SHA-256")
    raw, intent = json.loads(board_bytes), json.loads(intent_bytes)
    if intent.get("schema") != "pcb-route-board/1":
        raise ValueError("expected explicit board routing intent")
    _, bundle = constraint_bundle.load_context(board_path)
    validate_constraints(raw, bundle)
    board = apply(raw, bundle)
    if intent.get("baseline_digest") == digest(raw):
        intent["baseline_digest"] = digest(board)
    policy = normalize_board_intent(board, intent, bundle, board["constraints"])
    tracks, clearance_rows, open_components = guide_preflight(board, policy, manifest)
    dsn, mapping = freerouting.export_design(board, policy)
    proof = {"schema": REPORT, "snapshot_sha256": manifest["snapshot_sha256"],
             "intent_sha256": manifest["intent_sha256"], "prepared_board_digest": digest(board),
             "dsn_sha256": hash_bytes(dsn.encode()), "required_nets": sorted(open_components),
             "pre_route_components": open_components, "guides": tracks,
             "clearance_witnesses": clearance_rows, "protected_wires": wire_witnesses(dsn, mapping, tracks),
             "scope": "pre-route fixed guide evidence only; paired session and native refill/DRC/parity remain required"}
    return dsn, mapping, proof


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot", type=Path)
    p.add_argument("intent", type=Path)
    p.add_argument("manifest", type=Path)
    p.add_argument("--output-dir", type=Path, required=True,
                   help="must be a new directory; no existing artifacts are overwritten")
    a = p.parse_args(argv)
    try:
        if a.output_dir.exists():
            raise ValueError("the output directory must be new")
        dsn, mapping, proof = prepare(a.snapshot, a.intent, a.manifest)
        a.output_dir.mkdir()
        (a.output_dir / (mapping["name"] + ".dsn")).write_text(dsn, encoding="utf-8")
        (a.output_dir / "mapping.json").write_text(json.dumps(mapping, indent=2) + "\n")
        (a.output_dir / "guide-preflight.json").write_text(json.dumps(proof, indent=2) + "\n")
    except (ValueError, OSError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
