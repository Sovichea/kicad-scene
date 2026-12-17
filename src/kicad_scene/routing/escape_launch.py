"""Opt-in, bounded grouped launch generation. Never complete routing."""

from __future__ import annotations

from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from shapely.geometry import Point

from .. import constraint_bundle, drc, pcb_model, sexpr
from ..track_geometry import track_centerline
from . import escape_fit
from .geometry import positive

SCHEMA = "pcb-escape-launch/1"
REPORT = "pcb-escape-launch-candidate/1"
TOL = 1e-6


def _add(a, u, du, v, dv):
    return [round(a[i] + u[i] * du + v[i] * dv, 6) for i in range(2)]


def _positional_site(members, outward):
    """Derive a cardinal common-row pitch, preserving natural axis order."""
    directions = {"west": (-1, 0), "east": (1, 0), "south": (0, 1), "north": (0, -1)}
    if outward not in directions:
        raise ValueError("a cardinal native handoff direction is required")
    u = directions[outward]
    v = (-u[1], u[0])
    normal = [sum(p.at[i] * u[i] for i in range(2)) for p in members]
    line = sorted(sum(p.at[i] * v[i] for i in range(2)) for p in members)
    steps = [b - a for a, b in zip(line, line[1:])]
    pitch = steps[0]
    if (max(normal) - min(normal) > TOL or not .1 <= pitch <= 1.3 or
            max(steps) - min(steps) > TOL):
        raise ValueError("launch group must be an equally spaced cardinal pad row")
    return u, v, pitch


def _clearance(resolver, a, b, layer, floor):
    effective = [
        resolver.clearance(x.net, y.net, layer, drc._context(x, resolver, layer, y),
                           project_clearance=getattr(y, "local_clearance", None))
        for x, y in ((a, b), (b, a))
    ]
    return max([floor] + [value.value for value in effective if value is not None])


def _candidate_geometry(board, resolver, rows, front, inner, width, diameter, drill, clearance):
    """Test all members jointly, including other copper and physical holes."""
    copper = []
    bores = []
    for row in rows:
        pad, origin, at, handoff = row["pad"], row["origin"], row["via"], row["handoff"]
        net = pad.net
        def segment(a, b, layer):
            obj = pcb_model.Track(row["number"], net, layer, width, None)
            geom = track_centerline(dict(a=a, b=b))
            return (layer, obj, geom, width / 2, pad.id)
        copper.append(segment(origin, at, front))
        copper.append(segment(at, handoff, inner))
        via = pcb_model.Via(row["number"], net, tuple(at), diameter, drill, (front, inner), None, None)
        site = Point(at)
        copper.extend((layer, via, site, diameter / 2, None) for layer in (front, inner))
        bores.append((via, site))
    for i, (layer, a, geom, rad, own_pad) in enumerate(copper):
        for obj in board.copper_objects():
            if layer not in obj.layers or obj.id == own_pad and layer == front:
                continue
            # No unintended physical contacts, even on an already named net.
            gap = geom.distance(obj.geometry) - rad
            required = _clearance(resolver, a, obj, layer, clearance)
            if gap <= required + TOL:
                return "existing copper clearance"
        for other_layer, obj, other, other_rad, _ in copper[:i]:
            if layer == other_layer and a.net != obj.net:
                gap = geom.distance(other) - rad - other_rad
                if gap <= _clearance(resolver, a, obj, layer, clearance) + TOL:
                    return "group copper clearance"
    for i, (via, p) in enumerate(bores):
        for hole in board.holes:
            effective = resolver.minimum("hole_to_hole", layer=front, net=via.net)
            required = max(clearance, effective.value if effective else 0)
            if hole.geometry is None:
                return "unsupported existing drill geometry"
            if p.distance(hole.geometry) - drill / 2 <= required + TOL:
                return "existing drill clearance"
        for _, q in bores[:i]:
            effective = resolver.minimum("hole_to_hole", layer=front, net=via.net)
            required = max(clearance, effective.value if effective else 0)
            if p.distance(q) - drill <= required + TOL:
                return "group drill clearance"
    return None


def _native_copper_dimension(value):
    value = positive(value)
    if round(value, 6) != value:
        raise ValueError("native copper dimensions must be representable to 0.000001 mm")
    return value


def _paths(board, resolver, members, spec):
    via = spec["via"]
    escape_fit._fields(via, ("type", "span", "diameter_mm", "drill_mm"))
    if via["type"] != "micro":
        raise ValueError("bounded generator currently supports only explicit adjacent-layer microvia technology")
    span = escape_fit._span(board, via)
    front, inner = via["span"]
    if front != board.copper_layers[0] or len(span) != 2 or inner == board.copper_layers[-1]:
        raise ValueError("bounded generator supports F.Cu to its adjacent inner layer only")
    if any(p.layers != (front,) or p.shape != "circle" or p.status != "exact" or any(p.drill_offset)
           for p in members):
        raise ValueError("only exact, aligned front circular SMD source pads are supported")
    width = _native_copper_dimension(spec["trace_width_mm"])
    clearance = positive(spec["clearance_mm"])
    diameter = _native_copper_dimension(via["diameter_mm"])
    drill = _native_copper_dimension(via["drill_mm"])
    if drill >= diameter:
        raise ValueError("microvia drill must be smaller than its land")
    u, v, pitch = _positional_site(members, spec["outward"])
    # Handoff is derived from the pad row, two pitches outward. Search a
    # fixed, relatively small half-pitch interstitial pattern, never relax size.
    rejected = {}
    for d, sideways in product((pitch / 2, -pitch / 2), (pitch / 2, -pitch / 2)):
        rows = []
        fit_spec = dict(schema=escape_fit.SCHEMA, ref=spec["ref"], track_checks=[], via_checks=[])
        for pad in members:
            site = _add(pad.at, u, d, v, sideways)
            handoff = _add(pad.at, u, pitch * 2, v, sideways)
            rows.append(dict(pad=pad, number=pad.number, origin=list(pad.at), via=site, handoff=handoff))
            fit_spec["track_checks"].append(dict(id=f"{pad.number}-trace", pad=pad.number,
                layer=front, points=[list(pad.at), site], width_mm=width, clearance_mm=clearance))
            fit_spec["via_checks"].append(dict(id=f"{pad.number}-via", pad=pad.number,
                at=site, types=[dict(via, id="declared-microvia")], clearance_mm=clearance))
        fit = escape_fit.inspect(board, resolver, fit_spec)
        if fit["status"] != "local-fit":
            reason = f"pad/edge fit: {fit['status']}"
        else:
            reason = _candidate_geometry(board, resolver, rows, front, inner, width, diameter, drill, clearance)
        if reason:
            rejected[reason] = rejected.get(reason, 0) + 1
            continue
        # Check destination-layer width/rules and board boundaries directly;
        # it has no package pads, so the local pad-field tool cannot qualify it.
        for row in rows:
            obj = pcb_model.Track(row["number"], row["pad"].net, inner, width, None)
            line = track_centerline(dict(a=row["via"], b=row["handoff"]))
            failures, incomplete = escape_fit._board_limits(board, resolver, line, width / 2, inner, obj, "tracks")
            context = drc._context(obj, resolver, inner)
            minimum = resolver.minimum("track_width", layer=inner, net=obj.net, context=context)
            if (failures or incomplete or (minimum and width < minimum.value - TOL) or
                    any(w > width + TOL for w, _, _ in escape_fit._conditional_limits(
                        resolver, "track_width", inner, context, "min")) or
                    any(w < width - TOL for w, _, _ in escape_fit._conditional_limits(
                        resolver, "track_width", inner, context, "max"))):
                reason = "destination-layer track constraint"
                break
        if reason:
            rejected[reason] = rejected.get(reason, 0) + 1
            continue
        yield rows, fit, pitch, {"normal_mm": d, "along_row_mm": sideways}, dict(rejected)
    yield None, None, pitch, None, rejected


def _rules_hashes(source):
    return {p.name: sha256(p.read_bytes()).hexdigest()
            for p in (source.with_suffix(".kicad_pro"), source.with_suffix(".kicad_dru")) if p.is_file()}


def propose(input_path, spec):
    """Return the first locally collision-screened complete launch bank."""
    input_path = Path(input_path)
    if input_path.suffix != ".kicad_pcb":
        raise ValueError("a modern native .kicad_pcb is required")
    escape_fit._fields(spec, ("schema", "ref", "pads", "net_class", "outward",
                             "trace_width_mm", "clearance_mm", "via"))
    if spec["schema"] != SCHEMA:
        raise ValueError("unsupported grouped-launch schema")
    if any(not isinstance(spec[name], str) or not spec[name].strip()
           for name in ("ref", "net_class", "outward")):
        raise ValueError("reference, net class and outward direction require nonempty strings")
    names = spec["pads"]
    if (not isinstance(names, list) or not 2 <= len(names) <= 8 or
            any(not isinstance(p, str) or not p for p in names) or len(set(names)) != len(names)):
        raise ValueError("declare two to eight distinct pads in an atomic bank")
    raw = input_path.read_bytes()
    rules = _rules_hashes(input_path)
    if input_path.with_suffix(".kicad_pro").name not in rules:
        raise ValueError("bounded launch requires the unchanged native .kicad_pro")
    board, resolver = constraint_bundle.resolver_context(input_path)
    if any(not area.is_keepout for area in board.zones):
        raise ValueError("bounded launch requires a placed-only working board without conductive zones")
    if input_path.read_bytes() != raw or rules != _rules_hashes(input_path):
        raise ValueError("native source changed while reading")
    members = []
    for name in names:
        match = [p for p in board.pads if p.part == spec["ref"] and p.number == name and p.terminal]
        actual_classes = ((resolver.netclass_members(match[0].net) or ("Default",)) if len(match) == 1 else ())
        if actual_classes != (spec["net_class"],):
            raise ValueError(f"expected one pad in exactly the declared native class: {spec['ref']}.{name}")
        members.append(match[0])
    if len({p.net for p in members}) != len(members):
        raise ValueError("each bank member must have a separately named native net")
    rows, fit, pitch, offset, rejected = next(_paths(board, resolver, members, spec))
    report = dict(schema=REPORT, scope="one local group; not destination connectivity",
                  status="proposed-local-launch" if rows else "no-local-launch",
                  source_sha256=sha256(raw).hexdigest(), source_rules_sha256=rules,
                  ref=spec["ref"], pad_pitch_mm=pitch, offset=offset, rejected_options=rejected,
                  trace_width_mm=spec["trace_width_mm"], clearance_mm=spec["clearance_mm"],
                  via_technology=spec["via"], pad_fit=fit,
                  qualification_required=["native KiCad DRC with unmodified project and rules",
                      "native pad/via/handoff connectivity per group member",
                      "later route to destinations; return-path, SI and fabrication validation"])
    report["members"] = [dict(pad=row["number"], net=row["pad"].net, origin=row["origin"],
                              via=row["via"], handoff=row["handoff"]) for row in rows or []]
    return report


def materialize_candidate(input_path, output_path, spec):
    """Write additive, scratch-only native candidate; never overwrite."""
    return _write_candidate(Path(input_path), Path(output_path), propose(input_path, spec))


def _write_candidate(src, out, report):
    if src.name != out.name or src.resolve() == out.resolve() or out.exists() or out.is_symlink():
        raise ValueError("use a new scratch board file with the same basename as the source")
    if report["status"] != "proposed-local-launch":
        raise ValueError("no positive atomic launch candidate")
    raw = src.read_bytes()
    if sha256(raw).hexdigest() != report["source_sha256"]:
        raise ValueError("source changed during candidate generation")
    if (_rules_hashes(src) != report["source_rules_sha256"] or
            _rules_hashes(out) != report["source_rules_sha256"]):
        raise ValueError("the scratch directory requires byte-identical native rule/project files")
    scan = sexpr.parse(raw.decode("utf-8"))
    nets = {str(x[2]): str(x[1]) for x in sexpr.child_all(scan, "net") if len(x) >= 3}
    serial = lambda n: format(n, ".6f").rstrip("0").rstrip(".") or "0"
    point = lambda xy: " ".join(serial(n) for n in xy)
    width = serial(report["trace_width_mm"])
    tech = report["via_technology"]
    front, inner = tech["span"]
    objects = []
    for member in report["members"]:
        net = nets.get(member["net"], json.dumps(member["net"], ensure_ascii=False))
        def identity(kind):
            seed = f"{report['source_sha256']}:{report['ref']}:{member['pad']}:{kind}:{member['via']}"
            return str(uuid5(NAMESPACE_URL, seed))
        def segment(a, z, layer, kind):
            return (f'(segment (start {point(a)}) (end {point(z)}) (width {width}) '
                    f'(layer "{layer}") (net {net}) (uuid "{identity(kind)}"))')
        objects.extend((
            segment(member["origin"], member["via"], front, "launch"),
            f'(via micro (at {point(member["via"])}) (size {serial(tech["diameter_mm"])}) '
            f'(drill {serial(tech["drill_mm"])}) (layers "{front}" "{inner}") '
            f'(net {net}) (uuid "{identity("microvia")}"))',
            segment(member["via"], member["handoff"], inner, "handoff"),
        ))
    end = len(raw.rstrip()) - 1
    if raw[end:end + 1] != b")":
        raise ValueError("cannot append to a malformed native board")
    payload = raw[:end] + ("\n  " + "\n  ".join(objects) + "\n").encode("utf-8") + raw[end:]
    # Complete shape/graph validation remains an independent native gate.
    sexpr.parse(payload.decode("utf-8"))
    with out.open("xb") as stream:
        stream.write(payload)
    return dict(report, candidate_sha256=sha256(payload).hexdigest(), added_native_objects=len(objects))
