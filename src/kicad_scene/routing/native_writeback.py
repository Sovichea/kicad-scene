"""Append prepared routing copper to an exact, authoritative native source."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from uuid import NAMESPACE_URL, UUID, uuid5

from .. import pcb_export, sexpr
from .geometry import region_definition, validate
from .native_input import prepare_native

MUTABLE = ("tracks", "vias", "regions")


def _same(a, b):
    """Allow equal numeric encodings against a fresh typed source projection."""
    if type(a) in (int, float) and type(b) in (int, float):
        return a == b
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(v, b[k]) for k, v in a.items())
    if isinstance(a, list):
        return len(a) == len(b) and all(_same(x, y) for x, y in zip(a, b))
    return a == b


def _check_sidecars(source, output):
    if output.name != source.name or source.parent == output.parent or output.exists():
        raise ValueError("writeback requires a new .kicad_pcb with the same filename in a separate copied project")
    for suffix in (".kicad_pro", ".kicad_sch", ".kicad_dru"):
        original = source.with_suffix(suffix)
        copy = output.with_suffix(suffix)
        if original.exists() != copy.exists() or original.exists() and original.read_bytes() != copy.read_bytes():
            raise ValueError(f"writeback companion {suffix} must match the source bytes exactly")
    for name in ("sym-lib-table", "fp-lib-table"):
        original, copy = source.parent / name, output.parent / name
        if original.exists() != copy.exists() or original.exists() and original.read_bytes() != copy.read_bytes():
            raise ValueError(f"writeback requires the exact original {name}")


def _append_only(source, routed):
    fixed = set(source) | set(routed)
    for k in sorted(fixed - set(MUTABLE) - {"native_plane_intent"}):
        # Older valid projections sometimes omitted the new empty field.
        default = [] if k == "pour_exclusions" else None
        if (k != "pour_exclusions" and (k not in source or k not in routed)
                or not _same(source.get(k, default), routed.get(k, default))):
            raise ValueError(f"native source projection differs in {k}; re-prepare and route without changing it")
    delta = {}
    for k in MUTABLE:
        src, dest = ({t["id"]: t for t in s[k]} for s in (source, routed))
        if not src.keys() <= dest.keys() or any(
            not _same(region_definition(t), region_definition(dest[i])) if k == "regions"
            else not _same(t, dest[i]) for i, t in src.items()
        ):
            raise ValueError(f"native writeback only appends; existing {k} changed or were removed")
        delta[k] = [r for r in routed[k] if r["id"] not in src]
    return delta


def _q(value):
    return json.dumps(value, ensure_ascii=False)


def _num(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("native copper dimension must be numeric")
    ret = pcb_export._num(value)
    if not ret or abs(float(ret) - value) > 1e-9:
        raise ValueError("native copper coordinate or size exceeds KiCad precision")
    return ret


def _at(point):
    return " ".join(_num(x) for x in point)


def _net_encoding(tree):
    """Prefer the source's exact numeric table; otherwise support native 10 names."""
    rows = sexpr.child_all(tree, "net")
    if rows:
        if any(len(row) != 3 or not row[1].isdigit() for row in rows):
            raise ValueError("unsupported native net table")
        number = {name: code for _, code, name in rows}
        if len(number) != len(rows) or len(set(number.values())) != len(number):
            raise ValueError("ambiguous native net table")
        return lambda name: number[name]
    if sexpr.value(tree, "version") != "20260206":
        raise ValueError("writeback supports explicit legacy numeric nets or KiCad 10 named nets")
    return _q


def _zone(row, header):
    fixed = region_definition(row)
    keys = {"id", "net", "layer", "shape", "name", "priority", "connect_pads", "pad_connection",
            "connect_clearance", "thermal_gap", "thermal_bridge_width", "min_thickness",
            "island_removal_mode", "island_removal_area_threshold"}
    if fixed.keys() - keys:
        raise ValueError("unsupported new native zone settings: " + ", ".join(sorted(fixed.keys()-keys)))
    shape = fixed["shape"]
    if (shape.get("kind") != "polygon" or set(shape)-{"kind", "outer", "holes"}
            or shape.get("holes")):
        raise ValueError("new native zones require a simple, hole-free polygon")
    connection = {0:"no", 1:"", 2:"yes", 3:"thru_hole_only"}.get(fixed.get("pad_connection", 1))
    declared = fixed.get("connect_pads","")
    if (connection is None or not isinstance(declared, str)
            or declared not in ("", connection, {1:"thermal", 2:"solid"}.get(fixed.get("pad_connection", 1)))):
        raise ValueError("conflicting native zone pad connection settings")
    mode = fixed.get("island_removal_mode",0)
    priority = fixed.get("priority",0)
    if type(mode) is not int or mode not in (0,1,2) or type(priority) is not int or priority < 0:
        raise ValueError("unsupported native zone priority/island mode")
    clearance, thickness, gap, bridge, area = [
        fixed.get(k, default) for k, default in (
            ("connect_clearance",.2), ("min_thickness",.2), ("thermal_gap",.3),
            ("thermal_bridge_width",.3), ("island_removal_area_threshold",0)) ]
    if any(type(v) not in (int,float) for v in (clearance,thickness,gap,bridge,area)) or (
            min(clearance, gap, area) < 0 or min(thickness, bridge) <= 0):
        raise ValueError("invalid native zone dimensions")
    pts = " ".join(f"(xy {_at(p)})" for p in shape["outer"])
    connect = (connection + " ") if connection else ""
    name = f' (name {_q(fixed["name"])})' if fixed.get("name") else ""
    priority_text = f" (priority {priority})" if priority else ""
    island_threshold = f" (island_removal_area_threshold {_num(area)})" if area else ""
    return (f"(zone {header}{name} (hatch edge 0.5){priority_text} "
            f"(connect_pads {connect}(clearance {_num(clearance)})) "
            f"(min_thickness {_num(thickness)}) (fill (thermal_gap {_num(gap)}) "
            f"(thermal_bridge_width {_num(bridge)}) (island_removal_mode {mode}){island_threshold})"
            f" (polygon (pts {pts})))")


def writeback(snapshot, native_source, output, *, required_planes=None, **prepare_options):
    """Write an add-only candidate; native refill, DRC and parity remain required."""
    native_source, output = Path(native_source).resolve(), Path(output).resolve()
    if native_source.suffix.lower() != ".kicad_pcb":
        raise ValueError("writeback source must be the original native .kicad_pcb")
    _check_sidecars(native_source, output)
    raw = native_source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    data = json.loads(Path(snapshot).read_text(encoding="utf-8"))
    if not isinstance(data,dict) or not isinstance(data.get("native_source"),dict) or data["native_source"].get("sha256")!=digest:
        raise ValueError("native source SHA-256 does not match the prepared snapshot")
    validate(data)
    fresh = prepare_native(native_source, **prepare_options)
    if (not data.get("constraints_fingerprint") or
            data["constraints_fingerprint"] != fresh.get("constraints_fingerprint")):
        raise ValueError("stale native constraints fingerprint; compare the actual project rules and re-prepare")
    delta = _append_only(fresh, data)
    plane_status = {}
    if required_planes is not None or "native_plane_intent" in data:
        from .plane_intent import check_route_preservation, resolve_intent
        required_planes = resolve_intent(data, required_planes)
        plane_status["native_plane_intent"] = check_route_preservation(fresh, data, required_planes)
    text = raw.decode("utf-8")
    tree = sexpr.parse(text)
    net_encoding = _net_encoding(tree)
    reserved = {str(node[1]) for tag in ("uuid","tstamp") for node in sexpr.iter_nodes(tree, tag) if len(node)==2}
    lines = []
    for kind, items in delta.items():
        for row in items:
            try:
                ident = str(UUID(row["id"]))
            except ValueError:
                ident = str(uuid5(NAMESPACE_URL, f"kicad-scene-native-writeback:{digest}:{kind}:{row['id']}"))
            if ident in reserved:
                raise ValueError("added copper UUID collides with existing native content")
            reserved.add(ident)
            try:
                net = f'(net {net_encoding(row["net"])}) (uuid "{ident}")'
            except KeyError as exc:
                raise ValueError("added copper net is absent from native net table") from exc
            if kind == "tracks":
                if set(row) != {"id","net","layer","a","b","width_mm"}:
                    raise ValueError("writeback supports plain straight new tracks only")
                lines.append(f'(segment (start {_at(row["a"])}) (end {_at(row["b"])}) '
                             f'(width {_num(row["width_mm"])}) (layer {_q(row["layer"])}) {net})')
            elif kind == "vias":
                if (set(row) != {"id","net","layers","at","diameter_mm","drill_mm"}
                        or row["layers"] != fresh["layers"]):
                    raise ValueError("writeback supports plain full-stack new vias only")
                outer = " ".join(_q(layer) for layer in (row["layers"][0],row["layers"][-1]))
                lines.append(f'(via (at {_at(row["at"])}) (size {_num(row["diameter_mm"])}) '
                             f'(drill {_num(row["drill_mm"])}) (layers {outer}) {net})')
            else:
                name = f' (net_name {_q(row["net"])})' if sexpr.child_all(tree, "net") else ""
                lines.append(_zone(row, f'{net}{name} (layer {_q(row["layer"])})'))
    close = pcb_export._root_end(text)
    newline = "\r\n" if "\r\n" in text else "\n"
    result = text[:close] + "".join(f"\t{line}{newline}" for line in lines) + text[close:]
    parsed = sexpr.parse(result)
    if parsed[:len(tree)] != tree or len(parsed) != len(tree)+len(lines):
        raise ValueError("writeback did not preserve all original native objects")
    _check_sidecars(native_source, output)
    if native_source.read_bytes() != raw:
        raise ValueError("native source changed during writeback")
    with output.open("xb") as f:
        f.write(result.encode("utf-8"))
    return {"output":str(output), "native_source_sha256":digest,
            "constraints_fingerprint":fresh["constraints_fingerprint"],
            "added":{k:len(v) for k,v in delta.items()}, "native_refill_and_drc_required":True, **plane_status}
