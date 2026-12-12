"""Agent-reviewed intermediate routing transactions, not final acceptance."""
from __future__ import annotations

from ..track_geometry import track_length

import json
import math
from html import escape
from pathlib import Path
import tempfile

from shapely.geometry import LineString

from .. import drc
from .geometry import audit, copper, digest, holes, shape, has_refillable_zones
from .ratsnest import remaining_vectors


def ratsnest(board, state):
    """Enrich the shared advisory forest with checkpoint presentation metadata."""
    pads = {p["id"]: p for p in board["pads"]}
    parts = {p["id"]: p for p in board["parts"]}
    return [
        {**v, "length_mm": round(v["length_mm"], 6),
         "endpoint_layers": [pads[p]["layers"] for p in v["terminals"]],
         "sheet_instances": [parts[pads[p]["part"]].get("sheet_instance")
                             for p in v["terminals"]]}
        for v in remaining_vectors(board, state=state)
    ]


def _inventory(rows):
    return {x["id"]: x for x in rows}


def delta(before, after):
    result = {}
    for kind in ("tracks", "vias"):
        old, new = _inventory(before[kind]), _inventory(after[kind])
        result[kind] = {
            "added": [new[k] for k in sorted(new.keys() - old.keys())],
            "removed": [old[k] for k in sorted(old.keys() - new.keys())],
            "changed": [{"before": old[k], "after": new[k]}
                        for k in sorted(old.keys() & new.keys()) if old[k] != new[k]],
        }
    return result


def checkpoint_state(baseline, candidate, before=None, after=None):
    before = before if before is not None else audit(baseline)
    after = after if after is not None else audit(candidate)
    changes = delta(baseline, candidate)
    vectors = ratsnest(candidate, after)
    added_ids = {x["id"] for key in ("tracks", "vias") for x in changes[key]["added"]}
    added_ids.update(x["after"]["id"] for key in ("tracks", "vias")
                     for x in changes[key]["changed"])
    # A crossing is only a geometric warning. No future layer is presumed.
    additions = [(layer, n, geom) for layer, rows in copper(candidate).items()
                 for identifier, n, geom, _, _ in rows if identifier in added_ids]
    crossings = []
    for v in vectors:
        if v["points"][0] == v["points"][1]:
            continue
        segment = LineString(v["points"])
        layers = sorted({layer for layer, net, geom in additions
                         if net != v["net"] and segment.intersects(geom)})
        if layers:
            crossings.append({"net": v["net"], "terminals": v["terminals"],
                              "intersects_new_copper_layers": layers})
    length = lambda board: round(sum(track_length(t) for t in board["tracks"]), 6)
    return {
        "schema": "pcb-routing-checkpoint/1",
        "parent_digest": before["digest"], "candidate_digest": after["digest"],
        "joined_before": before["joined_links"], "joined_after": after["joined_links"],
        "required_links": after["required_links"],
        "track_length_mm": {"before": length(baseline), "after": length(candidate)},
        "via_count": {"before": len(baseline["vias"]), "after": len(candidate["vias"])},
        "delta": changes,
        "changed_regions": [{"before": old, "after": new} for old, new in zip(baseline["regions"], candidate["regions"]) if old != new],
        "remaining_nets": {n: row for n, row in after["nets"].items() if row["components"] > 1},
        "ratsnest": vectors, "potential_crossings": crossings,
        "meaning": "intermediate geometry only; remaining opens are expected, final verification required",
    }


def verify_checkpoint(candidate, baseline, *, allowed_nets, allow_rebuild=False,
                      manufacturer=None, profile=None, stackup=None, dataset=None,
                      allowed_region_ids=(), fanout_plan=None):
    """Require clean non-open DRC, preserved scope and non-regressing connectivity.

    Only DRC-OPEN is deferred. Incomplete coverage, shorts and all other
    reported findings remain blockers. No release approval is possible here.
    """
    before, after = audit(baseline), audit(candidate)
    issues = []
    if any(baseline.get(k) != candidate.get(k) for k in
           set(baseline) | set(candidate) if k not in ("tracks", "vias", "regions")):
        issues.append("non-routing board geometry or metadata changed")
    allowed_nets = set(allowed_nets)
    old_regions, new_regions = _inventory(baseline["regions"]), _inventory(candidate["regions"])
    if [r["id"] for r in baseline["regions"]] != [r["id"] for r in candidate["regions"]]:
        issues.append("region identity changed")
    for key in old_regions.keys() & new_regions.keys():
        old,new=old_regions[key],new_regions[key]
        if old==new:continue
        if (not allow_rebuild or key not in allowed_region_ids or old["net"] not in allowed_nets
                or old.get("fill_status") != "unfilled" or not old.get("reserve_outline")
                or any(old.get(k)!=new.get(k) for k in set(old)|set(new) if k!="shape")):
            issues.append("unrelated or unsupported region change: "+key)
    changes = delta(baseline, candidate)
    for kind, change in changes.items():
        if any(item["net"] not in allowed_nets for item in change["added"] + change["removed"]):
            issues.append("unrelated copper changed: " + kind)
        if any(row["before"]["net"] not in allowed_nets or row["after"]["net"] not in allowed_nets
               for row in change["changed"]):
            issues.append("unrelated copper modified: " + kind)
        if not allow_rebuild and (change["removed"] or change["changed"]):
            issues.append("existing copper changed in add-only checkpoint")
    for net, entry in before["nets"].items():
        groups = [set(g) for g in after["nets"].get(net, {}).get("groups", [])]
        if any(not any(set(old) <= new for new in groups) for old in entry["groups"]):
            issues.append("lost existing connection: " + net)
    if old_regions==new_regions and not any(change[k] for change in changes.values() for k in ("added", "removed", "changed")):
        issues.append("no copper change")
    if not allow_rebuild and after["joined_links"] <= before["joined_links"]:
        issues.append("no new physical connection")
    from .fanout_audit import geometry_findings
    if list(geometry_findings(candidate, fanout_plan or {}, after)):
        issues.append("independent geometry audit has findings")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "candidate.json"
        path.write_text(json.dumps(candidate), encoding="utf-8")
        current = drc.check(path, manufacturer_name=manufacturer, profile_id=profile,
                            stackup_id=stackup, dataset_path=dataset,
                            refill_zones=has_refillable_zones(candidate))
    findings = current.get("findings", [])
    non_open = [f for f in findings if f.get("rule") != "DRC-OPEN"]
    unsupported = current.get("coverage", {}).get("unsupported", [])
    if current.get("status") not in ("clean", "violations") or unsupported:
        issues.append("authoritative DRC coverage incomplete")
    if non_open or current.get("summary", {}).get("shorts", 0):
        issues.append("authoritative DRC has non-open findings")
    fanout = None
    if fanout_plan is not None:
        from .fanout_audit import verify as verify_fanout
        try:
            fanout, _ = verify_fanout(candidate, fanout_plan)
            if fanout["status"] != "pass":
                issues.append("fanout reservations obstructed or unresolved")
        except (ValueError, OSError, KeyError, TypeError) as error:
            issues.append("fanout verification failed: " + str(error))
    accepted = not issues
    return {
        "status": "checkpoint-accepted" if accepted else "rejected",
        "reason": None if accepted else "; ".join(issues),
        "drc_status": current.get("status"),
        "open_nets": current.get("summary", {}).get("open_nets", 0),
        "shorts": current.get("summary", {}).get("shorts", 0),
        "non_open_findings": non_open,
        "deferred_open_findings": [f for f in findings if f.get("rule") == "DRC-OPEN"],
        "unsupported": unsupported, "issues": issues,
        "final_acceptance": False,
        "fanout_audit": fanout,
        "checkpoint": checkpoint_state(baseline, candidate, before, after),
    }


def _path(geom):
    def ring(coords):
        return "M" + " L".join(f"{x:.5f},{y:.5f}" for x, y in coords) + " Z"
    if geom.geom_type == "Polygon":
        return " ".join([ring(geom.exterior.coords)] + [ring(r.coords) for r in geom.interiors])
    return " ".join(_path(g) for g in getattr(geom, "geoms", ()))


def render_review(candidate, state):
    """Layer-separated copper preview with new copper and advisory ratsnest.

    Geometry review only; native footprint rendering and final plots are separate.
    """
    outline = shape(candidate["outline"])
    x0, y0, x1, y1 = outline.bounds
    width, height = x1-x0, y1-y0
    scale = min(470/width, 350/height)
    panel_w, panel_h = width*scale+40, height*scale+54
    layers = candidate["layers"]
    columns = min(2, len(layers))
    rows = math.ceil(len(layers)/columns)
    W, H = columns*panel_w, rows*panel_h+38
    changed = {x["id"] for k in ("tracks", "vias") for x in state["delta"][k]["added"]}
    changed.update(row["after"]["id"] for k in ("tracks", "vias") for row in state["delta"][k]["changed"])
    copper_by_layer = copper(candidate, actual=True)
    drawing = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.0f}" height="{H:.0f}" viewBox="0 0 {W:.3f} {H:.3f}">',
               f'<rect width="{W:.3f}" height="{H:.3f}" fill="#101b26"/>',
               '<text x="12" y="16" font-family="sans-serif" font-size="11" fill="#e2e8f0">Routing checkpoint | cyan: new copper | amber dashed: unassigned ratsnest</text>',
               f'<text x="12" y="30" font-family="sans-serif" font-size="10" fill="#a7b6c6">{state["joined_after"]}/{state["required_links"]} links; {len(state["ratsnest"])} open vectors; intermediate geometry only</text>']
    for i, layer in enumerate(layers):
        left, top = (i%columns)*panel_w+20, (i//columns)*panel_h+60
        drawing.append(f'<text x="{left}" y="{top-8}" font-size="12" font-family="sans-serif" fill="#fff">{escape(layer)}</text>')
        drawing.append(f'<g transform="translate({left:.4f} {top:.4f}) scale({scale:.6f}) translate({-x0:.6f} {-y0:.6f})">')
        drawing.append(f'<path d="{_path(outline)}" fill="#203b35" stroke="#92a8a3" stroke-width="{1/scale:.6f}" fill-rule="evenodd"/>')
        from .tuning_windows import svg_overlay
        drawing.extend(svg_overlay(candidate,layer))
        for identifier, net, geom, kind, _ in sorted(copper_by_layer[layer], key=lambda r: (r[3] != "region", r[0] in changed)):
            color = "#45dbea" if identifier in changed else ("#bc995f" if kind=="pad" else "#778ba2")
            opacity = ".38" if kind=="region" else ".9"
            drawing.append(f'<path d="{_path(geom)}" fill="{color}" fill-opacity="{opacity}" fill-rule="evenodd"><title>{escape(str(identifier))} | {escape(str(net))}</title></path>')
        for identifier, geom, _ in holes(candidate):
            drawing.append(f'<path d="{_path(geom)}" fill="#101b26" fill-rule="evenodd"/>')
        for v in state["ratsnest"]:
            a,b = v["points"]
            drawing.append(f'<line x1="{a[0]}" y1="{a[1]}" x2="{b[0]}" y2="{b[1]}" stroke="#f4ba63" stroke-width="{1.0/scale:.6f}" stroke-dasharray="{4/scale:.6f} {3/scale:.6f}"><title>{escape(v["net"])}</title></line>')
        drawing.append("</g>")
    drawing.append("</svg>")
    return "\n".join(drawing)
