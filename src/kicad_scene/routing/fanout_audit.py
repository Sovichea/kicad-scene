"""Verify a simultaneous, explicit escape witness, not a router attempt log.

Temporary copper is merged into a disposable copy. The original board is
never edited. The existing geometry audit supplies fabrication, layer,
keepout, drill and clearance checks; actual fill is independently inspected.
"""
from __future__ import annotations

import argparse
import copy
import json
import math
from collections import Counter, defaultdict, deque
from hashlib import sha256
from pathlib import Path

from shapely.geometry import Point, LineString
from shapely.strtree import STRtree
from shapely.ops import unary_union

from .geometry import audit, clearance, constraint_layer, copper, digest, holes, positive, region_definition, shape, validate, xy
from .checkpoint import checkpoint_state, render_review
from ..track_geometry import track_length

SCHEMA = "pcb-fanout-plan/1"
REPORT = "pcb-fanout-audit/1"
TOL = 1e-6


def dense_parts(board):
    """Conservative automatic floor; explicit plan scope may only add parts."""
    by_part = defaultdict(list)
    for pad in board["pads"]:
        by_part[pad["part"]].append(pad)
    return {part for part, pads in by_part.items()
            if len(pads) >= 12 or (len(pads) >= 3 and any(
                0 < math.dist(a["at"], b["at"]) <= .8
                for i, a in enumerate(pads) for b in pads[i+1:]))}


def no_connect(pad, counts):
    net = pad["net"]
    return net is None or (counts[net] == 1 and (
        str(pad.get("pintype", "")).lower() in ("no_connect", "unconnected")
        or net.lower().startswith("unconnected-")))


def placement_key(board):
    # Native source hashes change on routing; physical inventory and effective
    # constraints must not. The full board digest additionally binds all copper.
    from ..milestones import placement_digest
    return placement_digest(board)


def load_board(path, *, authoritative=False):
    path = Path(path)
    if path.suffix.lower() == ".json":
        board = validate(json.loads(path.read_text(encoding="utf-8")))
        if authoritative and board.get("native_source"):
            raise ValueError("use the authoritative native PCB/project, not an old native projection")
        return board
    from .native_input import prepare_native
    return prepare_native(path, preserve_fill=True)


def template(board):
    """Inventory directly from geometry; unresolved required rows never pass."""
    validate(board)
    counts = Counter(p["net"] for p in board["pads"])
    scope = dense_parts(board)
    return {"schema": SCHEMA, "placement_digest": placement_key(board),
            "additional_dense_parts": [], "critical_nets": [], "critical_scope_reason": "",
            "protected_layers": [], "tracks": [], "vias": [], "regions": [],
            "pads": [{"pad": p["id"], "part": p["part"], "net": p["net"],
                      "strategy": ("no-connect" if no_connect(p, counts) else
                                   "unresolved" if p["part"] in scope else "not-required"),
                      "items": [], "destination": None}
                     for p in sorted(board["pads"], key=lambda p: p["id"])]}


def existing_plan(board):
    """Draft evidence from physical connectivity, never synthesize approval.

    Search actual copper including intermediate same-net pads. The normal
    verifier must still independently confirm the explicit witness and DRC.
    Missing escapes remain unresolved; no corridor is invented from a via.
    """
    plan = template(board)
    pads = {p["id"]: p for p in board["pads"]}
    parts = {p["id"]: p for p in board["parts"]}
    regions = {r["id"]: r for r in board["regions"]}
    by_net = defaultdict(list)
    for layer, objects in copper(board, actual=True).items():
        for identifier, net, geom, kind, bridge in objects:
            if net is not None:
                by_net[net].append((layer, identifier, geom, kind, bridge))
    pending = defaultdict(list)
    for row in plan["pads"]:
        if row["strategy"] == "unresolved":
            pending[row["net"]].append(row)
    for net, rows in pending.items():
        nodes = by_net[net]
        index = defaultdict(list)
        tree = STRtree([n[2] for n in nodes])
        for i, (_, identifier, _, _, _) in enumerate(nodes):
            index[identifier].append(i)
        adjacency = defaultdict(set)
        for i, (layer, identifier, geom, _, bridge) in enumerate(nodes):
            neighbors = {int(j) for j in tree.query(geom.buffer(TOL))}
            if bridge is not None:
                neighbors.update(index[bridge])
            for j in neighbors - {i}:
                other_layer, _, other, _, other_bridge = nodes[j]
                if ((bridge is not None and bridge == other_bridge)
                        or (layer == other_layer and geom.distance(other) < TOL)):
                    adjacency[i].add(j)
        for row in rows:
            envelope = shape(parts[row["part"]]["envelope"])
            starts = index[row["pad"]]
            seen = set(starts)
            queue = deque((i, []) for i in starts)
            while queue:
                i, path = queue.popleft()
                layer, identifier, geom, kind, _ = nodes[i]
                destination = None
                if kind == "pad" and pads[identifier]["part"] != row["part"]:
                    destination = {"kind": "pad", "id": identifier, "layer": layer}
                elif kind == "region":
                    region = identifier.split(":fill:", 1)[0]
                    if (regions[region].get("fill_status") != "provisional"
                            and geom.difference(envelope).area > TOL):
                        destination = {"kind": "plane", "id": region, "layer": layer}
                    else:
                        # The verifier only admits an explicit region endpoint.
                        continue
                if destination:
                    row.update(strategy="existing-" + destination["kind"],
                               items=list(dict.fromkeys(x for x in path if x != identifier
                                                       and x != row["pad"])), destination=destination)
                    break
                for j in sorted(adjacency[i] - seen):
                    seen.add(j)
                    _, other, _, other_kind, _ = nodes[j]
                    queue.append((j, path + ([other] if other_kind != "region" else [])))
    return plan


def _merge(board, plan):
    candidate = copy.deepcopy(board)
    reserved = set()
    existing = {r["id"]: r for kind in ("pads", "tracks", "vias", "regions")
                for r in board[kind]}
    for kind in ("tracks", "vias", "regions"):
        for row in plan.get(kind, []):
            identifier = row["id"]
            if identifier in reserved:
                raise ValueError("duplicate reserved geometry: " + identifier)
            reserved.add(identifier)
            if identifier in existing:
                same = (region_definition(row) == region_definition(existing[identifier])
                        if kind == "regions" else row == existing[identifier])
                if not same or not any(r["id"] == identifier for r in board[kind]):
                    raise ValueError("reserved identity changed: " + identifier)
            else:
                candidate[kind].append(copy.deepcopy(row))
    validate(candidate)
    return candidate, reserved


def _refill_policy(board, candidate, plan):
    """Only named zones may be hypothetically refilled, with real plane witnesses.

    No source zone is edited. Protect explicit copper windows plus every
    existing connected pad partition. Native final fill remains authoritative.
    """
    ids = plan.get("refill_regions", [])
    windows = plan.get("reference_windows", [])
    regions = {r["id"]: r for r in candidate["regions"]}
    if (not isinstance(ids, list) or not all(isinstance(i, str) for i in ids)
            or len(set(ids)) != len(ids) or not set(ids) <= regions.keys()
            or not isinstance(windows, list)):
        raise ValueError("invalid fanout refill policy")
    seen, protected = set(), set()
    for w in windows:
        if (not isinstance(w, dict) or set(w) != {"id", "region", "shape"}
                or not isinstance(w["id"], str) or not w["id"].strip()
                or w["id"] in seen or w["region"] not in regions):
            raise ValueError("invalid reference window")
        region = regions[w["region"]]
        if not shape(region["shape"]).covers(shape(w["shape"])):
            raise ValueError("reference window outside zone outline")
        seen.add(w["id"])
        protected.add(w["region"])
    if not set(ids) <= protected or any(regions[i].get("fill_status") not in
            ("stored", "generated", "unfilled") or regions[i].get("reserve_outline") for i in ids):
        raise ValueError("refill requires a refillable zone and explicit protected reference window")
    return set(ids), windows


def via_transit_policy(board, plan):
    """Require named plane regions and protected windows on every crossed layer.

    Only plan-reserved through-vias may use this permission. It does not
    allow trace routing on protected layers or waive actual fill verification.
    """
    policy = plan.get("via_transit")
    if policy is None:
        return set()
    protected = set(plan.get("protected_layers", []))
    if (not isinstance(policy, dict) or set(policy) != {"layers", "reason"}
            or not isinstance(policy["layers"], list) or not protected
            or len(set(policy["layers"])) != len(policy["layers"])
            or set(policy["layers"]) != protected
            or not protected <= set(board["layers"])
            or not isinstance(policy["reason"], str) or not policy["reason"].strip()):
        raise ValueError("via transit must explicitly cover every protected layer with an engineering reason")
    ids, _ = _refill_policy(board, board, plan)
    for layer in protected:
        zones = {r["id"] for r in board["regions"] if r["layer"] == layer}
        if not zones or not zones <= ids:
            raise ValueError("protected via transit requires named refillable regions and reference windows on every protected layer")
    return ids


def via_transit_findings(board, plan, vias):
    protected = set(plan.get("protected_layers", []))
    ids = via_transit_policy(board, plan)
    regions = {r["id"]: r for r in board["regions"]}
    for v in vias:
        if not protected.intersection(v["layers"]):
            continue
        if not ids:
            yield ["protected-via-transit", v["id"], "missing explicit transit policy"]
            continue
        drill = Point(v["at"]).buffer(v["drill_mm"]/2, quad_segs=32)
        for w in plan.get("reference_windows", []):
            r = regions[w["region"]]
            if r["layer"] not in v["layers"]:
                continue
            g = shape(w["shape"])
            if drill.intersects(g):
                yield ["protected-via-transit", v["id"], w["id"], "drill in reference window"]
            if v["net"] != r["net"]:
                gap = max(clearance(board, v["net"], r["net"], r["layer"]), r.get("connect_clearance", 0))
                land = Point(v["at"]).buffer(v["diameter_mm"]/2, quad_segs=32)
                if land.distance(g) < gap-TOL or land.intersects(g):
                    yield ["protected-via-transit", v["id"], w["id"], "antipad in reference window"]


def _refill(candidate, ids):
    for r in candidate["regions"]:
        if r["id"] in ids:
            for key in ("fills", "fill_algorithm", "fill_fingerprint"):
                r.pop(key, None)
            r["fill_status"] = "unfilled"


def _window_findings(board, windows, copper_by_layer):
    regions = {r["id"]: r for r in board["regions"]}
    for w in windows:
        r = regions[w["region"]]
        if r.get("fill_status") == "provisional":
            yield ["reference-window", w["id"], "provisional copper"]
            continue
        g = unary_union([g for i, n, g, kind, _ in copper_by_layer[r["layer"]]
                         if kind == "region" and (i == r["id"] or i.startswith(r["id"] + ":fill:"))])
        if not g.buffer(TOL).covers(shape(w["shape"])):
            yield ["reference-window", w["id"], "missing actual copper"]


def _lost_partitions(before, after):
    for net, entry in before["nets"].items():
        groups = [set(g) for g in after["nets"][net]["groups"]]
        if any(not any(set(old) <= new for new in groups) for old in entry["groups"]):
            yield ["lost-existing-connection", net]


def _reachable(nodes, start):
    seen = {start}
    queue = [start]
    while queue:
        i = queue.pop()
        layer, identifier, geom, kind, bridge = nodes[i]
        for j, (other_layer, other_id, other, _, other_bridge) in enumerate(nodes):
            if j not in seen and ((bridge is not None and bridge == other_bridge)
                    or (layer == other_layer and geom.distance(other) < TOL)):
                seen.add(j)
                queue.append(j)
    return seen


def reservation_id(board, identifier):
    # Native board additions use valid deterministic UUIDs, not internal labels.
    if board.get("native_source"):
        from ..pcb_export import _uuid
        return _uuid(identifier)
    return identifier


def _exit_options(board, combined, pad, track, point, local_clearances, refill_ids=()):
    """Construct short, forward, trace-width exits; no courtyard collision test.

    The actual continuation is reserved as temporary copper, jointly checked
    with other exits. This proves local access, not whole-board route capacity.
    """
    layer, net, width = track["layer"], track["net"], track["width_mm"]
    at = (point.x, point.y)
    tail = track["b"] if point.distance(Point(track["a"])) < TOL else track["a"]
    dx, dy = at[0] - tail[0], at[1] - tail[1]
    length = max(1.0, 4 * (width + clearance(board, net, None, layer)))
    constraints = board.get("constraints") or {}
    edge = max(board["rules"]["edge_clearance_mm"], constraints.get("edge_clearance_mm") or 0,
               (constraint_layer(board, layer) or {}).get("min_edge_clearance") or 0)
    outline = shape(board["outline"]).buffer(-edge)
    obstacles = [(n, g, local_clearances.get(i, 0)) for i, n, g, kind, _ in combined[layer]
                 if n != net and not (kind == "region" and any(
                     i == r or i.startswith(r + ":fill:") for r in refill_ids))]
    keepouts = [shape(k["shape"]) for k in board["keepouts"] if layer in k["layers"]]
    # Existing holes on unrelated or unplated pads cannot be crossed.
    via_nets = {v["id"]: v["net"] for v in board["vias"]}
    pad_nets = {p["id"]: p["net"] if p["plated"] else None for p in board["pads"]}
    drill_obstacles = [g for i, g, _ in holes(board) if via_nets.get(i, pad_nets.get(i)) != net]
    hole_gap = max(board["rules"]["hole_clearance_mm"], constraints.get("hole_clearance_mm") or 0)
    directions = [(math.cos(i * math.pi/4), math.sin(i * math.pi/4)) for i in range(8)]
    directions.sort(key=lambda d: -(dx*d[0]+dy*d[1]))
    for ux, uy in directions:
        if dx*ux+dy*uy < -TOL:
            continue
        end = [round(at[0]+length*ux, 6), round(at[1]+length*uy, 6)]
        g = LineString([at, end]).buffer(width/2, quad_segs=32)
        if not outline.buffer(TOL).covers(g) or any(g.intersects(k) for k in keepouts):
            continue
        if any(g.distance(o) < max(clearance(board, net, n, layer), c)-TOL or g.intersects(o)
               for n, o, c in obstacles):
            continue
        if any(g.distance(h) < hole_gap-TOL or g.intersects(h) for h in drill_obstacles):
            continue
        yield {"id": reservation_id(board, "fanout-exit:" + pad["id"]), "net": net, "layer": layer,
               "a": list(at), "b": end, "width_mm": width}, g


def _joint_exits(board, choices):
    """Bounded deterministic backtracking. Exhaustion is a failure, not a pass."""
    ordered = sorted(choices, key=lambda p: (len(choices[p]), p))
    selected = {}
    budget = 4096
    def search(index):
        nonlocal budget
        if index == len(ordered):
            return True
        pad = ordered[index]
        for row, geom in choices[pad]:
            budget -= 1
            if budget < 0:
                return False
            if any(other["layer"] == row["layer"] and other["net"] != row["net"]
                   and (geom.intersects(g) or geom.distance(g) <
                        clearance(board, row["net"], other["net"], row["layer"])-TOL)
                   for other, g in selected.values()):
                continue
            selected[pad] = (row, geom)
            if search(index+1):
                return True
            selected.pop(pad)
        return False
    return {p: row for p, (row, _) in selected.items()} if search(0) else None


def approved_exceptions(board, plan):
    """Resolve narrow, revision-bound attestations; never infer approval.

    Mechanical records waive only an exact courtyard pair. Thermal-via
    records name both the physical pad and the digest of each exact via.
    These attestations do not waive shorts, copper clearance or drill spacing.
    """
    mechanical = plan.get("mechanical_exceptions", [])
    if not isinstance(mechanical, list):
        raise ValueError("invalid mechanical exceptions")
    parts = {p["id"]: p for p in board["parts"]}
    pairs = set()
    for item in mechanical:
        if (not isinstance(item, dict) or set(item) != {"parts", "placement_digest", "approval", "reason"}
                or not isinstance(item["parts"], list) or len(item["parts"]) != 2
                or not all(isinstance(x, str) and x in parts for x in item["parts"])
                or len(set(item["parts"])) != 2 or item["placement_digest"] != placement_key(board)
                or not all(isinstance(item[k], str) and item[k].strip() for k in ("approval", "reason"))):
            raise ValueError("mechanical exception requires exact placement, pair and recorded approval")
        pair = tuple(sorted(item["parts"]))
        if pair in pairs:
            raise ValueError("duplicate mechanical exception")
        pairs.add(pair)
    authorizations = plan.get("via_in_pad", {})
    pads = {p["id"]: p for p in board["pads"]}
    if not isinstance(authorizations, dict) or not set(authorizations) <= pads.keys():
        raise ValueError("invalid via-in-pad authorizations")
    for identifier, entry in authorizations.items():
        if (not isinstance(entry, dict) or set(entry) != {"approval", "reason", "pad_digest", "vias"}
                or entry["pad_digest"] != digest(pads[identifier])
                or not all(isinstance(entry[k], str) and entry[k].strip() for k in ("approval", "reason"))
                or not isinstance(entry["vias"], dict) or not entry["vias"]
                or not all(isinstance(i, str) and i and isinstance(h, str) and len(h) == 64
                           and all(c in "0123456789abcdef" for c in h) for i, h in entry["vias"].items())):
            raise ValueError("via-in-pad requires exact pad/via digests and recorded process authorization")
    return pairs, authorizations


def _approved_via(via, pad, authorizations):
    return (via is not None and pad is not None and via["net"] == pad["net"]
            and authorizations.get(pad["id"], {}).get("vias", {}).get(via["id"]) == digest(via))


def geometry_findings(board, plan, checked, *, approval_board=None):
    pairs, authorizations = approved_exceptions(approval_board if approval_board is not None else board, plan)
    pads = {p["id"]: p for p in board["pads"]}
    vias = {v["id"]: v for v in board["vias"]}
    for key in ("findings", "baseline_pad_findings", "fixed_overlap"):
        for finding in checked[key]:
            if finding[0] == "placement" and tuple(finding[1:]) in pairs:
                continue
            if (finding[0] == "via_smd_drill_clearance"
                    and _approved_via(vias.get(finding[1]), pads.get(finding[2]), authorizations)):
                continue
            yield finding


def pad_requirements(board, plan):
    """Explicit critical launch topology, bound to physical pad identities.

    A corridor is not proof of a crystal, matching-network or switch-node
    connection. A contracted pad must reach one of the named external lands
    on the declared layers within the track-length and via-count budget.
    These bounds are geometry constraints, not SI/PI sign-off.
    """
    specs = plan.get("pad_requirements", {})
    pads = {p["id"]: p for p in board["pads"]}
    dense = dense_parts(board) | set(plan.get("additional_dense_parts", []))
    counts = Counter(p["net"] for p in pads.values())
    if not isinstance(specs, dict) or not set(specs) <= pads.keys():
        raise ValueError("invalid critical pad requirements")
    for identifier, spec in specs.items():
        pad = pads[identifier]
        if (not isinstance(spec, dict) or set(spec) != {"destination_pads", "allowed_layers", "max_length_mm", "max_vias", "reason"}
                or pad["part"] not in dense or no_connect(pad, counts)
                or pad["net"] not in plan.get("critical_nets", [])
                or not isinstance(spec["reason"], str) or not spec["reason"].strip()):
            raise ValueError("critical pad requirement requires dense critical pad and engineering reason")
        targets, layers = spec["destination_pads"], spec["allowed_layers"]
        if (not isinstance(targets, list) or not targets or not all(isinstance(t, str) for t in targets)
                or len(set(targets)) != len(targets) or not set(targets) <= pads.keys()
                or any(pads[t]["net"] != pad["net"] or pads[t]["part"] == pad["part"] for t in targets)
                or not isinstance(layers, list) or not layers or not all(isinstance(l, str) for l in layers)
                or len(set(layers)) != len(layers) or not set(layers) <= set(board["layers"])
                or not set(layers) & set(pad["layers"])
                or any(not set(layers) & set(pads[t]["layers"]) for t in targets)
                or type(spec["max_vias"]) is not int or spec["max_vias"] < 0):
            raise ValueError("invalid critical pad targets, layers or via budget")
        positive(spec["max_length_mm"])
    return specs


def pad_requirement_matches(spec, destination, tracks, vias):
    """Conservative total named track length, not shortest path or RF delay."""
    return (destination.get("kind") == "pad"
            and destination.get("id") in spec["destination_pads"]
            and destination.get("layer") in spec["allowed_layers"]
            and all(t["layer"] in spec["allowed_layers"] for t in tracks)
            and len(vias) <= spec["max_vias"]
            and sum(track_length(t) for t in tracks) <= spec["max_length_mm"] + TOL)


def verify(board, plan):
    validate(board)
    if plan.get("schema") != SCHEMA:
        raise ValueError("unsupported fanout plan schema")
    if plan.get("placement_digest") not in (None, placement_key(board)):
        raise ValueError("stale fanout plan placement or constraints")
    if (board.get("constraints") or {}).get("unsupported"):
        raise ValueError("unsupported fabrication constraints")
    contracted = pad_requirements(board, plan)
    pads = {p["id"]: p for p in board["pads"]}
    parts = {p["id"]: p for p in board["parts"]}
    scope = dense_parts(board) | set(plan.get("additional_dense_parts", []))
    if not scope <= parts.keys():
        raise ValueError("unknown dense component")
    counts = Counter(p["net"] for p in pads.values())
    required = {i for i, p in pads.items()
                if p["part"] in scope and not no_connect(p, counts)}
    rows = plan["pads"]
    if not isinstance(rows, list):
        raise ValueError("fanout pads must be a list")
    by_pad = {}
    issues = []
    for row in rows:
        identifier = row["pad"]
        if identifier in by_pad or identifier not in pads:
            issues.append(["inventory", identifier])
        else:
            by_pad[identifier] = row
    candidate, reserved = _merge(board, plan)
    # Use strict checks for the disposable witness even for older authored
    # geometry contracts that did not enable strict pad/drill checks.
    candidate["rules"]["strict_pad_checks"] = True
    refill_ids, windows = _refill_policy(board, candidate, plan)
    issues.extend(via_transit_findings(candidate, plan, plan.get("vias", [])))
    changed = any(candidate[k] != board[k] for k in ("tracks", "vias", "regions"))
    if changed:
        _refill(candidate, refill_ids)
    for region in candidate["regions"]:
        if region.get("fill_status") in ("stored", "generated") and "fills" not in region:
            raise ValueError("filled region missing actual copper: " + region["id"])
    actual = copper(board, actual=True)
    combined = copper(candidate, actual=True)
    geometry = audit(candidate)
    before = audit(board)
    issues.extend(_lost_partitions(before, geometry))
    issues.extend(_window_findings(candidate, windows, combined))
    actual_regions = {r["id"] for r in board["regions"] if r.get("fill_status") in ("stored", "generated")}
    issues.extend(_window_findings(board, [w for w in windows if w["region"] in actual_regions], actual))
    _, authorizations = approved_exceptions(board, plan)
    via_nets = {v["id"]: v["net"] for v in candidate["vias"]}
    issues.extend(["geometry", *f] for f in geometry_findings(candidate, plan, geometry, approval_board=board))
    # Refill must not hide a reservation conflict with already occupied copper.
    # A planned region is checked by the combined, actual-fill audit.
    for layer, items in combined.items():
        for identifier, net, g, kind, _ in items:
            if identifier not in reserved or kind not in ("track", "via"):
                continue
            for other, other_net, obstacle, other_kind, _ in actual[layer]:
                if (other_kind == "region" and changed and any(other == i or other.startswith(i + ":fill:") for i in refill_ids)):
                    continue
                if identifier == other or (net is not None and net == other_net):
                    continue
                distance = g.distance(obstacle)
                minimum = max(clearance(candidate, net, other_net, layer),
                              pads.get(other, {}).get("clearance_mm") or 0)
                if distance < TOL or distance < minimum - TOL:
                    issues.append(["occupied-copper", layer, identifier, other])
    # Check local pad clearance overrides against all actual/proposed copper.
    for layer, items in combined.items():
        for identifier, net, g, kind, _ in items:
            if kind != "pad" or not pads[identifier].get("clearance_mm"):
                continue
            for other, other_net, obstacle, _, _ in items:
                if other == identifier or (net is not None and net == other_net):
                    continue
                if g.distance(obstacle) < pads[identifier]["clearance_mm"] - TOL:
                    issues.append(["local-pad-clearance", layer, identifier, other])
    # Annuli and drills are checked on physical solderable lands, independent
    # of net equality. Authorization must explicitly name the physical land.
    vias = candidate["vias"]
    lands = [p for p in pads.values() if not p["drill_mm"]]
    land_shapes = [shape(p["shape"]) for p in lands]
    land_index = STRtree(land_shapes)
    for i, via in enumerate(vias):
        annulus = Point(via["at"]).buffer(via["diameter_mm"]/2, quad_segs=32)
        for j in land_index.query(annulus, predicate="intersects"):
            pad = lands[int(j)]
            if not set(pad["layers"]) & set(via["layers"]):
                continue
            if not _approved_via(via, pad, authorizations):
                issues.append(["unauthorized-via-in-pad", via["id"], pad["id"]])
        for other in vias[i+1:]:
            if math.dist(via["at"], other["at"]) <= (via["drill_mm"] + other["drill_mm"])/2:
                issues.append(["via-reservation", via["id"], other["id"]])
    inventory = {r["id"]: r for kind in ("tracks", "vias", "pads") for r in candidate[kind]}
    track_ids = {t["id"] for t in candidate["tracks"]}
    constraints = board.get("constraints") or {}
    minima = constraints.get("net_min_track_width_mm", {})
    electrical = plan.get("net_requirements", {})
    if not isinstance(electrical, dict) or not set(electrical) <= set(board["nets"]):
        raise ValueError("invalid fanout net requirements")
    for n, spec in electrical.items():
        if not isinstance(spec, dict) or set(spec)-{"min_track_width_mm", "allowed_layers", "min_via_diameter_mm", "min_via_drill_mm", "allow_vias"}:
            raise ValueError("unsupported fanout net requirement")
        if "allow_vias" in spec and type(spec["allow_vias"]) is not bool:
            raise ValueError("invalid fanout net via policy")
        for k in ("min_track_width_mm", "min_via_diameter_mm", "min_via_drill_mm"):
            if k in spec:
                positive(spec[k])
        if "allowed_layers" in spec and (not spec["allowed_layers"] or
                not set(spec["allowed_layers"]) <= set(board["layers"])):
            raise ValueError("invalid fanout net layer policy")
    shared = plan.get("shared_escape_nets", {})
    if (not isinstance(shared, dict) or not set(shared) <= set(board["nets"])
            or any(not isinstance(reason, str) or not reason.strip()
                   or not electrical.get(net, {}).get("min_track_width_mm") for net, reason in shared.items())):
        raise ValueError("shared escapes require explicit net scope, trunk width and engineering reason")
    from .neckdown import allowed as allowed_neckdowns
    narrow_ids, neckdown_issues = allowed_neckdowns(board, candidate, plan)
    issues.extend(neckdown_issues)
    for kind in ("tracks", "vias"):
        for item in candidate[kind]:
            spec = electrical.get(item["net"], {})
            if kind == "tracks":
                if (item["width_mm"] < max(minima.get(item["net"], 0),
                                           (0 if item["id"] in narrow_ids else spec.get("min_track_width_mm", 0)))-TOL or
                        item["layer"] not in spec.get("allowed_layers", board["layers"])):
                    issues.append(["net-constraint", item["id"]])
            elif (not spec.get("allow_vias", True) or
                  item["diameter_mm"] < spec.get("min_via_diameter_mm", 0)-TOL or
                  item["drill_mm"] < spec.get("min_via_drill_mm", 0)-TOL):
                issues.append(["net-constraint", item["id"]])
    local_clearances = {p["id"]: p.get("clearance_mm") or 0 for p in pads.values()}
    choices = {}
    results = []
    for identifier, pad in sorted(pads.items()):
        row = by_pad.get(identifier)
        result = {"pad": identifier, "part": pad["part"], "pin": pad["pin"],
                  "net": pad["net"], "required": identifier in required,
                  "status": "failed"}
        results.append(result)
        if row is None:
            issues.append(["inventory", identifier])
            continue
        if row.get("part") != pad["part"] or "net" not in row or row["net"] != pad["net"]:
            issues.append(["inventory", identifier])
            continue
        strategy = row.get("strategy")
        items = row.get("items", [])
        destination = row.get("destination")
        result.update(strategy=strategy, items=items, destination=destination)
        if no_connect(pad, counts):
            if strategy == "no-connect" and not items and destination is None:
                result["status"] = "pass"
            else:
                issues.append(["inventory", identifier])
            continue
        if identifier not in required and strategy == "not-required" and not items and destination is None:
            result["status"] = "pass"
            continue
        if (not isinstance(strategy, str) or not strategy.strip()
                or strategy in ("no-connect", "not-required")
                or not isinstance(items, list) or len(set(items)) != len(items)
                or any(i not in inventory or inventory[i]["net"] != pad["net"] for i in items)
                or not isinstance(destination, dict)):
            issues.append(["destination", identifier])
            continue
        net = pad["net"]
        dest_id, kind, layer = (destination.get(k) for k in ("id", "kind", "layer"))
        if layer not in board["layers"]:
            issues.append(["destination", identifier])
            continue
        spec = contracted.get(identifier)
        if spec is not None:
            if not pad_requirement_matches(spec, destination,
                    [inventory[i] for i in items if i in track_ids],
                    [inventory[i] for i in items if i in via_nets]):
                issues.append(["destination", identifier, "critical pad topology or path budget"])
                continue
        # The path may use the source pad, named tracks/vias/intermediate
        # physical pads and an explicit endpoint. Unrelated same-net copper cannot magically join
        # disconnected witness segments.
        nodes = []
        targets = set()
        for l in board["layers"]:
            if spec is not None and l not in spec["allowed_layers"]:
                continue
            for item, n, geom, item_kind, bridge in combined[l]:
                if n != net:
                    continue
                target = False
                if l == layer:
                    if (kind == "pad" and item_kind == "pad" and item == dest_id
                            and pads[item]["part"] != pad["part"]):
                        target = True
                    elif kind == "plane" and item_kind == "region" and (
                            item == dest_id or item.startswith(str(dest_id) + ":fill:")):
                        # A tiny isolated island is not an accessible plane.
                        target = (any(r["id"] == dest_id and r.get("fill_status") != "provisional"
                                      for r in candidate["regions"]) and
                                  geom.difference(shape(parts[pad["part"]]["envelope"])).area > TOL)
                    elif kind == "corridor" and item_kind == "track" and item == dest_id and item in items:
                        point = Point(xy(destination["at"]))
                        track = inventory[item]
                        width = track["width_mm"]
                        endpoint = any(point.distance(Point(track[k])) < TOL for k in ("a", "b"))
                        # An explicit continuation must reach beyond the
                        # package's local escape area and beyond a via land.
                        margin = clearance(candidate, net, None, layer)
                        target = (endpoint and width >= electrical.get(net, {}).get("min_track_width_mm", 0)-TOL and
                                  geom.covers(point) and
                                  point.distance(shape(parts[pad["part"]]["envelope"])) >= width/2 + margin - TOL
                                  and all(point.distance(Point(v["at"])) >= v["diameter_mm"]/2 + width/2 - TOL
                                          for v in vias if layer in v["layers"]))
                if item == identifier or item in items or target:
                    if target:
                        targets.add(len(nodes))
                    nodes.append((l, item, geom, item_kind, bridge))
        starts = [i for i, node in enumerate(nodes) if node[1] == identifier]
        reached = _reachable(nodes, starts[0]) if starts else set()
        if not targets & reached or any(not any(nodes[j][1] == item for j in reached) for item in items):
            issues.append(["destination", identifier])
            continue
        if kind == "corridor":
            exit_choices = list(_exit_options(candidate, combined, pad, inventory[dest_id],
                                             Point(xy(destination["at"])), local_clearances, refill_ids))
            if "onward_at" in destination:
                endpoint = Point(xy(destination["onward_at"]))
                exit_choices = [(r, g) for r, g in exit_choices
                                if endpoint.distance(Point(r["b"])) < TOL]
            # A previously materialized continuation must match the exact
            # generated path, not merely reuse its identifier or net.
            exit_choices = [(r, g) for r, g in exit_choices
                            if r["id"] not in inventory or inventory[r["id"]] == r]
            if not exit_choices:
                issues.append(["destination", identifier, "no legal onward exit"])
                continue
            choices[identifier] = exit_choices
        result["status"] = "pass"
        result["geometry"] = [inventory[i] for i in items]
        if spec is not None:
            result["critical_pad_evidence"] = {"requirement": spec,
                "named_track_length_mm": sum(track_length(inventory[i]) for i in items if i in track_ids),
                "named_via_count": sum(i in via_nets for i in items)}
        result["clearance_mm"] = {l: clearance(candidate, net, None, l) for l in board["layers"]}
    exits = _joint_exits(candidate, choices)
    if exits is None:
        for result in results:
            if result["pad"] in choices:
                result["status"] = "failed"
                issues.append(["destination", result["pad"], "no simultaneous onward exit allocation"])
    else:
        for result in results:
            if result["pad"] in exits:
                row = exits[result["pad"]]
                if row["id"] not in inventory:
                    candidate["tracks"].append(row)
                reserved.add(row["id"])
                result["onward_reservation"] = row
        # Recheck the actual combined witness with all new temporary tracks.
        # Reuse the original audit when no temporary exits were added.
        if exits:
            _refill(candidate, refill_ids)
            geometry = audit(candidate)
            issues.extend(_lost_partitions(before, geometry))
            issues.extend(_window_findings(candidate, windows, copper(candidate, actual=True)))
        issues.extend(["geometry", *f] for f in geometry_findings(candidate, plan, geometry, approval_board=board))
    # Unclaimed geometry can model anticipated critical routing; it remains
    # in the combined audit and is protected too.
    issues = sorted({tuple(i) for i in issues}, key=str)
    metrics = {
        "physical_pads": len(pads),
        "physical_pads_accounted": sum(i in by_pad and by_pad[i].get("part") == p["part"]
                                       and "net" in by_pad[i] and by_pad[i]["net"] == p["net"] for i, p in pads.items()),
        "required_escapes": len(required),
        "resolved_escapes": sum(r["required"] and r["status"] == "pass" for r in results),
        "conflicting_escape_geometry": sum(i[0] in ("geometry", "occupied-copper", "local-pad-clearance", "net-constraint") for i in issues),
        "conflicting_via_reservations": sum(i[0] == "via-reservation" or
            (i[0] == "geometry" and (i[1] in ("hole", "via_smd_drill_clearance") or
             (i[1] in ("short", "clearance") and all(x in via_nets for x in i[-2:]))))
            for i in issues),
        "unresolved_destinations": sum(i[0] == "destination" for i in issues),
        "unauthorized_via_in_pad": sum(i[0] == "unauthorized-via-in-pad" for i in issues),
        "stale_evidence": 0,
    }
    state = checkpoint_state(board, candidate, before=before, after=geometry)
    # Highlight even reservations already implemented in the current board.
    for kind in ("tracks", "vias"):
        added = {r["id"] for r in state["delta"][kind]["added"]}
        state["delta"][kind]["added"].extend(
            r for r in candidate[kind] if r["id"] in reserved and r["id"] not in added)
    svg = render_review(candidate, state).replace(
        "Routing checkpoint | cyan: new copper | amber dashed: unassigned ratsnest",
        "Fanout witness | cyan: reserved copper | amber dashed: advisory ratsnest")
    report = {"schema": REPORT, "status": "pass" if not issues and
              all(r["status"] == "pass" for r in results) else "failed",
              "board_digest": digest(board), "placement_digest": placement_key(board),
              "plan_digest": digest(plan), "candidate_digest": digest(candidate),
              "svg_sha256": sha256(svg.encode()).hexdigest(),
              "dense_parts": sorted(scope), "metrics": metrics,
              "refill_regions": sorted(refill_ids), "reference_windows": windows,
              "pads": results, "findings": [list(i) for i in issues]}
    return report, svg


def critical_scope(board, plan, *, required=False):
    """An explicit empty critical set is a decision, not an omitted field."""
    if required and ("critical_nets" not in plan or not str(plan.get("critical_scope_reason","")).strip()):
        raise ValueError("declare critical_nets and critical_scope_reason before M3")
    nets, layers = plan.get("critical_nets", []), plan.get("protected_layers", [])
    for values, known in ((nets, board["nets"]), (layers, board["layers"])):
        if not isinstance(values, list) or len(set(values)) != len(values) or not set(values) <= set(known):
            raise ValueError("invalid critical nets or protected layers")
    return set(nets), set(layers)


def preserve_scope(approved_plan, current_plan):
    """M4 may improve geometry, not silently waive an approved requirement."""
    if not set(approved_plan.get("additional_dense_parts", [])) <= set(current_plan.get("additional_dense_parts", [])):
        raise ValueError("fanout plan dropped approved dense-component scope")
    for key in ("critical_nets", "protected_layers"):
        if set(approved_plan.get(key, [])) != set(current_plan.get(key, [])):
            raise ValueError("changed critical scope requires reopening M3")
    if any(approved_plan.get(k, {}) != current_plan.get(k, {})
           for k in ("net_requirements", "pad_requirements")):
        raise ValueError("changed fanout electrical requirements require reopening M3")
    for key, default in (("via_in_pad", {}), ("mechanical_exceptions", []),
                         ("refill_regions", []), ("reference_windows", []), ("neckdowns", {}), ("via_transit", None), ("shared_escape_nets", {})):
        if approved_plan.get(key, default) != current_plan.get(key, default):
            raise ValueError("changed process or mechanical authorization requires reopening M3")


def require_filled_reference(board, plan):
    """Only actual serialized copper can satisfy a fill transaction."""
    regions = {r["id"]: r for r in board["regions"]}
    if any(r["id"] not in regions or region_definition(regions[r["id"]]) != region_definition(r)
           for r in plan.get("regions", [])):
        raise ValueError("M4 requires all anticipated fanout regions implemented")
    if board.get("native_source") and any(r.get("fill_status") != "stored" for r in regions.values()):
        raise ValueError("M4 native zones require serialized filled copper")
    if any(r.get("fill_status") in ("provisional", "unfilled") or
           (r.get("fill_status") in ("stored", "generated") and "fills" not in r)
           for r in regions.values()):
        raise ValueError("M4 requires actual filled copper, not provisional outlines")
    _, windows = _refill_policy(board, board, plan)
    if list(_window_findings(board, windows, copper(board, actual=True))):
        raise ValueError("actual reference window lacks copper")


def require_m4(board, plan, *, critical_nets=None):
    """At M4 a prospective zone cannot stand in for actual critical copper."""
    require_filled_reference(board, plan)
    nets, _ = critical_scope(board, plan)
    nets = set(critical_nets) if critical_nets is not None else nets
    if not nets <= set(board["nets"]):
        raise ValueError("unknown critical net")
    checked = audit(board)
    if any(checked["nets"][net]["components"] > 1 for net in nets):
        raise ValueError("M4 critical nets remain physically disconnected")
    if list(geometry_findings(board, plan, checked)):
        raise ValueError("M4 actual copper has geometry findings")
    for kind in ("tracks", "vias"):
        actual = {r["id"]:r for r in board[kind]}
        if any(r["net"] in nets and actual.get(r["id"]) != r for r in plan.get(kind, [])):
            raise ValueError("M4 requires actual implementation of planned critical copper")
    require_materialized(board, plan)


def require_pass(board, plan):
    report, _ = verify(board, plan)
    if report["status"] != "pass":
        raise ValueError("fanout audit failed: " + json.dumps(report["findings"][:10]))
    return report


def require_materialized(board, plan):
    """Before general routing, no temporary witness may stand in for copper."""
    report = require_pass(board, plan)
    for kind in ("tracks", "vias"):
        rows = list(plan.get(kind, []))
        if kind == "tracks":
            rows.extend(p["onward_reservation"] for p in report["pads"] if "onward_reservation" in p)
        actual = {r["id"]: r for r in board[kind]}
        if any(actual.get(r["id"]) != r for r in rows):
            raise ValueError("fanout witness is not materialized: " + kind)
    require_filled_reference(board, plan)
    return report


def materialize(board, plan, saved_report, saved_svg):
    """Reproduce the exact approved witness as a disposable geometry draft.

    This is not native publication or approval. Native source provenance is
    retained, so a projection cannot replace its authoritative PCB. Zones
    affected by added copper require a real fill before M4 can close.
    """
    report, svg = verify(board, plan)
    if saved_report != report or saved_svg != svg.encode():
        raise ValueError("stale or altered fanout audit evidence")
    if report["status"] != "pass":
        raise ValueError("cannot materialize incomplete fanout")
    candidate, _ = _merge(board, plan)
    ids, _ = _refill_policy(board, candidate, plan)
    actual = {t["id"]: t for t in candidate["tracks"]}
    for pad in report["pads"]:
        row = pad.get("onward_reservation")
        if row is not None and row["id"] not in actual:
            candidate["tracks"].append(copy.deepcopy(row))
            actual[row["id"]] = row
    if any(board[k] != candidate[k] for k in ("tracks", "vias", "regions")):
        _refill(candidate, ids)
    validate(candidate)
    if placement_key(candidate) != placement_key(board):
        raise ValueError("materialization changed placement or constraints")
    checked = require_pass(candidate, plan)
    old_exits = [p.get("onward_reservation") for p in report["pads"]]
    if old_exits != [p.get("onward_reservation") for p in checked["pads"]]:
        raise ValueError("materialized continuation differs from approved witness")
    return candidate


def check_report(board, plan_path, report_path, svg_path=None):
    plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    report, svg = verify(board, plan)
    saved = json.loads(Path(report_path).read_text(encoding="utf-8"))
    svg_path = Path(svg_path) if svg_path else Path(report_path).with_suffix(".svg")
    if saved != report or svg_path.read_bytes() != svg.encode():
        raise ValueError("stale or altered fanout audit evidence")
    if report["status"] != "pass":
        raise ValueError("fanout audit failed")
    return plan, report


def cli(args):
    try:
        board = load_board(args.board)
        output = Path(args.output)
        if args.init_plan or args.existing_plan:
            if args.plan or args.check_report or args.materialize_report or output.exists() or output.resolve() == Path(args.board).resolve():
                raise ValueError("plan generation requires a new output and no --plan/--check-report")
            output.parent.mkdir(parents=True, exist_ok=True)
            plan = existing_plan(board) if args.existing_plan else template(board)
            output.write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
            return 0
        if not args.plan:
            raise ValueError("--plan is required for audit")
        plan_path = Path(args.plan)
        if args.materialize_report:
            from ..workflow_memory import managed_root
            saved = Path(args.materialize_report)
            svg = saved.with_suffix(".svg")
            if (output.suffix.lower() not in (".json", ".kicad_pcb") or output.exists() or managed_root(output) is not None
                    or len({Path(args.board).resolve(), plan_path.resolve(), saved.resolve(), svg.resolve(), output.resolve()}) != 5):
                raise ValueError("materialization requires a new disposable output outside managed workspaces")
            plan = json.loads(plan_path.read_text(encoding="utf-8"))
            report = json.loads(saved.read_text(encoding="utf-8"))
            if output.suffix.lower() == ".kicad_pcb":
                from .fanout_native import native_candidate
                native_candidate(args.board, output, board, plan, report, svg.read_bytes())
                return 0
            candidate = materialize(board, plan, report, svg.read_bytes())
            output.parent.mkdir(parents=True, exist_ok=True)
            with output.open("x", encoding="utf-8") as stream:
                json.dump(candidate, stream, indent=2, allow_nan=False)
                stream.write("\n")
            return 0
        svg_path = output.with_suffix(".svg")
        if len({Path(args.board).resolve(), plan_path.resolve(), output.resolve(), svg_path.resolve()}) != 4:
            raise ValueError("fanout audit requires distinct inputs and outputs")
        if args.check_report:
            check_report(board, plan_path, output)
            return 0
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        report, svg = verify(board, plan)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        svg_path.write_bytes(svg.encode())
        print(json.dumps({"status": report["status"], "metrics": report["metrics"]}))
        return 0 if report["status"] == "pass" else 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print("fanout-audit: " + str(error))
        return 2


def add_parser(sub):
    parser = sub.add_parser("fanout-audit", help="verify simultaneous explicit physical fanout reservations")
    parser.add_argument("board", help="authoritative native board/project or authored geometry JSON")
    parser.add_argument("--plan")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--init-plan", action="store_true", help="write complete unresolved physical pad inventory")
    mode.add_argument("--existing-plan", action="store_true", help="draft explicit witnesses from current copper; no approval inferred")
    parser.add_argument("-o", "--output", required=True)
    mode.add_argument("--check-report", action="store_true")
    mode.add_argument("--materialize-report", help="materialize a passing JSON/SVG pair into a disposable geometry or native draft")
    parser.set_defaults(func=cli)
