"""Explicit geometric tuning reservations, not an electrical delay model.

A window reserves a rectangle for one signal's tuning lane on one layer.
The rounded accordion template is an early space budget, not proof that
an eventual routed centerline can realize that budget or meet SI limits.
"""
from __future__ import annotations

import math
from html import escape

from ..track_geometry import accordion_dimensions

from .geometry import clearance, constraint_layer, positive, shape


def windows(board):
    """Validate declarations and compute a reproducible geometric budget."""
    specs = board.get('tuning_windows', [])
    if not isinstance(specs, list) or len(specs) > 64:
        raise ValueError('invalid tuning window list')
    rows = []
    seen = set()
    for w in specs:
        if not isinstance(w, dict) or set(w)-{'min_radius_mm','leg_separation_mm','corner_radius_ratio'} != {'id','net','layer','bounds_mm','axis','width_mm','amplitude_mm','min_leg_mm','self_gap_mm','guard_mm','required_extra_mm'}:
            raise ValueError('invalid tuning window fields')
        identifier, net, layer = w['id'], w['net'], w['layer']
        if (not isinstance(identifier, str) or not identifier.strip() or identifier in seen
                or net not in board['nets'] or layer not in board['layers'] or w['axis'] not in ('x', 'y')):
            raise ValueError('invalid tuning window identity, net, layer or axis')
        seen.add(identifier)
        region = shape({'kind':'rect', 'bounds':w['bounds_mm']})
        width, amp, leg, gap, guard, required = [positive(w[k]) for k in
            ('width_mm','amplitude_mm','min_leg_mm','self_gap_mm','guard_mm','required_extra_mm')]
        c = board.get('constraints') or {}
        minimum = max(c.get('track_width_mm') or 0, (constraint_layer(board, layer) or {}).get('min_track_width') or 0)
        if width < minimum-1e-9:
            raise ValueError(f'tuning window width below effective minimum: {identifier}')
        clearance_min = max(clearance(board, net, n, layer) for n in [None, *board['nets']] if n != net)
        if guard < clearance_min-1e-9:
            raise ValueError(f'tuning window guard below effective clearance: {identifier}')
        if leg < width+gap-1e-9:
            raise ValueError(f'tuning window leg below width plus self-spacing: {identifier}')
        radius = positive(w.get("min_radius_mm",width/2))
        separation = w.get("leg_separation_mm")
        ratio = w.get("corner_radius_ratio",1.0)
        r, span, per_cell = accordion_dimensions(amp,separation,ratio)
        if r < max(radius,(width+gap)/2)-1e-9:
            raise ValueError(f"tuning window amplitude cannot accommodate arc radius: {identifier}")
        margin = guard + width/2
        x,y,X,Y = region.bounds
        run, transverse = (X-x,Y-y) if w['axis']=='x' else (Y-y,X-x)
        run -= 2*margin
        transverse -= 2*margin
        # Each interior crest has the same leg pitch as the lower crest.
        # Lead allowances occur only at the two ends of the entire train.
        pitch = 2*(span-2*r)
        count = min(64,max(0, math.floor((run - 2*leg - span + pitch + 1e-9)/pitch))) if transverse >= amp-1e-9 else 0
        extra = count*per_cell
        if extra < required-1e-9:
            raise ValueError(f'tuning window {identifier} has template capacity {extra:.3f} mm below required {required:.3f} mm')
        edge = max(board['rules']['edge_clearance_mm'], c.get('edge_clearance_mm') or 0,
                   (constraint_layer(board,layer) or {}).get('min_edge_clearance') or 0)
        if not shape(board['outline']).buffer(-edge).covers(region):
            raise ValueError(f'tuning window outside usable board outline: {identifier}')
        if any(layer in k['layers'] and region.intersects(shape(k['shape'])) for k in board['keepouts']):
            raise ValueError(f'tuning window intersects copper keepout: {identifier}')
        if any(r['layer']==layer and region.intersection(g).area>1e-9 for r,g in rows):
            raise ValueError(f'overlapping tuning windows on one layer: {identifier}')
        rows.append(({**w,'template_count':count,'template_extra_mm':round(extra,6),
                      'usable_run_mm':round(run,6),'usable_transverse_mm':round(transverse,6),
                      'style':'semicircular' if abs(amp-2*r)<1e-9 and abs(span-4*r)<1e-9 else 'rounded_accordion',
                      'template_radius_mm':round(r,6),'template_span_mm':round(span,6),
                      'template_train_span_mm':round(span+(count-1)*pitch,6) if count else 0,'status':'space_budget_only'},region))
    return rows


def obstacles(board, layer, net=None, kind='track', *, owners=None):
    """Foreign tracks, all vias/pads/regions are excluded from the window."""
    allowed = {net} if owners is None else set(owners)
    return [g for w,g in windows(board) if w['layer']==layer
            and (kind!='track' or w['net'] not in allowed)]


def drill_obstacles(board):
    return [g for _,g in windows(board)]


def _courtyard_conflict(board, part, w, region):
    sides = set()
    if w['layer']==board['layers'][0]:
        sides.add('F.Cu')
    if w['layer']==board['layers'][-1]:
        sides.add('B.Cu')
    return bool(sides) and (part.get('layer') in sides or part.get('layer') not in ('F.Cu','B.Cu')) and shape(part['envelope']).intersects(region)


def courtyard_conflicts(board, part):
    return [w['id'] for w,r in windows(board) if _courtyard_conflict(board,part,w,r)]


def findings(board, copper_by_layer, holes):
    result = []
    tracks = {t['id']:t for t in board['tracks']}
    for w,region in windows(board):
        for identifier,net,g,kind,_ in copper_by_layer[w['layer']]:
            if g.intersects(region) and (kind!='track' or net!=w['net'] or tracks[identifier]['width_mm']>w['width_mm']+1e-9):
                result.append(['tuning_window_copper',w['id'],identifier])
        for identifier,g,_ in holes:
            if g.intersects(region):
                result.append(['tuning_window_drill',w['id'],identifier])
        for part in board['parts']:
            if _courtyard_conflict(board,part,w,region):
                result.append(['tuning_window_courtyard',w['id'],part['id']])
    return result


def review(board):
    return [row for row,_ in windows(board)]


def svg_overlay(board, layer=None):
    """Reserved area, deliberately not rendered as copper."""
    out = []
    for w,g in windows(board):
        if layer is not None and w['layer'] != layer:
            continue
        x,y,X,Y = g.bounds
        title = escape(f"Tuning reservation {w['id']} | {w['net']} | {w['layer']} | required +{w['required_extra_mm']} mm; template +{w['template_extra_mm']} mm (not routed)")
        out.append(f'<rect x="{x}" y="{y}" width="{X-x}" height="{Y-y}" fill="#a06bc3" fill-opacity=".15" stroke="#9461be" stroke-width=".10" stroke-dasharray=".35 .2"><title>{title}</title></rect>')
    return out


def group_windows(board, spec):
    """Resolve explicitly approved per-net windows for the existing skew tuner."""
    options = spec.get('tuning') or {}
    members = {m['net'] for m in spec['members']}
    available = {w['id']:(w,g) for w,g in windows(board) if w['net'] in members}
    ids = options.get('reservation_ids')
    if ids is None:
        if options and available:
            raise ValueError('tuning requires explicit reservation_ids for reserved member nets')
        return []
    if (not isinstance(ids,list) or not ids or len(set(ids))!=len(ids)
            or not set(ids)<=set(available)):
        raise ValueError('unknown or duplicate group tuning reservation')
    if 'region_mm' in options:
        raise ValueError('reserved tuning uses reservation_ids instead of region_mm')
    selected = [available[i] for i in ids]
    if any(key in options for key in ("leg_separation_mm","corner_radius_ratio")):
        raise ValueError("reserved accordion shape parameters belong to the approved tuning window")
    if any(w['layer'] not in spec['allowed_layers'] or abs(w['width_mm']-spec['width_mm'])>1e-9 for w,_ in selected):
        raise ValueError('tuning reservation layer or width differs from group')
    return selected
