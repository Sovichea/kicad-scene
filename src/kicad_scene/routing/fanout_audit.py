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
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path

from shapely.geometry import Point, LineString
from shapely.strtree import STRtree

from .geometry import audit, clearance, constraint_layer, copper, digest, holes, positive, shape, validate, xy
from .checkpoint import checkpoint_state, render_review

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
                if row != existing[identifier] or not any(
                        r["id"] == identifier for r in board[kind]):
                    raise ValueError("reserved identity changed: " + identifier)
            else:
                candidate[kind].append(copy.deepcopy(row))
    validate(candidate)
    return candidate, reserved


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


def _exit_options(board, combined, pad, track, point, local_clearances):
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
    obstacles = [(n, g, local_clearances.get(i, 0)) for i, n, g, _, _ in combined[layer] if n != net]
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
        yield {"id": "fanout-exit:" + pad["id"], "net": net, "layer": layer,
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


def verify(board, plan):
    validate(board)
    if plan.get("schema") != SCHEMA:
        raise ValueError("unsupported fanout plan schema")
    if plan.get("placement_digest") not in (None, placement_key(board)):
        raise ValueError("stale fanout plan placement or constraints")
    if (board.get("constraints") or {}).get("unsupported"):
        raise ValueError("unsupported fabrication constraints")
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
    for region in candidate["regions"]:
        if region.get("fill_status") in ("stored", "generated") and "fills" not in region:
            raise ValueError("filled region missing actual copper: " + region["id"])
    actual = copper(board, actual=True)
    combined = copper(candidate, actual=True)
    geometry = audit(candidate)
    authorizations = plan.get("via_in_pad", {})
    if not isinstance(authorizations, dict) or not set(authorizations) <= pads.keys():
        raise ValueError("invalid via-in-pad authorizations")
    for identifier, authorization in authorizations.items():
        if (not isinstance(authorization, dict) or
                not str(authorization.get("approval", "")).strip() or
                not str(authorization.get("reason", "")).strip()):
            raise ValueError("via-in-pad requires recorded process authorization and reason")
    via_nets = {v["id"]: v["net"] for v in candidate["vias"]}
    for key in ("findings", "baseline_pad_findings", "fixed_overlap"):
        for finding in geometry[key]:
            if (finding[0] == "via_smd_drill_clearance"
                    and finding[2] in authorizations
                    and via_nets.get(finding[1]) == pads[finding[2]]["net"]):
                continue
            issues.append(["geometry", *finding])
    # Refill must not hide a reservation conflict with already occupied copper.
    # A planned region is checked by the combined, actual-fill audit.
    for layer, items in combined.items():
        for identifier, net, g, kind, _ in items:
            if identifier not in reserved or kind not in ("track", "via"):
                continue
            for other, other_net, obstacle, _, _ in actual[layer]:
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
            if (
                    pad["id"] not in authorizations or pad["net"] != via["net"]):
                issues.append(["unauthorized-via-in-pad", via["id"], pad["id"]])
        for other in vias[i+1:]:
            if math.dist(via["at"], other["at"]) <= (via["drill_mm"] + other["drill_mm"])/2:
                issues.append(["via-reservation", via["id"], other["id"]])
    inventory = {r["id"]: r for kind in ("tracks", "vias") for r in candidate[kind]}
    constraints = board.get("constraints") or {}
    minima = constraints.get("net_min_track_width_mm", {})
    electrical = plan.get("net_requirements", {})
    if not isinstance(electrical, dict) or not set(electrical) <= set(board["nets"]):
        raise ValueError("invalid fanout net requirements")
    for n, spec in electrical.items():
        if not isinstance(spec, dict) or set(spec)-{"min_track_width_mm", "allowed_layers", "min_via_diameter_mm", "min_via_drill_mm"}:
            raise ValueError("unsupported fanout net requirement")
        for k in ("min_track_width_mm", "min_via_diameter_mm", "min_via_drill_mm"):
            if k in spec:
                positive(spec[k])
        if "allowed_layers" in spec and (not spec["allowed_layers"] or
                not set(spec["allowed_layers"]) <= set(board["layers"])):
            raise ValueError("invalid fanout net layer policy")
    for kind in ("tracks", "vias"):
        for item in candidate[kind]:
            spec = electrical.get(item["net"], {})
            if kind == "tracks":
                if (item["width_mm"] < max(minima.get(item["net"], 0),
                                           spec.get("min_track_width_mm", 0))-TOL or
                        item["layer"] not in spec.get("allowed_layers", board["layers"])):
                    issues.append(["net-constraint", item["id"]])
            elif (item["diameter_mm"] < spec.get("min_via_diameter_mm", 0)-TOL or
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
        # The path may use the source pad, its named tracks/vias and an
        # explicit endpoint. Unrelated same-net copper cannot magically join
        # disconnected witness segments.
        nodes = []
        targets = set()
        for l in board["layers"]:
            for item, n, geom, item_kind, bridge in combined[l]:
                if n != net:
                    continue
                target = False
                if l == layer:
                    if kind == "pad" and item_kind == "pad" and item == dest_id and item != identifier:
                        target = True
                    elif kind == "plane" and item_kind == "region" and (
                            item == dest_id or item.startswith(str(dest_id) + ":fill:")):
                        # A tiny isolated island is not an accessible plane.
                        target = geom.difference(shape(parts[pad["part"]]["envelope"])).area > TOL
                    elif kind == "corridor" and item_kind == "track" and item == dest_id and item in items:
                        point = Point(xy(destination["at"]))
                        track = inventory[item]
                        width = track["width_mm"]
                        endpoint = any(point.distance(Point(track[k])) < TOL for k in ("a", "b"))
                        # An explicit continuation must reach beyond the
                        # package's local escape area and beyond a via land.
                        margin = clearance(candidate, net, None, layer)
                        target = (endpoint and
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
                                             Point(xy(destination["at"])), local_clearances))
            if not exit_choices:
                issues.append(["destination", identifier, "no legal onward exit"])
                continue
            if any(r["id"] in inventory for r, _ in exit_choices):
                raise ValueError("reserved automatic exit ID collides with authored copper")
            choices[identifier] = exit_choices
        result["status"] = "pass"
        result["geometry"] = [inventory[i] for i in items]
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
                candidate["tracks"].append(row)
                reserved.add(row["id"])
                result["onward_reservation"] = row
        # Recheck the actual combined witness with all new temporary tracks.
        # Reuse the original audit when no temporary exits were added.
        geometry = audit(candidate) if exits else geometry
        for key in ("findings", "baseline_pad_findings", "fixed_overlap"):
            for finding in geometry[key]:
                if finding[0] == "via_smd_drill_clearance" and finding[2] in authorizations and via_nets.get(finding[1]) == pads[finding[2]]["net"]:
                    continue
                issues.append(["geometry", *finding])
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
    state = checkpoint_state(board, candidate, before=audit(board) if candidate != board else geometry, after=geometry)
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
    if approved_plan.get("net_requirements", {}) != current_plan.get("net_requirements", {}):
        raise ValueError("changed fanout electrical requirements require reopening M3")
    if any(approved_plan.get("via_in_pad", {}).get(p) != authorization
           for p, authorization in current_plan.get("via_in_pad", {}).items()):
        raise ValueError("new via-in-pad process authorization requires reopening M3")


def require_m4(board, plan, *, critical_nets=None):
    """At M4 a prospective zone cannot stand in for actual critical copper."""
    regions = {r["id"]: r for r in board["regions"]}
    if any(regions.get(r["id"]) != r for r in plan.get("regions", [])):
        raise ValueError("M4 requires all anticipated fanout regions implemented")
    if board.get("native_source") and any(r.get("fill_status") != "stored" for r in regions.values()):
        raise ValueError("M4 native zones require serialized filled copper")
    if any(r.get("fill_status") == "provisional" or
           (r.get("fill_status") in ("stored", "generated") and "fills" not in r)
           for r in regions.values()):
        raise ValueError("M4 requires actual filled copper, not provisional outlines")
    nets, _ = critical_scope(board, plan)
    nets = set(critical_nets) if critical_nets is not None else nets
    if not nets <= set(board["nets"]):
        raise ValueError("unknown critical net")
    checked = audit(board)
    if any(checked["nets"][net]["components"] > 1 for net in nets):
        raise ValueError("M4 critical nets remain physically disconnected")
    if any(checked[k] for k in ("findings", "baseline_pad_findings", "fixed_overlap")):
        raise ValueError("M4 actual copper has geometry findings")
    for kind in ("tracks", "vias"):
        actual = {r["id"]:r for r in board[kind]}
        if any(r["net"] in nets and actual.get(r["id"]) != r for r in plan.get(kind, [])):
            raise ValueError("M4 requires actual implementation of planned critical copper")


def require_pass(board, plan):
    report, _ = verify(board, plan)
    if report["status"] != "pass":
        raise ValueError("fanout audit failed: " + json.dumps(report["findings"][:10]))
    return report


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
        if args.init_plan:
            if args.plan or args.check_report or output.exists() or output.resolve() == Path(args.board).resolve():
                raise ValueError("--init-plan requires a new output and no --plan/--check-report")
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(template(board), indent=2) + "\n", encoding="utf-8")
            return 0
        if not args.plan:
            raise ValueError("--plan is required for audit")
        plan_path = Path(args.plan)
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
    parser.add_argument("--init-plan", action="store_true", help="write complete unresolved physical pad inventory")
    parser.add_argument("-o", "--output", required=True)
    parser.add_argument("--check-report", action="store_true")
    parser.set_defaults(func=cli)
