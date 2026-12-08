"""Explicit geometric tuning reservations, not an electrical delay model.

A window reserves a rectangle for one signal or a coupled pair on one layer.
The rounded accordion template is an early space budget, not proof that
an eventual routed centerline can realize that budget or meet SI limits.
"""
from __future__ import annotations

import math
from html import escape
from shapely.affinity import rotate

from ..track_geometry import accordion_dimensions, sweep_train_dimensions

from .geometry import clearance, constraint_layer, positive, shape


def window_owners(window):
    return {window["net"]} | ({window["partner_net"]} if "partner_net" in window else set())


def window_region(window):
    """Legacy XY rectangle, or rectangle in an oriented (u,v) frame.

    For axis='u', bounds_mm are projected onto the axes rotated by
    angle_deg about the board origin. Never substitute the world AABB.
    """
    region = shape({'kind':'rect', 'bounds':window['bounds_mm']})
    if window.get('axis') == 'u':
        angle = window.get('angle_deg')
        if type(angle) not in (int,float) or not math.isfinite(angle) or not -90 < angle < 90 or angle == 0:
            raise ValueError('invalid oriented tuning window angle')
        return rotate(region,angle,origin=(0,0))
    if 'angle_deg' in window:
        raise ValueError('angle requires oriented tuning window')
    return region


def windows(board):
    """Validate declarations and compute a reproducible geometric budget."""
    specs = board.get('tuning_windows', [])
    if not isinstance(specs, list) or len(specs) > 64:
        raise ValueError('invalid tuning window list')
    rows = []
    seen = set()
    for w in specs:
        if not isinstance(w, dict) or set(w)-{'min_radius_mm','leg_separation_mm','corner_radius_ratio','partner_net','pair_gap_mm','sweep_radius_mm','sweep_angle_deg','angle_deg'} != {'id','net','layer','bounds_mm','axis','width_mm','amplitude_mm','min_leg_mm','self_gap_mm','guard_mm','required_extra_mm'}:
            raise ValueError('invalid tuning window fields')
        identifier, net, layer = w['id'], w['net'], w['layer']
        if (not isinstance(identifier, str) or not identifier.strip() or identifier in seen
                or net not in board['nets'] or layer not in board['layers'] or w['axis'] not in ('x', 'y', 'u')):
            raise ValueError('invalid tuning window identity, net, layer or axis')
        paired = 'partner_net' in w
        if paired != ('pair_gap_mm' in w) or (paired and (w['partner_net'] not in board['nets'] or w['partner_net']==net)):
            raise ValueError('invalid coupled tuning window owners')
        seen.add(identifier)
        region = window_region(w)
        width, amp, leg, gap, guard, required = [positive(w[k]) for k in
            ('width_mm','amplitude_mm','min_leg_mm','self_gap_mm','guard_mm','required_extra_mm')]
        c = board.get('constraints') or {}
        minimum = max(c.get('track_width_mm') or 0, (constraint_layer(board, layer) or {}).get('min_track_width') or 0)
        if width < minimum-1e-9:
            raise ValueError(f'tuning window width below effective minimum: {identifier}')
        clearance_min = max(clearance(board, owner, n, layer) for owner in window_owners(w) for n in [None, *board['nets']] if n != owner)
        if guard < clearance_min-1e-9:
            raise ValueError(f'tuning window guard below effective clearance: {identifier}')
        if leg < width+gap-1e-9:
            raise ValueError(f'tuning window leg below width plus self-spacing: {identifier}')
        radius = positive(w.get("min_radius_mm",width/2))
        separation = w.get("leg_separation_mm")
        ratio = w.get("corner_radius_ratio",1.0)
        sweep = 'sweep_radius_mm' in w
        if sweep != ('sweep_angle_deg' in w) or (sweep and ('leg_separation_mm' in w or 'corner_radius_ratio' in w)):
            raise ValueError('invalid variable-sweep reservation fields')
        if sweep:
            r=positive(w['sweep_radius_mm'])
            computed_amp,span,per_cell=sweep_train_dimensions(r,math.radians(positive(w['sweep_angle_deg'])))
            if abs(computed_amp-amp)>1e-6:raise ValueError('sweep reservation amplitude differs from template')
        else:
            r, span, per_cell = accordion_dimensions(amp,separation,ratio)
        offset = (width+positive(w['pair_gap_mm']))/2 if paired else 0.
        if paired and w['pair_gap_mm'] < clearance(board,net,w['partner_net'],layer)-1e-9:
            raise ValueError('coupled tuning gap below effective clearance')
        if r < offset+max(radius,(width+gap)/2)-1e-9:
            raise ValueError(f"tuning window amplitude cannot accommodate arc radius: {identifier}")
        margin = guard + width/2 + offset
        x,y,X,Y = w['bounds_mm']
        run, transverse = (X-x,Y-y) if w['axis'] in ('x','u') else (Y-y,X-x)
        run -= 2*margin
        transverse -= 2*margin
        # Each interior crest has the same leg pitch as the lower crest.
        # Lead allowances occur only at the two ends of the entire train.
        pitch = span if sweep else 2*(span-2*r)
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
                      'style':'variable_sweep' if sweep else 'semicircular' if abs(amp-2*r)<1e-9 and abs(span-4*r)<1e-9 else 'rounded_accordion',
                      'template_radius_mm':round(r,6),'template_span_mm':round(span,6),
                      'template_train_span_mm':round(span+(count-1)*pitch,6) if count else 0,'status':'space_budget_only'},region))
    return rows


def obstacles(board, layer, net=None, kind='track', *, owners=None):
    """Foreign tracks, all vias/pads/regions are excluded from the window."""
    allowed = {net} if owners is None else set(owners)
    return [g for w,g in windows(board) if w['layer']==layer
            and (kind!='track' or not (window_owners(w) & allowed))]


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
            if g.intersects(region) and (kind!='track' or net not in window_owners(w) or tracks[identifier]['width_mm']>w['width_mm']+1e-9):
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
        title = escape(f"Tuning reservation {w['id']} | {', '.join(sorted(window_owners(w)))} | {w['layer']} | required +{w['required_extra_mm']} mm; template +{w['template_extra_mm']} mm (not routed)")
        points = ' '.join(f'{a},{b}' for a,b in g.exterior.coords)
        out.append(f'<polygon points="{points}" fill="#a06bc3" fill-opacity=".15" stroke="#9461be" stroke-width=".10" stroke-dasharray=".35 .2"><title>{title}</title></polygon>')
    return out


def group_windows(board, spec):
    """Resolve explicitly approved per-net windows for the existing skew tuner."""
    options = spec.get('tuning') or {}
    members = {m['net'] for m in spec['members']}
    available = {w['id']:(w,g) for w,g in windows(board) if window_owners(w) <= members}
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
    if any('partner_net' in w and (len(members)!=2 or abs(w['pair_gap_mm']-spec['gap_mm'])>1e-9) for w,_ in selected):
        raise ValueError('coupled tuning reservation gap or owners differ from pair')
    return selected
