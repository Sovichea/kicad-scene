"""Opt-in search obstacles from confirmed new native zone/track clearances.

The caller must produce both native reports with identical rules and verify
the rerouted output independently. Never write these obstacles to the PCB.
"""
from collections import defaultdict
from math import isfinite
import re

from shapely.geometry import box
from shapely.ops import triangulate, unary_union

from kicad_scene.routing.geometry import shape


_ZONE_CLEARANCE = re.compile(r"\bzone clearance ([0-9]+(?:\.[0-9]+)?) mm", re.ASCII)


def _identity(finding):
    return (finding.get("type"), finding.get("severity"),
            tuple(sorted(str(item.get("uuid", "")) for item in finding.get("items", ()))))


def derive_guards(frozen, failed, baseline_drc, failed_drc, target_nets):
    """Return F/B/inner copper guards for known immutable single-layer fills.

    Only straight, newly appended target segments implicated in a new error
    qualify. Resolve by native UUID, layer and exact stored copper, not marker
    coordinates or net names written in human-readable descriptions.
    """
    for field in ("tracks", "vias", "regions", "pads", "keepouts"):
        if failed[field][:len(frozen[field])] != frozen[field]:
            raise ValueError(f"failed candidate changed baseline {field}")
    if len(failed["regions"]) != len(frozen["regions"]):
        raise ValueError("failed candidate added unexpected regions")
    additions = {t["id"]:t for t in failed["tracks"][len(frozen["tracks"]):]}
    prior = {_identity(f) for f in baseline_drc["violations"]}
    zones = defaultdict(list)
    for zone in frozen["regions"]:
        zones[zone["id"].split(":")[0]].append(zone)
    hits = defaultdict(list)
    evidence = []
    for finding in failed_drc["violations"]:
        if (finding.get("type") != "clearance" or finding.get("severity") != "error"
                or _identity(finding) in prior):
            continue
        ids = _identity(finding)[2]
        tracks = [additions[i] for i in ids if i in additions]
        zone_matches = [z for i in ids for z in zones[i]]
        if len(ids) != 2 or len(tracks) != 1:
            continue
        t = tracks[0]
        matching = [z for z in zone_matches if z["layer"] == t["layer"]]
        if len(matching) != 1 or t["net"] not in target_nets or "mid" in t:
            continue
        z = matching[0]
        m = _ZONE_CLEARANCE.search(finding.get("description", ""))
        if (not m or z["net"] == t["net"] or z["net"] in target_nets
                or z.get("fill_status") != "stored" or not z.get("fills")):
            continue
        clearance = float(m.group(1))
        if not isfinite(clearance) or not 0 < clearance <= 3:
            continue
        margin = 6 * clearance + t["width_mm"] / 2
        ax, ay = t["a"]
        bx, by = t["b"]
        window = box(min(ax, bx)-margin, min(ay, by)-margin,
                     max(ax, bx)+margin, max(ay, by)+margin)
        hits[(z["id"], clearance)].append(window)
        evidence.append({"track": t["id"], "zone": z["id"], "layer": z["layer"],
                         "net": t["net"], "protected_net": z["net"], "clearance_mm": clearance})
    by_id = {z["id"]:z for z in frozen["regions"]}
    guards = []
    for (zid, clearance), windows in sorted(hits.items()):
        z = by_id[zid]
        window = unary_union(windows)
        for fill in z["fills"]:
            copper = shape(fill["shape"]).intersection(window)
            if copper.is_empty or copper.area <= 0:
                continue
            buffered = copper.buffer(clearance + .002)
            for tri in triangulate(buffered):
                clipped = tri.intersection(buffered)
                for part in ([clipped] if clipped.geom_type == "Polygon" else getattr(clipped, "geoms", ())):
                    if part.geom_type == "Polygon" and part.area > 1e-6 and not part.interiors:
                        guards.append({"id": f"native-zone-feedback:{len(guards)}", "layers": [z["layer"]],
                                       "shape": {"kind": "polygon", "outer": list(map(list, list(part.exterior.coords)[:-1])),
                                                 "holes": []}})
                        if len(guards) > 256:
                            raise ValueError("automatic zone guard exceeds experimental geometry budget")
    return guards, evidence
