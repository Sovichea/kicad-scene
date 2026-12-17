"""Audit native-refilled zone changes for disposable additive routing trials.

Read-only; does not replace native DRC, return-path review, or SI/PI.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
import json
import math
from pathlib import Path

from shapely.geometry import GeometryCollection
from shapely.ops import unary_union

from kicad_scene.pcb_model import load
from kicad_scene.sexpr import child, parse_file

# KiCad serializes coordinates on a 1 nm grid. Negligible slivers from native
# polygon serialization shouldn't trigger review, but neither should they
# conceal an actual clearance or plane change.
AREA_TOL_MM2 = 1e-6


def _uid(node):
    return child(node, "uuid") or child(node, "tstamp")


def _unique(rows, key):
    result = {}
    for row in rows:
        k = key(row)
        if not k or k in result:
            raise ValueError("missing or duplicate identity in native board")
        result[k] = row
    return result


def _inventory(path):
    fixed, routes = [], []
    for node in parse_file(path)[1:]:
        if not isinstance(node, list) or not node:
            raise ValueError("unsupported native board structure")
        if node[0] in ("segment", "arc", "via"):
            routes.append(node)
        elif node[0] == "zone":
            fixed.append([x for x in node if not isinstance(x, list)
                          or x[0] not in ("filled_polygon", "fill_segments")])
        else:
            # Includes footprint rule areas, board edge, settings, pads, net
            # declarations and embedded content. No implicit permitted edits.
            fixed.append(node)
    def key(node):
        identity = _uid(node)
        return identity[1] if identity and len(identity) == 2 else None
    return fixed, _unique(routes, key)


def _polygons(geometry):
    if geometry.is_empty:
        return 0
    if geometry.geom_type == "Polygon":
        return 1
    if geometry.geom_type == "MultiPolygon":
        return len(geometry.geoms)
    raise ValueError("unsupported filled-copper geometry")


def _zones(board):
    return _unique([z for z in board.zones if not z.is_keepout], lambda z: z.id)


def _fill(zone, layer):
    if len(zone.fills) != len(zone.fill_layers):
        raise ValueError(f"ambiguous native fill layers on {zone.id}")
    return unary_union([g for g, name in zip(zone.fills, zone.fill_layers) if name == layer])


def audit(baseline, candidate, *, allowed_nets, refill_layers=(), envelope_mm=.25):
    """Compare matched KiCad-refilled copies and report per-zone/layer deltas.

    For explicitly permitted layers, fill changes must stay close to added
    routing and keep the polygon component count. All other layers retain
    exact filled-copper area within the fixed numerical tolerance.
    """
    allowed_nets, refill_layers = set(allowed_nets), set(refill_layers)
    if not allowed_nets or not math.isfinite(envelope_mm) or not 0 <= envelope_mm <= 2:
        raise ValueError("specify target nets and an envelope within 0..2 mm")
    fa, ra = _inventory(baseline)
    fb, rb = _inventory(candidate)
    if fa != fb or any(rb.get(k) != v for k, v in ra.items()):
        raise ValueError("baseline board objects or existing routing changed")
    a, b = load(baseline), load(candidate)
    if refill_layers - set(a.copper_layers) or a.unsupported or b.unsupported:
        raise ValueError("unsupported board geometry or refill layers")
    added = set(rb) - set(ra)
    if not added:
        raise ValueError("no added routing")
    tracks = [t for t in b.tracks if t.id in added]
    vias = [v for v in b.vias if v.id in added]
    if {t.id for t in tracks} | {v.id for v in vias} != added:
        raise ValueError("incomplete native routing inventory")
    occupied = defaultdict(list)
    via_ids = {v.id for v in vias}
    for item in [*tracks, *vias]:
        if item.net not in allowed_nets or item.geometry is None:
            raise ValueError("added copper on an unauthorized net or unsupported shape")
        for layer in item.layers if item.id in via_ids else (item.layer,):
            occupied[layer].append(item.geometry)
    scope = {l: unary_union(g).buffer(envelope_mm) for l, g in occupied.items()}
    za, zb = _zones(a), _zones(b)
    if za.keys() != zb.keys():
        raise ValueError("native zone identities changed")
    out = []
    for zid, z in sorted(za.items()):
        q = zb[zid]
        if set(z.layers) != set(q.layers) or z.net != q.net:
            raise ValueError("native zone scope changed")
        for layer in z.layers:
            x, y = _fill(z, layer), _fill(q, layer)
            if not (x.is_valid and y.is_valid):
                raise ValueError(f"invalid fill on {zid} / {layer}")
            change = x.symmetric_difference(y)
            outside = change.difference(scope.get(layer, GeometryCollection())).area
            n_before, n_after = _polygons(x), _polygons(y)
            verdict = "unchanged"
            if change.area > AREA_TOL_MM2:
                if layer not in refill_layers:
                    verdict = "unapproved-layer"
                elif n_before != n_after:
                    verdict = "component-count-changed"
                elif outside > AREA_TOL_MM2:
                    verdict = "nonlocal-change"
                else:
                    verdict = "local-change"
            out.append(dict(zone=zid, net=z.net, layer=layer, before_mm2=x.area,
                            after_mm2=y.area, removed_mm2=x.difference(y).area,
                            added_mm2=y.difference(x).area, delta_mm2=change.area,
                            outside_mm2=outside, before_components=n_before,
                            after_components=n_after, verdict=verdict))
    return dict(status="review" if any(x["verdict"] not in ("unchanged", "local-change")
                                      for x in out) else "passed",
                meaning="geometry screen only; independently check native DRC and return paths",
                added_tracks=len(tracks), added_vias=len(vias), envelope_mm=envelope_mm, zones=out)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--net", action="append", required=True)
    p.add_argument("--refill-layer", action="append", default=[])
    p.add_argument("--envelope-mm", type=float, default=.25)
    args = p.parse_args()
    try:
        result = audit(args.baseline, args.candidate, allowed_nets=args.net,
                       refill_layers=args.refill_layer, envelope_mm=args.envelope_mm)
    except ValueError as exc:
        p.exit(2, f"{exc}\n")
    print(json.dumps(result, indent=2))
    return int(result["status"] != "passed")


if __name__ == "__main__":
    raise SystemExit(main())
