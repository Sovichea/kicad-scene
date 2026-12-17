"""Fail-closed check for declared native planes. Never synthesizes copper."""
from hashlib import sha256
import json
from pathlib import Path

from .. import pcb_model, sexpr
from .geometry import region_definition, shape

SCHEMA = "pcb-native-plane-intent/1"


def parse_intent(raw):
    if not isinstance(raw, dict) or set(raw) != {"schema", "planes"} or raw["schema"] != SCHEMA:
        raise ValueError(f"expected a {SCHEMA} intent containing planes")
    planes = raw["planes"]
    if not isinstance(planes, list) or not planes:
        raise ValueError("required planes must be a nonempty list")
    for z in planes:
        if (not isinstance(z, dict) or set(z) != {"role", "net", "layer", "zone_uuid"}
                or z["role"] not in ("reference", "power") or not isinstance(z["net"], str)
                or not z["net"].strip() or any(
                    z[k] is not None and (not isinstance(z[k], str) or not z[k].strip())
                    for k in ("layer", "zone_uuid"))):
            raise ValueError("each requirement needs role, net, layer and zone_uuid (null for a missing declaration)")
    if len({(z["role"], z["net"], z["layer"], z["zone_uuid"]) for z in planes}) != len(planes):
        raise ValueError("duplicate native plane requirements")
    return planes


def read_intent(path):
    return parse_intent(json.loads(Path(path).read_text(encoding="utf-8")))


def resolve_intent(board, explicit=None):
    carried = parse_intent(board["native_plane_intent"]) if "native_plane_intent" in board else None
    if carried is not None and explicit is not None and carried != explicit:
        raise ValueError("explicit plane intent differs from the carried route preparation declaration")
    return carried if carried is not None else explicit


def _review(planes, layers, nets, regions, *, require_fill=True):
    result = []
    for requirement in planes:
        row = dict(requirement)
        matching = [r for r in regions if r["net"] == row["net"] and
                    (row["layer"] is None or r["layer"] == row["layer"])]
        row["matching_declared_zone_count"] = len(matching)
        row["matching_zone_uuids"] = sorted({r["zone_uuid"] for r in matching})
        if row["net"] not in nets or (row["layer"] is not None and row["layer"] not in layers):
            row["status"] = "UNKNOWN_NET_OR_LAYER"
        elif row["zone_uuid"] is None or row["layer"] is None:
            row["status"] = "MISSING_APPROVED_ZONE_DECLARATION"
        else:
            selected = [r for r in matching if r["zone_uuid"] == row["zone_uuid"]]
            if len(selected) != 1:
                row["status"] = "DECLARED_ZONE_NOT_FOUND_OR_AMBIGUOUS"
            else:
                row["projection_region_id"] = selected[0]["id"]
                row["status"] = ("STORED_FILL_PRESENT" if selected[0]["stored"] else
                                 "REQUIRED_STORED_FILL_MISSING" if require_fill else "OUTLINE_PRESENT")
        result.append(row)
    ready = {"OUTLINE_PRESENT", "STORED_FILL_PRESENT"}
    return {
        "schema": "pcb-native-plane-intent-report/1",
        "status": "REVIEW_READY" if all(r["status"] in ready for r in result) else "BLOCKED",
        "requirements": result,
        "native_zone_instances": len(regions),
        "approval": False,
        "does_not_verify": ["fill freshness", "local return coverage", "plane connectivity",
                            "electrical qualification", "antenna assembly"],
    }


def review_projection(board, planes, *, require_fill=True):
    if (not isinstance(board, dict) or board.get("schema") != "pcb-geometry/1"
            or not all(isinstance(board.get(k), list) for k in ("regions", "layers", "nets"))
            or not isinstance(board.get("native_source"), dict)):
        raise ValueError("native plane check requires a prepared native pcb-geometry/1 snapshot")
    regions = []
    wanted = {p["zone_uuid"] for p in planes if p["zone_uuid"]}
    for r in board["regions"]:
        ident, layer = r["id"], r["layer"]
        matches = [u for u in wanted if ident in (u, f"{u}:{layer}")]
        if len(matches) > 1:
            raise ValueError("ambiguous native zone occurrence in routing projection")
        fills = r.get("fills", [])
        stored = (r.get("fill_status") == "stored" and bool(fills)
                  and all(f.get("layer", layer) == layer for f in fills))
        if stored:
            for f in fills:
                shape(f["shape"])  # invalid geometry fails closed
        regions.append({"id": ident, "zone_uuid": matches[0] if matches else ident,
                        "net": r["net"], "layer": layer, "stored": stored})
    return _review(planes, board["layers"], board["nets"], regions, require_fill=require_fill)


def review_native(path, planes):
    path = Path(path)
    source = path.read_bytes()
    board = pcb_model.load(path)
    tree = sexpr.parse(source.decode("utf-8"))
    if path.read_bytes() != source:
        raise ValueError("native board changed during plane review")
    raw = {}
    for z in sexpr.child_all(tree, "zone"):
        ident = sexpr.value(z, "uuid") or sexpr.value(z, "tstamp")
        if ident and ident in raw:
            raise ValueError("duplicate native zone UUID")
        if ident:
            raw[ident] = z
    regions = []
    for z in board.zones:
        if z.is_keepout or z.owner_footprint or z.id not in raw:
            continue
        for layer in z.layers:
            declared = [p for p in sexpr.child_all(raw[z.id], "filled_polygon")
                        if sexpr.value(p, "layer", z.layers[0] if len(z.layers) == 1 else "") == layer]
            filled = [p for l, p in zip(z.fill_layers, z.fills) if l == layer]
            stored = bool(declared) and len(filled) == len(declared) and all(
                g.is_valid and not g.is_empty and g.area > 0 for g in filled)
            regions.append({"id": z.id, "zone_uuid": z.id, "layer": layer, "net": z.net, "stored": stored})
    return dict(_review(planes, board.copper_layers, board.nets, regions),
                pcb_sha256=sha256(source).hexdigest())


def require_projection(board, planes, *, require_fill=True):
    report = review_projection(board, planes, require_fill=require_fill)
    if report["status"] == "BLOCKED":
        details = [f"{r['role']} {r['net']} on {r['layer'] or '(undeclared layer)'}: "
                   f"{r['status']} ({r['matching_declared_zone_count']} matching declared zones)"
                   for r in report["requirements"] if r["status"] not in ("OUTLINE_PRESENT", "STORED_FILL_PRESENT")]
        raise ValueError("required native plane check blocked: " + "; ".join(details))
    return report


def check_route_preservation(before, after, planes):
    source = require_projection(before, planes)
    result = require_projection(after, planes, require_fill=False)
    if "native_plane_intent" in before and resolve_intent(after) != planes:
        raise ValueError("routing dropped or changed the carried native plane declaration")
    a = {z["id"]: region_definition(z) for z in before["regions"]}
    b = {z["id"]: region_definition(z) for z in after["regions"]}
    for row in source["requirements"]:
        ident = row["projection_region_id"]
        if ident not in b or a[ident] != b[ident]:
            raise ValueError(f"required native plane definition changed during routing: {ident}")
    return dict(result, status="NATIVE_REFILL_AND_PLANE_REVIEW_PENDING")


def command(args):
    planes = read_intent(args.intent)
    p = Path(args.input)
    if p.suffix.lower() == ".json":
        data = p.read_bytes()
        board = json.loads(data)
        report = dict(review_projection(board, resolve_intent(board, planes)),
                      snapshot_sha256=sha256(data).hexdigest())
    elif p.suffix.lower() == ".kicad_pcb":
        report = review_native(p, planes)
    else:
        raise ValueError("native plane check expects a prepared JSON snapshot or exact refilled .kicad_pcb")
    payload = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if args.output:
        with Path(args.output).open("x", encoding="utf-8") as f:
            f.write(payload)
    else:
        print(payload, end="")
    return 2 if report["status"] == "BLOCKED" else 0
