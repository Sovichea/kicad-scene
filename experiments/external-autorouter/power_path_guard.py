"""Verify an explicitly authored, polygon-only power path in native zone fill.

Anchors are interior witnesses inside the selected zone, not inferred pad
contacts. The test is planar and cannot qualify current, vias, thermals or SI.
"""
import argparse
import json
import math
from pathlib import Path

from shapely.geometry import Point
from kicad_scene.pcb_model import load
from kicad_scene.sexpr import child_all, parse_file, value
from zone_refill_audit import _fill, _polygons, _zones


def _covers_in_one_component(geometry, a, b):
    if geometry.geom_type == "Polygon":
        return not geometry.is_empty and geometry.covers(a) and geometry.covers(b)
    return any(_covers_in_one_component(part, a, b)
               for part in getattr(geometry, "geoms", ()))


def measure(geometry, source, load_point, width_mm):
    """Screen for a connected width witness from actual selected copper."""
    if (not math.isfinite(width_mm) or width_mm <= 0
            or any(len(p) != 2 or not all(map(math.isfinite, p)) for p in (source, load_point))
            or tuple(source) == tuple(load_point)):
        raise ValueError("require a positive width and two distinct finite XY witnesses")
    _polygons(geometry)
    if not geometry.is_valid:
        raise ValueError("invalid power fill")
    a, b = Point(source), Point(load_point)
    connected = _covers_in_one_component(geometry, a, b)
    # Slightly inflate radius so the inscribed round join is conservative.
    quad_segs = 32
    radius = (width_mm / 2 + 1e-6) / math.cos(math.pi / (4 * quad_segs))
    return {
        "connected": connected,
        "width_path": connected and _covers_in_one_component(
            geometry.buffer(-radius, quad_segs=quad_segs), a, b),
        "fill_area_mm2": geometry.area,
    }


def verify(baseline, candidate, *, zone_id, net, layer, source, load_point, width_mm):
    """Check one zone on one layer without credit for other same-net copper."""
    paths = [Path(baseline), Path(candidate)]
    if any(path.suffix != ".kicad_pcb" for path in paths):
        raise ValueError("require two saved native PCB files")
    before_board, after_board = map(load, paths)
    if before_board.unsupported or after_board.unsupported:
        raise ValueError("unsupported native geometry")
    zones = [_zones(b).get(zone_id) for b in (before_board, after_board)]
    if any(z is None or z.net != net or layer not in z.layers for z in zones):
        raise ValueError("zone ID, net and layer must match both boards")
    if any(z.outline is None or not z.outline.is_valid for z in zones):
        raise ValueError("unsupported power-zone outline")
    if not zones[0].outline.equals(zones[1].outline):
        raise ValueError("authored power-zone outline changed")
    for path, zone in zip(paths, zones):
        raw = [z for z in child_all(parse_file(path), "zone") if value(z, "uuid") == zone_id]
        if len(raw) != 1:
            raise ValueError("ambiguous raw zone identity")
        records = child_all(raw[0], "filled_polygon")
        if any(not value(fp, "layer") for fp in records) or len(zone.fills) != len(records):
            raise ValueError("unsupported stored fill record")
    before, after = (_fill(z, layer) for z in zones)
    ref = measure(before, source, load_point, width_mm)
    trial = measure(after, source, load_point, width_mm)
    return {
        "status": ("baseline-failed" if not ref["width_path"] else
                   "passed" if trial["width_path"] else "rejected"),
        "zone": zone_id, "net": net, "layer": layer,
        "witnesses_mm": [source, load_point], "required_width_mm": width_mm,
        "removed_mm2": before.difference(after).area,
        "baseline": ref, "candidate": trial,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--zone-id", required=True)
    parser.add_argument("--net", required=True)
    parser.add_argument("--layer", required=True)
    parser.add_argument("--source", type=float, nargs=2, required=True)
    parser.add_argument("--load", type=float, nargs=2, required=True)
    parser.add_argument("--width-mm", type=float, required=True)
    args = parser.parse_args()
    try:
        result = verify(args.baseline, args.candidate, zone_id=args.zone_id,
                        net=args.net, layer=args.layer, source=args.source,
                        load_point=args.load, width_mm=args.width_mm)
    except ValueError as exc:
        parser.exit(2, f"{exc}\n")
    print(json.dumps(result, indent=2))
    return {"passed": 0, "rejected": 1, "baseline-failed": 2}[result["status"]]


if __name__ == "__main__":
    raise SystemExit(main())
