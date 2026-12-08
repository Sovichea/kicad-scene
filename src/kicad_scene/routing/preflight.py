"""Bounded diagnostic placement preflight using production routing transactions.

No source-board mutation, automatic pin swaps, fabrication-policy changes or
milestone approval. Candidate copper is private evidence, not committed routing.
"""
from __future__ import annotations

import copy
import math

from shapely.ops import unary_union

from .geometry import audit, clearance, digest, positive, shape, validate
from .bundle import bundle_nets, route_bundle
from .group import audit_group, group_nets, route_group, validate_group
from .fanout import plan_fanout
from .kernel import load_kernel
from .planning import discover
from .transaction import route_two_terminal
from .intent import DEFAULT_COSTS


def _unique(values, allowed, name):
    if not isinstance(values, list) or len(values) != len(set(values)) or not set(values) <= set(allowed):
        raise ValueError(f"invalid {name}")
    return set(values)


def _side(part):
    return {"F.Cu": "front", "B.Cu": "back"}.get(part.get("layer"))


def courtyard_overhangs(board, allowances=None):
    """Return unauthorized courtyard excursions and actual authorized overhangs.

    Each allowance is a specific, reviewable geometric region for a named
    component. This never exempts copper or drills from normal edge checks.
    The caller is responsible for limiting permissions to approved anchors.
    """
    allowances = {} if allowances is None else allowances
    parts = {p["id"]: p for p in board["parts"]}
    if not isinstance(allowances, dict) or not set(allowances) <= set(parts):
        raise ValueError("invalid courtyard overhang allowances")
    outline = shape(board["outline"])
    permitted = {ref: shape(region) for ref, region in allowances.items()}
    outside, approved = [], []
    for ref, part in parts.items():
        excess = shape(part["envelope"]).difference(outline)
        if excess.is_empty or excess.area <= 1e-8:
            continue
        if ref in permitted and permitted[ref].buffer(1e-6).covers(excess):
            approved.append({"ref": ref, "area_mm2": round(excess.area, 6)})
        else:
            outside.append(ref)
    return outside, approved


def outline_options(board, policy):
    """Dimension a *placed* floorplan; never resize or move the source board.

    Explicit mechanical margin and growth increments are engineering inputs,
    not hidden target utilization ratios or a smallest-board optimizer.
    """
    mode = policy.get("mode")
    if mode not in ("fixed", "adjustable", "unconstrained"):
        raise ValueError("outline mode must be fixed, adjustable or unconstrained")
    outline = shape(board["outline"])
    bounds = list(outline.bounds)
    margin = positive(policy["margin_mm"], True)
    growth = positive(policy["growth_mm"])
    if mode == "adjustable" and "maximum_bounds_mm" not in policy:
        raise ValueError("adjustable outline requires maximum_bounds_mm")
    maximum = (shape({"kind": "rect", "bounds": policy["maximum_bounds_mm"]})
               if "maximum_bounds_mm" in policy else None)
    if maximum is not None and not maximum.covers(outline):
        raise ValueError("existing outline exceeds maximum envelope")
    allowances = policy.get("anchor_overhangs", {})
    _, authorized = courtyard_overhangs(board, allowances)
    authorized_refs = {r["ref"] for r in authorized}
    physical = [shape(p["envelope"]).intersection(outline) if p["id"] in authorized_refs
                else shape(p["envelope"]) for p in board["parts"]]
    physical += [shape(p["shape"]) for p in board["pads"]]
    physical += [shape(k["shape"]) for k in board["keepouts"]]
    from .tuning_windows import windows
    physical += [g for _,g in windows(board)]
    if not physical:
        raise ValueError("placement preflight requires a physical inventory")
    floorplan = unary_union(physical)
    # Include the existing outline: unconstrained does not mean shrink it.
    x, y, X, Y = floorplan.bounds
    required = [min(bounds[0], x-margin), min(bounds[1], y-margin),
                max(bounds[2], X+margin), max(bounds[3], Y+margin)]
    options = []
    for label, box in [("existing", bounds), ("enclose_floorplan", required),
                       ("additional_corridor_space", [required[0]-growth, required[1]-growth,
                                                       required[2]+growth, required[3]+growth])]:
        if label == "existing":
            candidate = outline
        else:
            # Do not replace a fixed or custom contour with a bounding box.
            if mode == "fixed" or not outline.equals(shape({"kind": "rect", "bounds": bounds})):
                continue
            candidate = shape({"kind": "rect", "bounds": box})
            if maximum is not None and not maximum.covers(candidate):
                continue
            if any(o["bounds_mm"] == box for o in options):
                continue
        options.append({"id": label, "bounds_mm": box,
                        "dimensions_mm": [box[2]-box[0], box[3]-box[1]],
                        "area_mm2": candidate.area,
                        "encloses_inventory_with_margin": candidate.covers(floorplan.buffer(margin)),
                        "requires_outline_approval": label != "existing"})
    return {"mode": mode, "options": options, "recommended_for_trial": next(
        (o["id"] for o in options if o["encloses_inventory_with_margin"]), None),
        "fixed_geometry_preserved": True, "authorized_courtyard_overhangs": authorized,
        "limitations": "Envelope-based dimensions of a supplied floorplan; not an unplaced packing result or routing guarantee."}


def _nominal(board, net, key):
    value = (board.get("constraints") or {}).get("net_nominal", {}).get(net, {}).get(key)
    if value is None:
        raise ValueError(f"missing approved {key} for {net}")
    return positive(value)


def _group_spec(board, row, layer, policy, identifier):
    widths = [_nominal(board, n, "track_width") for n in row["nets"]]
    if max(widths)-min(widths) > 1e-9:
        raise ValueError("mixed nominal widths require an approved subgroup/corridor plan")
    gap = max(clearance(board, a, b, layer) for a in row["nets"] for b in row["nets"] if a != b)
    gap = max(gap, positive(policy["minimum_group_gap_mm"]))
    target = {r["net"]: r["pad"] for r in row["target_order"]}
    members = [{"net": r["net"], "from": r["pad"], "to": target[r["net"]]} for r in row["source_order"]]
    # This is an explicit geometric route-length budget, not electrical skew.
    length = positive(policy["max_group_length_mm"])
    return {"id": identifier, "members": members, "allowed_layers": [layer],
            "width_mm": widths[0], "gap_mm": gap, "max_length_mm": length,
            "max_skew_mm": length, "require_all_terminals": True,
            "grid_mm": policy.get("grid_mm", .1), "max_cells": policy.get("max_cells", 150000)}



def _group_variants(board, spec):
    """Try aligned wide lanes first, then bounded compact corridor search."""
    pads = {p["id"]: p for p in board["pads"]}
    ends = [[pads[m[key]]["at"] for m in spec["members"]] for key in ("from", "to")]
    centers = [[sum(p[i] for p in row)/len(row) for i in range(2)] for row in ends]
    a, b = centers
    length = math.dist(a, b)
    if length < 1e-8:
        return
    u = [(b[i]-a[i])/length for i in range(2)]
    v = [-u[1], u[0]]
    offsets = [[sum((p[i]-c[i])*v[i] for i in range(2)) for p in row]
               for row,c in zip(ends,centers)]
    pitches = [y-x for row in offsets for x,y in zip(row,row[1:])]
    pitch = min(pitches)
    # Preserve natural pitch when both rows are compatible; do not make
    # otherwise clear lanes narrower just because a minimum exists.
    if pitch >= spec["width_mm"]+spec["gap_mm"]-1e-8 and max(pitches)-pitch < 1e-5:
        wide = {**spec, "gap_mm": max(spec["gap_mm"], pitch-spec["width_mm"])}
        yield {**wide, "sections": [{"layer": spec["allowed_layers"][0], "points": centers}]}, "aligned_pitch"
        yield wide, "wide_corridor"
    # The shared trunk can start clear of the pad row. Its real pad-to-trunk
    # connections are still generated and audited by route_group.
    entry = min(length/3, max(1.0, max(abs(x) for row in offsets for x in row),
                               (len(spec["members"])-1)*(spec["width_mm"]+spec["gap_mm"])/2))
    access = {"from": [a[i]+u[i]*entry for i in range(2)],
              "to": [b[i]-u[i]*entry for i in range(2)]}
    yield {**spec, "access_points": access}, "compact_corridor_with_entries"
    yield spec, "compact_corridor"


def _side_overlaps(board):
    rows = []
    for i, p in enumerate(board["parts"]):
        for q in board["parts"][i+1:]:
            if _side(p) is not None and _side(q) is not None and _side(p) != _side(q):
                continue
            if shape(p["envelope"]).intersection(shape(q["envelope"])).area > 1e-9:
                rows.append([p["id"], q["id"]])
    return rows


def _branch_intent(board, request, layers, protected_nets, protected_layers, ordinary):
    """Bind an explicit critical-branch probe to actual current terminal geometry."""
    net = request["net"]
    if net not in board["nets"] or net in protected_nets or net in ordinary:
        raise ValueError("branch probe must be an explicitly selected non-ordinary, unprotected net")
    pads = {p["id"]: p for p in board["pads"] if p["net"] == net}
    ids = request["terminals"]
    if len(ids) != 2 or len(set(ids)) != 2 or not set(ids) <= set(pads):
        raise ValueError("invalid explicit branch terminal pair")
    active = request["active_layers"]
    if not 1 <= len(active) <= 3 or len(set(active)) != len(active) or not set(active) <= layers:
        raise ValueError("invalid branch probe layers")
    grid = positive(request["grid_mm"])
    margin = positive(request["margin_mm"])
    if margin > 30 or grid > .25:
        raise ValueError("branch probe requires a bounded local search window")
    a, b = [pads[i]["at"] for i in ids]
    x,y,X,Y = shape(board["outline"]).bounds
    bounds = [max(x,math.floor((min(a[0],b[0])-margin)/grid)*grid),
              max(y,math.floor((min(a[1],b[1])-margin)/grid)*grid),
              min(X,math.ceil((max(a[0],b[0])+margin)/grid)*grid),
              min(Y,math.ceil((max(a[1],b[1])+margin)/grid)*grid)]
    dims = {}
    for key, nominal in (("width_mm","track_width"),("via_diameter_mm","via_diameter"),("via_drill_mm","via_drill")):
        dims[key] = positive(request[key]) if key in request else _nominal(board,net,nominal)
    costs = {**DEFAULT_COSTS,"layer_weights":DEFAULT_COSTS["layer_weights"][:len(active)]}
    costs.update(request.get("costs",{}))
    return {"schema":"pcb-route-branch/1","baseline_digest":digest(board),
            "constraints_fingerprint":board.get("constraints_fingerprint"),
            "net":net,"terminals":ids,"active_layers":active,
            "protected_nets":sorted(protected_nets),"protected_layers":sorted(protected_layers),
            **dims,"grid_mm":grid,"region_mm":bounds,"costs":costs,
            "max_length_mm":positive(request["max_length_mm"]),
            "max_vias":request["max_vias"],"max_cells":request["max_cells"]}


def evaluate(board, policy, kernel=None):
    """Trial selected ordinary groups and explicit fanout on a private copy.

    Reserve successful trials against subsequent trials; report all omissions.
    Electrical/critical net eligibility, protected layers and mechanical
    margins must come from the caller's approved policy. Never infer GPIO
    eligibility from a net name or change the PCB's assignments.
    """
    validate(board)
    if policy.get("schema") != "pcb-placement-preflight/1" or policy.get("baseline_digest") != digest(board):
        raise ValueError("invalid or stale placement preflight policy")
    layers = _unique(policy["allowed_layers"], board["layers"], "allowed layers")
    protected_layers = _unique(policy["protected_layers"], board["layers"], "protected layers")
    protected_nets = _unique(policy["protected_nets"], board["nets"], "protected nets")
    ordinary = _unique(policy["ordinary_nets"], board["nets"], "ordinary nets")
    from .tuning_windows import window_owners
    if ordinary & {n for w in board.get("tuning_windows", []) for n in window_owners(w)}:
        raise ValueError("tuning reservation owners require critical, not ordinary routing")
    if not layers or layers & protected_layers or ordinary & protected_nets:
        raise ValueError("preflight scope overlaps protected resources")
    limit = policy.get("max_trials", 32)
    if type(limit) is not int or not 1 <= limit <= 128:
        raise ValueError("invalid preflight trial budget")
    positive(policy["minimum_group_gap_mm"])
    positive(policy["max_group_length_mm"])
    options = outline_options(board, policy["outline"])
    working = copy.deepcopy(board)
    before = audit(board)
    reports, fanouts, intents, branches = [], [], [], []
    examined = set()
    attempts = 0
    # Explicit SI-critical groups get real coupled route/tuning trials before
    # ordinary signals consume their escape space. Reference fill can remain
    # pending in this private pre-M3 candidate, never in final acceptance.
    critical_groups = policy.get("critical_group_trials", [])
    if not isinstance(critical_groups, list) or len(critical_groups) > 16:
        raise ValueError("invalid critical group trial list")
    critical_nets = set()
    critical_ids = set()
    pads = {p["id"]:p for p in board["pads"]}
    # Hierarchical timing interfaces compete for the same private copper.
    from .timing import route_timing, timing_nets
    timing_groups = policy.get("critical_timing_trials", [])
    if not isinstance(timing_groups, list) or len(timing_groups) > 8:
        raise ValueError("invalid critical timing trial list")
    for spec in timing_groups:
        nets = timing_nets(spec)
        if (nets & (ordinary | protected_nets | critical_nets) or spec["id"] in critical_ids
                or any(not set(p["group"]["allowed_layers"]) <= layers for p in spec["pairs"])):
            raise ValueError("critical timing overlaps ordinary, protected or repeated scope")
        critical_nets |= nets
        critical_ids.add(spec["id"])
        entry = {"id":spec["id"], "nets":sorted(nets), "strategy":"explicit-critical-timing",
                 "parts":sorted({pads[m[k]]["part"] for p in spec["pairs"] for m in p["group"]["members"] for k in ("from","to")}),
                 "attempts":[]}
        reports.append(entry)
        if attempts >= limit:
            entry.update(status="not_tested",reason="trial budget exhausted")
            continue
        request = {"schema":"pcb-route-timing/1", "baseline_digest":digest(working),
                   "constraints_fingerprint":board.get("constraints_fingerprint"),
                   "protected_nets":sorted(protected_nets), "protected_layers":sorted(protected_layers), "timing":spec}
        attempts += 1
        candidate, result = route_timing(working, request, kernel or load_kernel())
        status = {"accepted":"candidate", "incomplete":"reference_pending"}.get(result["status"],"blocked")
        entry.update(status=status, route=result, intent=request, reason=result.get("reason"))
        if status in ("candidate","reference_pending"):
            working = candidate
            intents.append(request)
    for spec in critical_groups:
        nets = group_nets(spec)
        if (nets & (ordinary | protected_nets | critical_nets) or spec["id"] in critical_ids
                or not set(spec["allowed_layers"]) <= layers):
            raise ValueError("critical group overlaps ordinary, protected or repeated scope")
        if spec.get("tuning") and not spec["tuning"].get("reservation_ids"):
            raise ValueError("critical tuning trial requires declared reservation_ids")
        if spec.get("transitions") and (spec.get("reference") or {}).get("net") in protected_nets:
            raise ValueError("critical group transition touches protected reference net")
        validate_group(working, spec, protected_nets, protected_layers)
        critical_nets |= nets
        critical_ids.add(spec["id"])
        entry = {"id":spec["id"], "nets":sorted(nets), "strategy":"explicit-critical-group",
                 "parts":sorted({pads[m[k]]["part"] for m in spec["members"] for k in ("from","to")}),
                 "attempts":[]}
        reports.append(entry)
        if attempts >= limit:
            entry.update(status="not_tested",reason="trial budget exhausted")
            continue
        request = {"schema":"pcb-route-group/1", "baseline_digest":digest(working),
                   "constraints_fingerprint":board.get("constraints_fingerprint"),
                   "protected_nets":sorted(protected_nets), "protected_layers":sorted(protected_layers), "group":spec}
        attempts += 1
        candidate, result = route_group(working, spec, kernel or load_kernel(), protected_nets, protected_layers)
        if result["status"] == "accepted":
            result = audit_group(candidate, spec, result)
        status = {"accepted":"candidate", "incomplete":"reference_pending"}.get(result["status"],"blocked")
        entry.update(status=status, route=result, intent=request, reason=result.get("reason"))
        if status in ("candidate","reference_pending"):
            working = candidate
            intents.append(request)
    # Critical branch probes are explicitly authorized, not an automatic
    # per-net fallback for ordinary bundles. Reserve successful copper before
    # fanout and ordinary group trials so all probes compete for the same space.
    branch_requests = policy.get("branch_trials", [])
    if not isinstance(branch_requests,list) or len(branch_requests)>128:
        raise ValueError("invalid branch trial list")
    ids = [r.get("id") for r in branch_requests]
    if any(not isinstance(i,str) or not i for i in ids) or len(set(ids))!=len(ids):
        raise ValueError("invalid or duplicate branch trial id")
    for request in branch_requests:
        row={"id":request["id"],"net":request["net"],"terminals":request["terminals"]}
        # Validate scope even if the remaining search budget is exhausted.
        if request["net"] in protected_nets or request["net"] in ordinary or request["net"] in critical_nets:
            raise ValueError("branch probe overlaps ordinary or protected net policy")
        if attempts>=limit:
            row.update(status="not_tested",reason="trial budget exhausted")
        else:
            attempts+=1
            try:
                intent=_branch_intent(working,request,layers,protected_nets,protected_layers,ordinary)
                candidate,result=route_two_terminal(working,intent,kernel or load_kernel())
                row.update(status=result["status"],reason=result.get("reason"),intent=intent)
                if result["status"]=="accepted":working=candidate
            except ValueError as exc:
                row.update(status="blocked",reason=str(exc))
        branches.append(row)
    # Allocate each selected physical fanout request jointly, with class dimensions.
    pads = {p["id"]: p for p in board["pads"]}
    fanout_requests = policy.get("fanout", [])
    if not isinstance(fanout_requests, list) or len(fanout_requests) > 128:
        raise ValueError("invalid fanout request list")
    used = set()
    for index, request in enumerate(fanout_requests):
        layer, target = request["layer"], request["target_layer"]
        if layer == target or not {layer, target} <= layers:
            raise ValueError("fanout requires two allowed layers")
        selected = _unique(request["pads"], pads, "fanout pads")
        if not selected or selected & used:
            raise ValueError("empty or repeated fanout pads")
        used |= selected
        dimensions, missing = {}, []
        for identifier in sorted(selected):
            net = pads[identifier]["net"]
            if net is None or net in protected_nets or net not in ordinary:
                raise ValueError(f"fanout outside ordinary-net policy: {identifier}")
            try:
                width, diameter, drill = (_nominal(board, net, key) for key in ("track_width", "via_diameter", "via_drill"))
                dimensions[identifier] = {"width_mm": width, "diameter_mm": diameter, "drill_mm": drill}
            except ValueError as e:
                missing.append({"pad": identifier, "reason": str(e)})
        spec = {"id": f"preflight-fanout-{index}", "pads": sorted(selected),
                "layer": layer, "target_layer": target, "pad_dimensions": dimensions, "required": True}
        for key in ("directions", "start_mm", "stagger_mm", "step_mm", "max_candidates", "max_search_states"):
            if key in request:
                spec[key] = request[key]
        if missing:
            fanouts.append({"status": "not_tested", "request": spec, "reason": "incomplete nominal geometry", "missing": missing})
            continue
        if attempts >= limit:
            fanouts.append({"status": "not_tested", "request": spec, "reason": "trial budget exhausted"})
            continue
        attempts += 1
        try:
            candidate, result = plan_fanout(working, spec, protected_nets, protected_layers)
        except ValueError as e:
            candidate, result = working, {"status": "blocked", "reason": str(e)}
        fanouts.append({"request": spec, **result})
        if result["status"] == "accepted":
            working = candidate
    # Explicit coordinated alternatives reserve actual copper before automatic
    # planar groups. No automatic fallback from SI-critical coupled routing.
    explicit_nets = set()
    explicit = policy.get("explicit_bundles", [])
    if not isinstance(explicit, list) or len(explicit) > 16:
        raise ValueError("invalid explicit bundle list")
    for spec in explicit:
        nets = bundle_nets(spec)
        if not nets <= ordinary or nets & explicit_nets or not set(spec["allowed_layers"]) <= layers:
            raise ValueError("explicit bundle outside ordinary-net/layer scope or repeated net")
        explicit_nets |= nets
        examined |= nets
        entry = {"parts": sorted({pads[i]["part"] for m in spec["members"] for pair in [m["terminals"], *m.get("auxiliary", [])] for i in pair}),
                 "nets": sorted(nets), "attempts": [], "strategy": "explicit-coordinated-bundle"}
        reports.append(entry)
        if attempts >= limit:
            entry.update(status="not_tested", reason="trial budget exhausted")
            continue
        request = {"schema": "pcb-route-bundle/1", "baseline_digest": digest(working),
                   "constraints_fingerprint": board.get("constraints_fingerprint"),
                   "protected_nets": sorted(protected_nets), "protected_layers": sorted(protected_layers),
                   "bundle": spec}
        attempts += 1
        candidate, result = route_bundle(working, request, kernel)
        entry.update(status="candidate" if result["status"] == "accepted" else "blocked",
                     route=result, intent=request, attempts=result["attempts"], reason=result.get("reason"))
        if result["status"] == "accepted":
            working = candidate
            intents.append(request)
    # Group order is explicit and deterministic: widest bundles by member
    # count first; no claim of global optimality. Only complete authorized
    # ordinary groups, not arbitrary mixtures of special/electrical nets.
    groups = sorted(discover(board), key=lambda r: (-len(r["nets"]), r["parts"]))
    for index, row in enumerate(groups):
        nets = set(row["nets"])
        if not nets & (ordinary - explicit_nets):
            continue
        examined |= nets & ordinary
        entry = {"parts": row["parts"], "nets": row["nets"], "attempts": []}
        reports.append(entry)
        eligible = [l for l in policy["allowed_layers"] if l in row["common_pad_layers"]]
        reason = ("partially covered by explicit bundle; partition remaining nets deliberately" if nets & explicit_nets else
                  "mixed eligible and excluded nets; partition deliberately" if not nets <= ordinary else
                  "resolve pad order before routing" if row["order_ambiguous"] or row["order_inversions"] else
                  "bundle exceeds atomic group size" if not row["ordered_group_size_supported"] else
                  "no common allowed endpoint layer; coordinated multilayer plan required" if not eligible else None)
        if reason:
            entry.update(status="not_tested", reason=reason)
            continue
        entry["status"] = "blocked"
        for layer in eligible:
            if attempts >= limit:
                entry.update(status="not_tested", reason="trial budget exhausted")
                break
            try:
                spec = _group_spec(working, row, layer, policy, f"preflight-group-{index}")
                # Avoid re-routing a group already joined by existing copper.
                state = audit(working)
                if any(state["nets"][n]["components"] != 2 for n in nets):
                    entry.update(status="not_tested", reason="group is already or partly connected")
                    break
                for variant, strategy in _group_variants(working, spec):
                    if attempts >= limit:
                        entry.update(status="not_tested", reason="trial budget exhausted")
                        break
                    request = {"schema": "pcb-route-group/1", "baseline_digest": digest(working),
                               "constraints_fingerprint": board.get("constraints_fingerprint"),
                               "protected_nets": sorted(protected_nets), "protected_layers": sorted(protected_layers),
                               "group": variant}
                    attempts += 1
                    candidate, result = route_group(working, variant, kernel or load_kernel(), protected_nets, protected_layers)
                    if result["status"] == "accepted":
                        result = audit_group(candidate, variant, result)
                    entry["attempts"].append({"layer": layer, "strategy": strategy,
                                              "status": result["status"], "reason": result.get("reason")})
                    if result["status"] == "accepted":
                        entry.update(status="candidate", route=result, intent=request)
                        intents.append(request)
                        working = candidate
                        break
                if entry["status"] == "candidate":
                    break
            except ValueError as e:
                entry["attempts"].append({"layer": layer, "status": "blocked", "reason": str(e)})
    after = audit(working)
    overlaps = _side_overlaps(board)
    outside, authorized = courtyard_overhangs(board, policy["outline"].get("anchor_overhangs"))
    pending = sorted(n for n, row in after["nets"].items() if row["components"] > 1)
    flags = any(before[k] for k in ("findings", "baseline_pad_findings", "fixed_overlap")) or overlaps or outside
    status = ("geometry_conflict" if flags else "marginal_or_untested" if pending or any(f["status"] != "accepted" for f in fanouts)
              or any(r["status"] != "candidate" for r in reports) or any(r["status"] != "accepted" for r in branches) else "candidate_connected")
    from .tuning_windows import review as tuning_review
    report = {"tuning_windows": tuning_review(board), "schema": "pcb-placement-preflight-report/1", "baseline_digest": digest(board),
              "policy_digest": digest(policy), "trial_digest": digest(working), "status": status,
              "outline": options, "outside_outline": outside, "authorized_courtyard_overhangs": authorized,
              "same_or_unknown_side_overlaps": overlaps,
              "baseline_geometry_findings": {k: before[k] for k in ("findings", "baseline_pad_findings", "fixed_overlap")},
              "groups": reports, "fanout": fanouts, "branch_trials": branches, "draft_group_intents": intents,
              "ordinary_nets_without_group": sorted(ordinary-examined), "remaining_open_nets": pending,
              "joined_links_before": before["joined_links"], "joined_links_trial": after["joined_links"],
              "trials": attempts, "budget": limit, "production_approved": False,
              "limitations": ["Private diagnostic trials; no automatic schematic changes or accepted routing.",
                              "A failed bounded trial is not proof of infeasibility; examine alternatives.",
                              "Candidate corridors share resources, but special nets, complex groups and remaining opens need engineering plans.",
                              "No authoritative native DRC, electrical, thermal, SI or manufacturing acceptance implied.",
                              "Draft intents bind to the private trial chain; regenerate against the actual approved checkpoint before production use."]}
    return working, report


def compare_outlines(board, policy, kernel=None):
    """Compare at most three authorized-outline *diagnostic* alternatives.

    Anchor poses are identical in every trial. No change is made to a native
    board or approved outline. The caller must approve any chosen enlargement.
    """
    trial, report = evaluate(board, policy, kernel)
    comparisons = [{"id": "existing", "status": report["status"],
                    "remaining_open_nets": report["remaining_open_nets"],
                    "joined_links_trial": report["joined_links_trial"],
                    "fanout_failures": sum(f["status"] != "accepted" for f in report["fanout"]),
                    "group_failures": sum(g["status"] != "candidate" for g in report["groups"]),
                    "branch_failures":sum(r["status"]!="accepted" for r in report["branch_trials"])}]
    for option in report["outline"]["options"][1:]:
        expanded = copy.deepcopy(board)
        expanded["outline"] = {"kind": "rect", "bounds": option["bounds_mm"]}
        # Keep geometry and rules identical; do not treat the source revision
        # as a valid native board after a diagnostic outline edit.
        alternate = copy.deepcopy(policy)
        alternate["baseline_digest"] = digest(expanded)
        alternate["outline"] = {**policy["outline"], "mode": "fixed"}
        _, evidence = evaluate(expanded, alternate, kernel)
        comparisons.append({"id": option["id"], "status": evidence["status"],
                            "remaining_open_nets": evidence["remaining_open_nets"],
                            "joined_links_trial": evidence["joined_links_trial"],
                            "fanout_failures": sum(f["status"] != "accepted" for f in evidence["fanout"]),
                            "group_failures": sum(g["status"] != "candidate" for g in evidence["groups"]),
                            "branch_failures":sum(r["status"]!="accepted" for r in evidence["branch_trials"]),
                            "requires_outline_approval": True})
    report["outline"]["trials"] = comparisons
    # A geometry conflict is always worse than an incomplete diagnostic.
    rank = {"geometry_conflict": 2, "marginal_or_untested": 1, "candidate_connected": 0}
    best = min(comparisons, key=lambda r: (rank[r["status"]], r["fanout_failures"] + r["group_failures"] + r["branch_failures"],
                                           -r["joined_links_trial"]))
    report["outline"]["best_tested_option"] = best["id"]
    report["outline"]["recommendation"] = (
        "Preserve the current outline unless independent engineering requirements justify a change."
        if best["id"] == "existing" else
        "Review the improved diagnostic alternative; do not change the approved outline without human approval.")
    return trial, report
