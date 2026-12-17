"""Read-only changed-track clearance witness, not board DRC or route acceptance."""
import argparse
import json
import math

from shapely.ops import nearest_points

from kicad_scene.pcb_model import load


def measure(baseline, candidate, *, layer, nets, minimum_mm):
    """Worst swept track-to-copper pair per net pair at one explicit threshold.

    Compare native geometry via the existing PCB model. Zones, unassigned
    copper, drill/edge rules, untouched pairs and connectivity are not checked.
    Supply a justified threshold; this does not resolve KiCad rule overrides.
    These witnesses are distances between the PCB model's represented shapes:
    round ends, curves and circular pads/vias can be tessellated, and the
    model can mark approximated shapes as bounded. Coordinates can be
    non-unique. Verify the actual board with native KiCad DRC.
    """
    nets = set(nets)
    if len(nets) < 2 or not math.isfinite(minimum_mm) or minimum_mm <= 0:
        raise ValueError("require at least two distinct nets and a positive finite threshold")

    def copper(board):
        return [obj for obj in board.copper_objects()
                if layer in obj.layers and obj.geometry is not None and obj.net
                and not obj.geometry.is_empty and obj.kind in ("track", "pad", "via")]

    old = {obj.id: obj for obj in copper(baseline)}
    objects = sorted(copper(candidate), key=lambda obj: obj.id)
    changed = [obj for obj in objects if obj.kind == "track" and obj.net in nets
               and (obj.id not in old or old[obj.id].kind != obj.kind
                    or old[obj.id].net != obj.net
                    or not obj.geometry.equals(old[obj.id].geometry))]
    missing = nets - {obj.net for obj in changed}
    if missing:
        raise ValueError("no changed tracks on " + layer + " for " + ", ".join(sorted(missing)))

    worst = {}
    for first in changed:
        for second in objects:
            if first.net == second.net:
                continue
            pair = tuple(sorted((first.net, second.net)))
            distance = first.geometry.distance(second.geometry)
            key = (distance, first.id, second.id)
            if pair not in worst or key < worst[pair][0]:
                worst[pair] = key, first, second

    if not worst:
        raise ValueError("no measurable foreign copper pairs on " + layer)

    witnesses = []
    for key, first, second in sorted(worst.values(), key=lambda row: row[0]):
        distance = key[0]
        points = nearest_points(first.geometry, second.geometry)
        witnesses.append({"items": [{"id": obj.id, "net": obj.net, "kind": obj.kind,
                                    "geometry_status": obj.status, "point_mm": [p.x, p.y]}
                                   for obj, p in zip((first, second), points)],
                          "clearance_mm": distance,
                          "below_threshold": distance < minimum_mm - 1e-9})
    return {"layer": layer, "minimum_mm": minimum_mm, "changed_tracks": len(changed),
            "witnesses": witnesses}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline")
    parser.add_argument("candidate")
    parser.add_argument("--layer", required=True)
    parser.add_argument("--net", required=True, action="append")
    parser.add_argument("--minimum-mm", required=True, type=float)
    args = parser.parse_args(argv)
    try:
        report = measure(load(args.baseline), load(args.candidate), layer=args.layer,
                         nets=args.net, minimum_mm=args.minimum_mm)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2))
    return int(any(witness["below_threshold"] for witness in report["witnesses"]))


if __name__ == "__main__":
    raise SystemExit(main())
