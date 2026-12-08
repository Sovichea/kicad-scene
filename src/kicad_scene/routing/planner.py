"""Bounded board-level routing orchestration.

This is a deterministic, bounded branch router, not a general-purpose
autorouter. Policies come from the routing intent; manufacturing values come
from the effective constraint bundle. Provisional plane regions are search
geometry only and are marked as such.
"""
from __future__ import annotations

from ..track_geometry import track_length

import copy
import math

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from .geometry import audit, clearance, copper, digest, hole_spacing, holes, shape
from .group import audit_group, group_nets, route_group, validate_group
from .fanout import plan_fanout
from .intent import DEFAULT_COSTS, plane_layers
from .kernel import RoutingKernel, load_kernel
from .transaction import run
from .lookahead import options as lookahead_options, route_with_lookahead


def _merged(defaults: dict, values: dict | None) -> dict:
    result = dict(defaults)
    result.update(values or {})
    return result


def net_policy(policy: dict, net: str) -> dict:
    result = _merged(policy.get("defaults", {}), policy.get("nets", {}).get(net, {}))
    active = list(result.get("active_layers") or [])
    costs = dict(result.get("costs") or DEFAULT_COSTS)
    weights = list(costs.get("layer_weights") or [1.0])
    if len(weights) != len(active):
        if not weights:
            weights = [1.0]
        if len(active) <= len(weights):
            weights = weights[:len(active)]
        else:
            base = weights + [weights[0]] * (len(active) - len(weights))
            weights = base[:len(active)]
        costs["layer_weights"] = weights
    result["costs"] = costs
    return result


def _edge_clearance(board: dict, layer: str) -> float:
    constraints = board.get("constraints") or {}
    layers = constraints.get("layers") or {}
    values = layers.get(layer, {})
    return max(
        float(board["rules"]["edge_clearance_mm"]),
        float(values.get("min_edge_clearance") or 0.0),
        float(constraints.get("edge_clearance_mm") or 0.0),
    )


def _hole_clearance(board: dict) -> float:
    constraints = board.get("constraints") or {}
    return max(
        float(board["rules"]["hole_clearance_mm"]),
        float(constraints.get("hole_clearance_mm") or 0.0),
    )


def plane_escape(board: dict, pad: dict, policy: dict) -> bool:
    settings = policy.get("plane_escape", {})
    net = pad["net"]
    center = pad["at"]
    diameter = float(settings.get("diameter_mm", policy.get("defaults", {}).get("via_diameter_mm", 0.5)))
    drill = float(settings.get("drill_mm", policy.get("defaults", {}).get("via_drill_mm", 0.2)))
    width = float(settings.get("width_mm", net_policy(policy, net).get("width_mm", 0.2)))
    layer = settings.get("layer", "F.Cu")
    current = copper(board)
    edge = shape(board["outline"]).buffer(-_edge_clearance(board, layer))
    via_obstacles = unary_union([
        geometry.buffer(clearance(board, net, other, item_layer) + 0.012)
        for item_layer in board["layers"]
        for _identifier, other, geometry, _kind, _bridge in current[item_layer]
        if other != net
    ])
    trace_obstacles = unary_union([
        geometry.buffer(clearance(board, net, other, layer) + 0.012)
        for _identifier, other, geometry, _kind, _bridge in current[layer]
        if other != net
    ])
    hole_obstacles = unary_union([
        geometry.buffer(hole_spacing(board) + 0.012)
        for _identifier, geometry, _kind in holes(board)
    ])
    from .geometry import smd_drill_policy, smd_lands
    smd_min = smd_drill_policy(board)
    smd_obstacles = unary_union([geometry.buffer(smd_min+0.012)
                                 for _, geometry in smd_lands(board)]) if smd_min is not None else None
    candidates = []
    radius = int(settings.get("escape_radius_tenths", 18))
    step = float(settings.get("escape_step_mm", 0.1))
    for ix in range(-radius, radius + 1):
        for iy in range(-radius, radius + 1):
            if ix == iy == 0:
                continue
            point = [round(center[0] + ix * step, 6), round(center[1] + iy * step, 6)]
            candidates.append((math.hypot(ix, iy), point))
    for _distance, point in sorted(candidates):
        disk = Point(*point).buffer(diameter / 2, quad_segs=32)
        hole = Point(*point).buffer(drill / 2, quad_segs=24)
        if not edge.covers(disk) or disk.intersects(via_obstacles) or hole.intersects(hole_obstacles):
            continue
        if smd_obstacles is not None and hole.intersects(smd_obstacles):
            continue
        line = LineString([center, point]).buffer(width / 2, quad_segs=16)
        if not edge.covers(line) or line.intersects(trace_obstacles):
            continue
        board["tracks"].append({
            "id": "escape:t:" + pad["id"],
            "net": net,
            "layer": layer,
            "a": center,
            "b": point,
            "width_mm": width,
        })
        board["vias"].append({
            "id": "escape:v:" + pad["id"],
            "net": net,
            "at": point,
            "diameter_mm": diameter,
            "drill_mm": drill,
            "layers": list(board["layers"]),
        })
        return True
    return False


def build_plane(board: dict, net: str, layer: str, *, guard: float = 0.035) -> None:
    """Build provisional plane search geometry, not a verified zone fill."""
    clear = [
        geometry.buffer(clearance(board, net, other, layer) + guard, quad_segs=8)
        for _identifier, other, geometry, _kind, _bridge in copper(board)[layer]
        if other != net
    ]
    nonplated = {pad["id"] for pad in board["pads"] if pad["drill_mm"] and not pad["plated"]}
    clear += [
        geometry.buffer(_hole_clearance(board) + guard)
        for identifier, geometry, _kind in holes(board)
        if identifier in nonplated
    ]
    clear += [
        shape(keepout["shape"]).buffer(guard)
        for keepout in board["keepouts"]
        if layer in keepout["layers"]
    ]
    from .tuning_windows import obstacles as tuning_obstacles
    clear += [g.buffer(guard) for g in tuning_obstacles(board,layer,kind="region")]
    region = shape(board["outline"]).buffer(-_edge_clearance(board, layer) - 0.04)
    if clear:
        region = region.difference(unary_union(clear))
    polygons = list(region.geoms) if region.geom_type == "MultiPolygon" else [region]
    for index, polygon in enumerate(polygons):
        if polygon.geom_type != "Polygon" or polygon.area < 0.03:
            continue

        def ring(item):
            return [[round(x, 6), round(y, 6)] for x, y in list(item.coords)[:-1]]

        board["regions"].append({
            "id": f"plane:{net}:{layer}:{index}",
            "net": net,
            "layer": layer,
            "fill_status": "provisional",
            "shape": {
                "kind": "polygon",
                "outer": ring(polygon.exterior),
                "holes": [ring(item) for item in polygon.interiors],
            },
        })


def _route_pass(base: dict, planes: dict, policy: dict, priority=(),
                kernel: RoutingKernel | None = None) -> tuple[dict, dict]:
    board = copy.deepcopy(base)
    initial = audit(board)
    failures = []
    attempts = []
    if initial["findings"] or initial["baseline_pad_findings"] or initial["fixed_overlap"]:
        return board, {
            "status": "placement_blocked",
            "initial": initial,
            "audit": initial,
            "attempts": attempts,
        }
    kernel = kernel or load_kernel()
    group_reports = []
    group_specs = policy.get("groups", [])
    grouped = set()
    # Critical groups reserve their geometry before ordinary routes or plane escapes.
    for spec in group_specs:
        nets = group_nets(spec)
        board, group_report = route_group(board, spec, kernel,
                                          policy.get("protected_nets", []),
                                          policy.get("protected_layers", []))
        group_reports.append(group_report)
        grouped.update(nets)
    fanout_reports=[]
    for request in policy.get("fanout", []):
        board, result=plan_fanout(board, request,
                                 grouped | set(planes) | set(policy.get("protected_nets", [])),
                                 policy.get("protected_layers", []))
        fanout_reports.append(result)
    for net, layers in plane_layers(planes).items():
        pads = [pad for pad in board["pads"] if pad["net"] == net]
        plated = [pad for pad in pads if pad["plated"] and set(layers) <= set(pad["layers"])]
        for pad in pads:
            if "F.Cu" not in pad["layers"] or pad["plated"]:
                continue
            if any(shape(pad["shape"]).intersects(shape(other["shape"])) for other in plated):
                continue
            if not plane_escape(board, pad, policy):
                failures.append(pad["id"])
    kernel = kernel or load_kernel()
    order = [net for net in board["nets"] if net not in planes and net not in grouped]
    rank = {net: index for index, net in enumerate(priority)}
    rf_nets = set(policy.get("rf_nets") or [])
    lookahead = lookahead_options(policy.get("lookahead"))
    excluded = grouped | set(planes) | rf_nets | set(policy.get("protected_nets", []))
    order.sort(key=lambda net: (
        (0, rank[net]) if net in rank else (1 if net in rf_nets else 2, net)
    ))
    limits = shape(board["outline"]).bounds
    for net in order:
        pads = {pad["id"]: pad for pad in board["pads"] if pad["net"] == net}
        settings = net_policy(policy, net)
        blocked = set()
        for _ in range(max(0, len(pads) - 1) * 3):
            before = audit(board)
            groups = before["nets"][net]["groups"]
            if len(groups) <= 1:
                break
            pairs = sorted(
                (math.dist(pads[a]["at"], pads[z]["at"]), a, z)
                for index, group in enumerate(groups)
                for other in groups[index + 1:]
                for a in group for z in other
                if tuple(sorted((a, z))) not in blocked
            )
            if not pairs:
                break
            _, first, second = pairs[0]
            blocked.add(tuple(sorted((first, second))))
            first_at, second_at = pads[first]["at"], pads[second]["at"]
            ok = False
            report = {"status": "blocked", "reason": "no attempt"}
            for margin in settings.get("margins_mm", [3.0, 9.0, 100.0]):
                region = [
                    max(limits[0], min(first_at[0], second_at[0]) - margin),
                    max(limits[1], min(first_at[1], second_at[1]) - margin),
                    min(limits[2], max(first_at[0], second_at[0]) + margin),
                    min(limits[3], max(first_at[1], second_at[1]) + margin),
                ]
                grid = float(settings.get("grid_mm", 0.1))
                region = [
                    math.floor(region[0] / grid) * grid,
                    math.floor(region[1] / grid) * grid,
                    math.ceil(region[2] / grid) * grid,
                    math.ceil(region[3] / grid) * grid,
                ]
                intent = {
                    "schema": "pcb-route-branch/1",
                    "baseline_digest": digest(board),
                    "constraints_fingerprint": board.get("constraints_fingerprint"),
                    "net": net,
                    "terminals": [first, second],
                    "active_layers": list(settings["active_layers"]),
                    "protected_layers": list(policy.get("protected_layers", [])),
                    "protected_nets": list(policy.get("protected_nets", [])),
                    "width_mm": settings["width_mm"],
                    "grid_mm": grid,
                    "max_length_mm": settings["max_length_mm"],
                    "via_diameter_mm": settings["via_diameter_mm"],
                    "via_drill_mm": settings["via_drill_mm"],
                    "max_vias": settings["max_vias"],
                    "max_cells": settings["max_cells"],
                    "region_mm": region,
                    "costs": settings["costs"],
                }
                if lookahead is not None and net not in excluded:
                    candidate, report = route_with_lookahead(
                        board, intent, kernel, lambda n: net_policy(policy, n),
                        excluded, lookahead)
                else:
                    candidate, report = run(board, intent, kernel)
                if report["status"] == "accepted":
                    board = candidate
                    ok = True
                    blocked.clear()
                    break
            attempts.append({
                "net": net,
                "terminals": [first, second],
                "status": "accepted" if ok else "blocked",
                "reason": report.get("reason"),
                **({"lookahead": report["lookahead"]} if "lookahead" in report else {}),
            })
    for net, layers in plane_layers(planes).items():
        for layer in layers:
            build_plane(board, net, layer)
    final = audit(board)
    group_reports = [audit_group(board, spec, result)
                     for spec, result in zip(group_specs, group_reports)]
    complete = (
        all(result["status"] == "accepted" for result in group_reports)
        and all(result["status"] == "accepted" or not request.get("required",True)
                for request,result in zip(policy.get("fanout",[]),fanout_reports))
        and final["joined_links"] == final["required_links"]
        and not final["findings"]
        and not final["baseline_pad_findings"]
        and not final["fixed_overlap"]
    )
    return board, {
        "status": "accepted" if complete else "incomplete",
        "initial": initial,
        "audit": final,
        "plane_escape_failures": failures,
        "groups": group_reports,
        "fanout": fanout_reports,
        "attempts": attempts,
        "provisional_planes": sorted(
            region["id"] for region in board["regions"]
            if str(region.get("id", "")).startswith("plane:")
        ),
    }


def repair_open_nets(base: dict, board: dict, report: dict, planes: dict,
                     policy: dict, kernel: RoutingKernel | None = None,
                     budget: int = 8) -> tuple[dict, dict]:
    """Bounded strictly improving repairs, preserving source and group copper."""
    trials = []
    protected = set(policy.get("protected_nets", []))
    for spec in policy.get("groups", []):
        protected.update(group_nets(spec))
        if spec.get("reference"):
            protected.add(spec["reference"]["net"])
    for _ in range(budget):
        opens = [net for net, g in report["audit"]["nets"].items()
                 if g["components"]>1 and net not in planes and net not in protected]
        improved = False
        for net in opens:
            remaining = budget-len(trials)
            if remaining <= 0:
                break
            candidate, result = _repair_open(base,board,report,planes,policy,kernel,
                                             remaining,net,protected | set(policy.get("rf_nets", [])))
            attempts = result.pop("repairs", [])
            # No candidate blockers is itself a bounded unsuccessful attempt.
            trials.extend(attempts or [{"open_net":net,"status":"no_blocker"}])
            if result["audit"]["joined_links"]>report["audit"]["joined_links"]:
                board,report=candidate,result
                improved=True
                break
        if not improved or len(trials)>=budget or report["status"]=="accepted":
            break
    return board,{**report,"repairs":trials}


def repair_single_open(base, board, report, planes, policy, kernel=None, budget=8):
    """Compatibility entry point for the old repair helper."""
    return repair_open_nets(base,board,report,planes,policy,kernel,budget)


def _repair_open(base: dict, board: dict, report: dict, planes: dict,
                 policy: dict, kernel: RoutingKernel | None,
                 budget: int, net: str, protected: set) -> tuple[dict, dict]:
    audit_report = report["audit"]
    if (
        net in planes
        or audit_report["findings"]
        or audit_report["baseline_pad_findings"]
        or audit_report["fixed_overlap"]
    ):
        return board, report
    pads = {pad["id"]: pad for pad in board["pads"]}
    source_ids = {item["id"] for key in ("tracks", "vias") for item in base[key]}
    generated = {
        item["id"] for key in ("tracks", "vias") for item in board[key]
        if item["id"] not in source_ids and item["id"].startswith("route:")
    }
    current = copper(board)
    distances = {}
    groups = audit_report["nets"][net]["groups"]
    for group in groups:
        for identifier in group:
            pad = pads[identifier]
            pad_shape = shape(pad["shape"])
            for layer in pad["layers"]:
                for identifier2, other_net, geometry, _kind, _bridge in current[layer]:
                    if identifier2 not in generated or other_net == net:
                        continue
                    if other_net in planes or other_net in protected:
                        continue
                    distance = pad_shape.distance(geometry)
                    if distance <= 1.5:
                        distances[other_net] = min(distances.get(other_net, math.inf), distance)
    # A route can be blocked across the corridor even when both pad exits
    # are clear. Prefer terminal obstructions, then rank corridor copper.
    first, second = min(
        ((pads[a]["at"], pads[b]["at"])
         for index, group in enumerate(groups) for other in groups[index + 1:]
         for a in group for b in other),
        key=lambda pair: math.dist(*pair),
    )
    corridor = LineString([first, second])
    for layer in net_policy(policy, net)["active_layers"]:
        for identifier, other_net, geometry, _kind, _bridge in current[layer]:
            if identifier not in generated or other_net == net or other_net in planes or other_net in protected:
                continue
            distance = corridor.distance(geometry)
            if distance <= 1.5:
                distances[other_net] = min(distances.get(other_net, math.inf), 1.5 + distance)
    kernel = kernel or load_kernel()
    limits = shape(board["outline"]).bounds
    trials = []

    def complete_net(candidate: dict, target: str):
        settings = net_policy(policy, target)
        for _ in range(max(0, len([pad for pad in pads.values() if pad["net"] == target]) - 1) + 1):
            groups = audit(candidate)["nets"][target]["groups"]
            if len(groups) <= 1:
                return candidate
            pairs = sorted(
                (math.dist(pads[x]["at"], pads[y]["at"]), x, y)
                for index, group in enumerate(groups)
                for other in groups[index + 1:]
                for x in group for y in other
            )
            found = False
            for _distance, first, second in pairs:
                first_at, second_at = pads[first]["at"], pads[second]["at"]
                for margin in settings.get("margins_mm", [3.0, 9.0, 100.0]):
                    region = [
                        max(limits[0], min(first_at[0], second_at[0]) - margin),
                        max(limits[1], min(first_at[1], second_at[1]) - margin),
                        min(limits[2], max(first_at[0], second_at[0]) + margin),
                        min(limits[3], max(first_at[1], second_at[1]) + margin),
                    ]
                    intent = {
                        "schema": "pcb-route-branch/1",
                        "baseline_digest": digest(candidate),
                        "constraints_fingerprint": candidate.get("constraints_fingerprint"),
                        "net": target,
                        "terminals": [first, second],
                        "active_layers": list(settings["active_layers"]),
                        "protected_layers": list(policy.get("protected_layers", [])),
                        "protected_nets": list(policy.get("protected_nets", [])),
                        "width_mm": settings["width_mm"],
                        "grid_mm": float(settings.get("grid_mm", 0.1)),
                        "max_length_mm": settings["max_length_mm"],
                        "via_diameter_mm": settings["via_diameter_mm"],
                        "via_drill_mm": settings["via_drill_mm"],
                        "max_vias": settings["max_vias"],
                        "max_cells": settings["max_cells"],
                        "region_mm": region,
                        "costs": settings["costs"],
                    }
                    routed, result = run(candidate, intent, kernel)
                    if result["status"] == "accepted":
                        candidate = routed
                        found = True
                        break
                if found:
                    break
            if not found:
                return None
        return None

    for blocker in sorted(distances, key=lambda item: (distances[item], item))[:budget]:
        candidate = copy.deepcopy(board)
        source_regions = {region["id"] for region in base["regions"]}
        candidate["regions"] = [
            region for region in candidate["regions"]
            if region["id"] in source_regions
            or not (region["net"] in planes and str(region.get("id", "")).startswith("plane:"))
        ]
        for key in ("tracks", "vias"):
            candidate[key] = [
                item for item in candidate[key]
                if not (item["net"] == blocker and item["id"] in generated)
            ]
        candidate = complete_net(candidate, net)
        if candidate is not None:
            candidate = complete_net(candidate, blocker)
        if candidate is None:
            trials.append({"open_net": net, "blocker": blocker, "status": "blocked"})
            continue
        for plane_net, layers in plane_layers(planes).items():
            for layer in layers:
                build_plane(candidate, plane_net, layer)
        final = audit(candidate)
        accepted = (
            final["joined_links"] > audit_report["joined_links"]
            and all(final["nets"][n]["components"] <= g["components"]
                    for n,g in audit_report["nets"].items())
            and not final["findings"]
            and not final["baseline_pad_findings"]
            and not final["fixed_overlap"]
        )
        refreshed_groups = [audit_group(candidate, spec, group)
                            for spec, group in zip(policy.get("groups", []), report.get("groups", []))]
        if any(a["status"]=="accepted" and z["status"]!="accepted"
               for a,z in zip(report.get("groups", []),refreshed_groups)):
            accepted=False
        trials.append({
            "open_net": net,
            "blocker": blocker,
            "status": "accepted" if accepted else "rejected",
        })
        if accepted:
            return candidate, {
                **report,
                "status": "accepted" if final["joined_links"] == final["required_links"]
                    and all(g["status"]=="accepted" for g in refreshed_groups)
                    and all(f["status"]=="accepted" or not r.get("required",True)
                            for r,f in zip(policy.get("fanout",[]),report.get("fanout",[])))
                    else "incomplete",
                "audit": final,
                "groups": refreshed_groups,
                "repairs": trials,
            }
    return board, {**report, "repairs": trials}


def route_board(base: dict, policy: dict, kernel: RoutingKernel | None = None,
                max_passes: int | None = None) -> tuple[dict, dict]:
    """Run bounded board routing under an explicit policy."""
    planes = plane_layers(policy.get("planes") or {})
    priority = list(policy.get("priority", []))
    used_group_nets, group_ids = set(), set()
    for spec in policy.get("groups", []):
        validate_group(base, spec, policy.get("protected_nets", []), policy.get("protected_layers", []))
        nets = group_nets(spec)
        if spec["id"] in group_ids or nets & (used_group_nets | set(planes)):
            raise ValueError("duplicate group id or overlapping group/plane nets")
        group_ids.add(spec["id"])
        used_group_nets.update(nets)
    fanout_ids=set();fanout_pads=set()
    pad_nets={pad["id"]:pad["net"] for pad in base["pads"]}
    for request in policy.get("fanout",[]):
        for pad in request["pads"]:
            if pad not in pad_nets or request["target_layer"] not in net_policy(policy,pad_nets[pad]).get("active_layers",[]):
                raise ValueError("fanout target must be an active routing layer for its net")
        if request["id"] in fanout_ids or fanout_pads & set(request["pads"]):
            raise ValueError("duplicate fanout request or pad")
        fanout_ids.add(request["id"]);fanout_pads.update(request["pads"])
    budget = policy.get("repair_budget", 8)
    if type(budget) is not int or not 0 <= budget <= 32:
        raise ValueError("repair_budget must be an integer from 0 to 32")
    max_passes = max_passes if max_passes is not None else int(policy.get("max_passes", 4))
    if not isinstance(max_passes, int) or not 1 <= max_passes <= 4:
        raise ValueError("invalid pass budget")
    if not set(priority) <= set(base["nets"]) or len(set(priority)) != len(priority):
        raise ValueError("invalid net priority")
    if not set(planes) <= set(base["nets"]) or not {layer for layers in planes.values() for layer in layers} <= set(base["layers"]):
        raise ValueError("invalid independent planes")
    kernel = kernel or load_kernel()
    best = None
    passes = []
    order = list(priority)
    seen = set()
    for _ in range(max_passes):
        key = tuple(order)
        if key in seen:
            break
        seen.add(key)
        board, report = _route_pass(base, planes, policy, order, kernel)
        result = report["audit"]
        open_nets = [net for net, group in result["nets"].items() if group["components"] > 1]
        passes.append({
            "priority": order,
            "status": report["status"],
            "joined": result["joined_links"],
            "required": result["required_links"],
            "open_nets": open_nets,
        })
        score = (
            report["status"] == "accepted",
            sum(g["status"]=="accepted" for g in report.get("groups",[])),
            -(len(result["findings"]) + len(result["baseline_pad_findings"])
              + len(result["fixed_overlap"])),
            result["joined_links"],
        )
        if best is None or score > best[0]:
            best = (score, board, report)
        if report["status"] in ("accepted", "placement_blocked"):
            break
        order = list(dict.fromkeys([net for net in open_nets if net not in planes] + order))
    _, board, report = best
    if report["status"] == "incomplete" and budget:
        board, report = repair_open_nets(base, board, report, planes, policy, kernel, budget)
    report["passes"] = passes
    report["open_nets"] = {
        net: group["groups"] for net, group in report["audit"]["nets"].items()
        if group["components"] > 1
    }
    report["constraints_fingerprint"] = base.get("constraints_fingerprint")
    report["input_digest"] = digest(base)
    report["candidate_digest"] = digest(board)
    report["tracks"] = len(board["tracks"])
    report["vias"] = len(board["vias"])
    report["path_length_mm"] = round(
        sum(track_length(track) for track in board["tracks"]), 6
    )
    return board, report
