"""Read-only local pad-field screening for explicit BGA escape candidates."""

from math import isfinite

from shapely.geometry import LineString, Point

from .. import constraint_bundle, drc, manufacturer, pcb_model
from .geometry import positive, xy

SCHEMA = "pcb-escape-fit/1"
REPORT = "pcb-escape-fit-report/1"
TOL = 1e-8


def _fields(obj, required, optional=()):
    if not isinstance(obj, dict) or not set(required) <= set(obj) or set(obj) - set(required) - set(optional):
        raise ValueError("escape-fit expected " + ", ".join(required) + "; optional: " + ", ".join(optional))


def _name(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("invalid escape-fit identity")
    return value


def _status(failed, unsupported, margin):
    if failed:
        return "does-not-fit"
    if unsupported:
        return "unsupported"
    return "tight-fit" if margin <= TOL else "local-fit"


def _conditional_limits(resolver, kind, layer, context, key):
    """Find unresolved bounds without interpreting an unknown native predicate."""
    values = []
    for rule in resolver.rules:
        value = rule.get(key)
        if rule.get("kind") != kind or not isinstance(value, (int, float)):
            continue
        scope = rule.get("layer")
        if scope and scope not in (layer, "outer" if layer in ("F.Cu", "B.Cu") else "inner"):
            continue
        condition = rule.get("condition")
        applies = manufacturer.Condition(condition).evaluate(context) if condition else True
        if applies is not False:
            values.append((value, applies, rule.get("name") or kind))
    return values


def _board_limits(board, resolver, center, radius, layer, target, kind):
    failures, unsupported = [], []
    if board.outline is None or not board.outline_closed:
        unsupported.append("native board outline not available for edge check")
    else:
        edge = resolver.minimum("edge_clearance", layer=layer, net=target.net,
                                context=drc._context(target, resolver, layer))
        distance = center.distance(board.outline.boundary)
        if not board.outline.covers(center) or distance + TOL < radius + (edge.value if edge else 0):
            failures.append(f"requested copper violates board outline or edge clearance on {layer}")
    for zone in board.zones:
        if layer not in zone.layers or zone.keepout.get(kind) != "not_allowed":
            continue
        if zone.outline is None or zone.status != "exact":
            unsupported.append(f"unsupported hard {kind} keepout geometry on {layer}")
        elif center.distance(zone.outline) <= radius + TOL:
            failures.append(f"requested copper intersects a hard {kind} keepout on {layer}")
    return failures, unsupported


def _spacing(bounds, dimension):
    """Convert radial centerline distances to a candidate diameter/width budget."""
    if not bounds:
        return {}
    pad, layer, distance, clearance, requested = min(
        bounds, key=lambda item: (item[2] - item[3] - item[4] / 2, item[1], item[0].number, item[0].id)
    )
    radial_margin = distance - clearance - requested / 2
    tied_pads = sorted({candidate.number for candidate, candidate_layer, d, c, size in bounds
                        if candidate_layer == layer and abs(d - c - size / 2 - radial_margin) <= TOL})
    limit = max(0.0, 2 * (distance - clearance))
    return {
        "limiting_pad": pad.number, "limiting_pads": tied_pads, "limiting_layer": layer,
        "limiting_pad_net": pad.net,
        "local_copper_gap_mm": round(distance - requested / 2, 9),
        "required_clearance_mm": clearance,
        f"maximum_{dimension}_mm": round(limit, 9),
        "minimum_radial_margin_mm": round(radial_margin, 9),
        "shortage_mm": round(max(0.0, requested - limit), 9),
        "required_dimension_at_limit_mm": requested,
    }


def _bounds(centerline, participants, source, target, resolver, layer, floor, requested, *, via=False):
    bounds, reasons = [], []
    for pad in participants:
        if layer not in pad.layers or pad.pad_type == "np_thru_hole":
            continue  # Dedicated drill checks are outside this pad-copper screen.
        if not via and (pad is source or pad.net is not None and pad.net == source.net):
            continue  # Authorized same-net trace contact, not a via-in-pad waiver.
        if pad.geometry is None or pad.status != "exact" or pad.shape == "custom":
            reasons.append(f"unsupported pad copper geometry: {pad.part}.{pad.number} on {layer}")
            continue
        if pad.shape == "circle" and pad.size[0] == pad.size[1]:
            copper_at = tuple(a + offset for a, offset in zip(pad.at, pad.drill_offset))
            distance = max(0.0, centerline.distance(Point(copper_at)) - pad.size[0] / 2)
        else:
            distance = centerline.distance(pad.geometry)
            # Canonical rounded polygons approximate true copper to a finite
            # tessellation. Bias inward by 1 µm for a conservative fit screen.
            if pad.shape in {"oval", "roundrect"}:
                distance = max(0.0, distance - max(0.001, max(pad.size) * 0.001))
        if via and pad.net == source.net:
            clearance = floor
        else:
            values, unknown = [], []
            for a, b in ((target, pad), (pad, target)):
                context = drc._context(a, resolver, layer, b)
                rule = resolver.clearance(a.net, b.net, layer, context, project_clearance=pad.local_clearance)
                if rule is not None:
                    values.append(rule.value)
                unknown.extend((value, name) for value, known, name in
                               _conditional_limits(resolver, "clearance", layer, context, "min") if known is None)
            if not values and floor is None:
                reasons.append(f"no clearance available: {pad.part}.{pad.number} on {layer}")
                continue
            clearance = max(0.0, floor or 0.0, *values)
            for value, name in unknown:
                if value > clearance + TOL and distance - requested / 2 < value - TOL:
                    reasons.append(f"could not resolve conditional clearance '{name}' for {pad.part}.{pad.number} on {layer}")
        bounds.append((pad, layer, distance, clearance or 0.0, requested))
    return bounds, sorted(set(reasons))


def _track(item, source, participants, board, resolver):
    _fields(item, ("id", "pad", "layer", "points", "width_mm"), ("clearance_mm",))
    layer = item["layer"]
    if layer not in board.copper_layers:
        raise ValueError("unknown copper layer in track check")
    if not isinstance(item["points"], list) or len(item["points"]) != 2:
        raise ValueError("track check requires exactly two XY points in board mm")
    a, b = map(xy, item["points"])
    if a == b:
        raise ValueError("track check points must be distinct")
    line = LineString([a, b])
    width = positive(item["width_mm"])
    floor = positive(item["clearance_mm"], zero=True) if "clearance_mm" in item else None
    target = pcb_model.Track(item["id"], source.net, layer, width, None)
    bounds, unsupported = _bounds(line, participants, source, target, resolver, layer, floor, width)
    rule_args = dict(layer=layer, net=source.net, context=drc._context(target, resolver, layer))
    minimum = resolver.minimum("track_width", **rule_args)
    maxima = _conditional_limits(resolver, "track_width", layer, rule_args["context"], "max")
    maximum = min((value for value, known, _ in maxima if known), default=None)
    unknown = _conditional_limits(resolver, "track_width", layer, rule_args["context"], "min")
    for value, known, name in unknown:
        if known is None and width < value - TOL:
            unsupported.append(f"could not resolve conditional minimum track width '{name}'")
    for value, known, name in maxima:
        if known is None and width > value + TOL:
            unsupported.append(f"could not resolve conditional maximum track width '{name}'")
    nominal = resolver.nominal_routing(source.net).get("track_width")
    chosen = _spacing(bounds, "width")
    reasons, check_unknown = _board_limits(board, resolver, line, width / 2, layer, target, "tracks")
    unsupported.extend(check_unknown)
    if minimum and width < minimum.value - TOL:
        reasons.append("requested width is below the effective hard minimum")
    if maximum is not None and width > maximum + TOL:
        reasons.append("requested width exceeds the effective hard maximum")
    if chosen.get("shortage_mm", 0) > TOL:
        reasons.append("requested width exceeds pad-field capacity")
    if not bounds:
        unsupported.append(f"no measurable foreign copper from the selected footprint on {layer}")
    return {
        "kind": "track", "id": item["id"], "pad": source.number, "layer": layer, "points": item["points"],
        "net": source.net, "net_class": resolver.netclass_for(source.net)[0],
        "requested_width_mm": width, "native_class_nominal_width_mm": nominal,
        "hard_minimum_width_mm": minimum.value if minimum else None,
        "hard_maximum_width_mm": maximum,
        "local_capacity_below_hard_minimum": bool(
            minimum and chosen.get("maximum_width_mm", minimum.value) < minimum.value - TOL),
        "status": _status(reasons, unsupported, chosen.get("minimum_radial_margin_mm", 0)),
        "failures": reasons, "unsupported": unsupported, **chosen,
    }


def _span(board, option):
    kind = option["type"]
    if kind not in {"micro", "blind", "buried", "through"}:
        raise ValueError("via type must be micro, blind, buried or through")
    span = option["span"]
    ls = board.copper_layers
    if not isinstance(span, list) or len(span) != 2 or any(layer not in ls for layer in span):
        raise ValueError("via span requires two distinct native copper layers in stack order")
    start, end = (ls.index(layer) for layer in span)
    if start >= end:
        raise ValueError("via span requires two distinct native copper layers in stack order")
    outers = int(start == 0) + int(end == len(ls) - 1)
    if ((kind == "through" and outers != 2) or (kind == "blind" and outers != 1) or
        (kind == "buried" and outers) or (kind == "micro" and (end != start + 1 or outers == 2))):
        raise ValueError(f"invalid {kind} span in the native copper stack")
    return ls[start:end + 1]


def _via_option(item, option, source, participants, board, resolver):
    _fields(option, ("id", "type", "span", "diameter_mm", "drill_mm"), ("layer_diameters_mm",))
    _name(option["id"])
    layers = _span(board, option)
    diameter = positive(option["diameter_mm"])
    drill = positive(option["drill_mm"])
    lands = option.get("layer_diameters_mm", {})
    if not isinstance(lands, dict) or not set(lands) <= set(layers):
        raise ValueError("via lands may only be set on layers in the declared span")
    actual = {layer: positive(lands.get(layer, diameter)) for layer in layers}
    if min(actual.values()) <= drill:
        raise ValueError("via drill must be smaller than every declared copper land")
    floor = positive(item["clearance_mm"], zero=True) if "clearance_mm" in item else None
    at = xy(item["at"])
    point = Point(at)
    target = pcb_model.Via(item["id"], source.net, tuple(at), diameter, drill, layers, None, None)
    bounds, unsupported, failures = [], [], []
    for layer in layers:
        b, u = _bounds(point, participants, source, target, resolver, layer, floor, actual[layer], via=True)
        bounds.extend(b)
        unsupported.extend(u)
        edge_failures, edge_unknown = _board_limits(board, resolver, point, actual[layer] / 2, layer, target, "vias")
        failures.extend(edge_failures)
        unsupported.extend(edge_unknown)
    chosen = _spacing(bounds, "diameter")
    if chosen.get("shortage_mm", 0) > TOL:
        failures.append("requested via land exceeds pad-field capacity")
    if any(p.geometry is not None and p.geometry.distance(point) < actual[layer] / 2 - TOL
           for p, layer, *_ in bounds):
        failures.append("via land would overlap footprint pad copper; no via-in-pad waiver")
    if not bounds:
        unsupported.append("no measurable footprint pad copper in the declared via span")
    return {
        "id": option["id"], "type": option["type"], "span": option["span"], "layers": list(layers),
        "requested_diameter_mm": diameter, "requested_drill_mm": drill,
        "requested_layer_diameters_mm": actual, "status": _status(
            failures, unsupported, chosen.get("minimum_radial_margin_mm", 0)),
        "failures": failures, "unsupported": sorted(set(unsupported)), **chosen,
    }


def _via(item, source, participants, board, resolver):
    _fields(item, ("id", "pad", "at", "types"), ("clearance_mm",))
    if not isinstance(item["types"], list) or not item["types"]:
        raise ValueError("via check requires at least one explicit allowed type")
    options = [_via_option(item, option, source, participants, board, resolver) for option in item["types"]]
    if len({o["id"] for o in options}) != len(options):
        raise ValueError("duplicate via option identity")
    statuses = {o["status"] for o in options}
    status = next(s for s in ("local-fit", "tight-fit", "unsupported", "does-not-fit") if s in statuses)
    return {"kind": "via", "id": item["id"], "at": item["at"], "pad": source.number,
            "net": source.net, "net_class": resolver.netclass_for(source.net)[0],
            "status": status, "options": options}


def diagnose(input_path, spec):
    """Read native placement and effective constraints without rewriting them."""
    board, resolver = constraint_bundle.resolver_context(input_path)
    return inspect(board, resolver, spec)


def inspect(board, resolver, spec):
    """Inspect a specific footprint and supplied local sites, not route feasibility."""
    _fields(spec, ("schema", "ref"), ("track_checks", "via_checks"))
    if spec["schema"] != SCHEMA:
        raise ValueError("unsupported escape-fit schema")
    ref = _name(spec["ref"])
    if sum(part["id"] == ref for part in board.parts) != 1:
        raise ValueError(f"missing or ambiguous footprint: {ref}")
    candidates = [p for p in board.pads if p.part == ref]
    checks = []
    for key, fn in (("track_checks", _track), ("via_checks", _via)):
        items = spec.get(key, [])
        if not isinstance(items, list):
            raise ValueError(f"{key} must be a list")
        for item in items:
            if not isinstance(item, dict):
                raise ValueError("escape-fit check must be an object")
            _name(item.get("id"))
            number = _name(item.get("pad"))
            source = [p for p in candidates if p.number == number]
            if len(source) != 1 or not source[0].terminal:
                raise ValueError(f"missing, non-electrical or ambiguous launch pad: {ref}.{number}")
            checks.append(fn(item, source[0], candidates, board, resolver))
    if not checks or len({c["id"] for c in checks}) != len(checks):
        raise ValueError("escape-fit requires one or more uniquely identified checks")
    statuses = {c["status"] for c in checks}
    status = next(s for s in ("does-not-fit", "unsupported", "tight-fit", "local-fit") if s in statuses)
    return {
        "schema": REPORT, "scope": "local-pad-field-only", "ref": ref, "status": status,
        "units": "mm", "checks": checks, "resolved_rule_notes": sorted(set(resolver.unsupported + resolver.warnings)),
        "not_checked": ["other footprints or existing tracks, vias, planes and zones", "unsupported conditional rule semantics outside the reported bounds",
                        "hole spacing, fabrication and via technology legality", "group interactions, return path and impedance",
                        "alternate routes or full connectivity; use native KiCad after generating a complete candidate"],
    }
