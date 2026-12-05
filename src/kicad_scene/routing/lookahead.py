"""Bounded ratsnest-aware branch selection using speculative legal copper.

Only the current branch is committed. Future routes are disposable witnesses,
not reservations or changes to engineering constraints.
"""
from __future__ import annotations

import math

from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from .geometry import audit, clearance, digest, shape
from .transaction import run


def remaining_vectors(board, excluded=(), state=None):
    """Kruskal forest over actual disconnected copper components, per net."""
    state = state if state is not None else audit(board)
    pads = {p['id']: p for p in board['pads']}
    vectors = []
    for net, entry in sorted(state['nets'].items()):
        groups = entry['groups']
        if net in excluded or len(groups) < 2:
            continue
        edges = []
        for i, left in enumerate(groups):
            for j in range(i+1, len(groups)):
                distance, a, b = min((math.dist(pads[a]['at'], pads[b]['at']), a, b)
                                     for a in left for b in groups[j])
                edges.append((distance, a, b, i, j))
        parent = list(range(len(groups)))
        def find(i):
            while parent[i] != i:
                i = parent[i]
            return i
        for distance, a, b, i, j in sorted(edges):
            if find(i) == find(j):
                continue
            parent[find(i)] = find(j)
            vectors.append({'net': net, 'terminals': [a, b],
                            'points': [pads[a]['at'], pads[b]['at']], 'length_mm': distance})
    return vectors


def options(value):
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) - {'max_neighbors', 'margin_mm'}:
        raise ValueError('invalid lookahead options')
    count, margin = value.get('max_neighbors', 2), value.get('margin_mm', 5)
    if type(count) is not int or not 1 <= count <= 4:
        raise ValueError('lookahead max_neighbors must be 1..4')
    if type(margin) not in (int, float) or not math.isfinite(margin) or not 0 < margin <= 30:
        raise ValueError('lookahead margin_mm must be in (0,30]')
    return {'max_neighbors': count, 'margin_mm': margin}


def _added(board, candidate, key):
    ids = {x['id'] for x in board[key]}
    return [x for x in candidate[key] if x['id'] not in ids]


def _probe_intent(board, vector, settings, protected_nets, protected_layers, margin):
    step = settings['grid_mm']
    bounds = shape(board['outline']).bounds
    a, b = vector['points']
    region = [max(bounds[0], min(a[0], b[0])-margin),
              max(bounds[1], min(a[1], b[1])-margin),
              min(bounds[2], max(a[0], b[0])+margin),
              min(bounds[3], max(a[1], b[1])+margin)]
    region = [math.floor(v/step)*step if i<2 else math.ceil(v/step)*step
              for i, v in enumerate(region)]
    return {**{k: settings[k] for k in ('active_layers', 'width_mm', 'grid_mm',
            'max_length_mm', 'via_diameter_mm', 'via_drill_mm', 'max_vias',
            'max_cells', 'costs')}, 'schema': 'pcb-route-branch/1',
            'baseline_digest': digest(board), 'constraints_fingerprint': board.get('constraints_fingerprint'),
            'net': vector['net'], 'terminals': vector['terminals'], 'region_mm': region,
            'protected_nets': protected_nets, 'protected_layers': protected_layers}


def route_with_lookahead(board, intent, kernel, settings_for, excluded, config):
    """Compare ordinary current-first routing with a future-first witness.

    At most 1+3*k+1 branch transactions (k<=4). No recursive lookahead,
    speculative rip-up, physical reservation or changes to net permissions.
    """
    baseline, report = run(board, intent, kernel)
    if report['status'] != 'accepted' or baseline is board or config is None:
        return baseline, report
    net = intent['net']
    additions = _added(board, baseline, 'tracks')
    vias = _added(board, baseline, 'vias')
    if not additions and not vias:
        return baseline, report
    ranked = []
    for v in remaining_vectors(board, set(excluded) | {net}):
        s = settings_for(v['net'])
        if not s['active_layers'] or set(s['active_layers']) & set(intent['protected_layers']):
            continue
        geom = LineString(v['points'])
        pieces = [LineString([t['a'], t['b']]).buffer(t['width_mm']/2 + clearance(board, net, v['net'], t['layer']) + s['width_mm']/2)
                  for t in additions if t['layer'] in s['active_layers']]
        pieces += [Point(*p['at']).buffer(p['diameter_mm']/2 + clearance(board, net, v['net']) + s['width_mm']/2) for p in vias]
        if not pieces or not geom.intersects(unary_union(pieces)):
            continue
        # Prefer constrained future nets. One vector per net bounds work.
        ranked.append((len(s['active_layers']), s['max_vias'], -s['width_mm'], v['length_mm'], v['net'], v['terminals'], v, s))
    neighbors, seen = [], set()
    for *_, v, s in sorted(ranked, key=lambda x:x[:-2]):
        if v['net'] not in seen:
            neighbors.append((v,s)); seen.add(v['net'])
        if len(neighbors) == config['max_neighbors']:
            break
    if not neighbors:
        return baseline, report
    calls = 1
    def probe(start):
        nonlocal calls
        result = start
        for v,s in neighbors:
            i = _probe_intent(result, v, s, intent['protected_nets'], intent['protected_layers'], config['margin_mm'])
            result, r = run(result, i, kernel)
            calls += 1
        return result
    def score(projected):
        a = audit(projected)
        opens = sum(a['nets'][v['net']]['components']-1 for v,_ in neighbors)
        return (opens, len(_added(board,projected,'vias')),
                round(sum(math.dist(t['a'],t['b']) for t in _added(board,projected,'tracks')),6))
    baseline_score = score(probe(baseline))
    reserved = probe(board)
    alt, alt_report = run(reserved, {**intent, 'baseline_digest':digest(reserved)}, kernel)
    calls += 1
    selected, selected_report, chosen = baseline, report, 'current-first'
    alternative_score = None
    if alt_report['status'] == 'accepted':
        # Strip speculative copper by identity. Only current-net additions
        # survive; audit the actual board without the witnesses.
        clean = {**board}
        for key in ('tracks','vias'):
            clean[key] = board[key] + _added(reserved, alt, key)
        a0, a1 = audit(board), audit(clean)
        valid = (a1['nets'][net]['components'] < a0['nets'][net]['components']
                 and any(set(intent['terminals']) <= set(g) for g in a1['nets'][net]['groups'])
                 and all(a1['nets'][q] == a0['nets'][q] for q in board['nets'] if q != net)
                 and all(x in a0['findings'] for x in a1['findings'])
                 and a1['baseline_pad_findings'] == a0['baseline_pad_findings']
                 and a1['fixed_overlap'] == a0['fixed_overlap'])
        if valid:
            alternative_score = score(probe(clean))
            if alternative_score < baseline_score:
                selected, chosen = clean, 'future-first-witness'
                selected_report = {**alt_report, 'baseline_digest': digest(board),
                                   'intent_digest': digest(intent), 'candidate_digest':digest(clean), 'audit':a1}
    return selected, {**selected_report, 'lookahead': {'selected':chosen,
            'neighbors':[v for v,_ in neighbors], 'current_first_score':baseline_score,
            'future_first_score':alternative_score, 'branch_calls':calls}}
