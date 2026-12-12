"""Explicit pad-local short neckdowns, not general net-width exceptions.

Each narrow track must belong to a single simple endpoint-connected launch
from the named physical pad, within a length budget, into a full-width trunk.
The policy is a draft engineering decision until the containing M3 revision
is approved. Fabrication minima and all other copper checks still apply.
"""
from __future__ import annotations

from collections import defaultdict
import math

from ..track_geometry import track_length
from .geometry import positive

TOL = 1e-6


def policies(board, plan):
    raw = plan.get('neckdowns', {})
    pads = {p['id']: p for p in board['pads']}
    if not isinstance(raw, dict) or not set(raw) <= pads.keys():
        raise ValueError('invalid neckdown physical pad scope')
    specs = plan.get('net_requirements', {})
    c = board.get('constraints') or {}
    for pid, row in raw.items():
        p = pads[pid]
        if (not isinstance(row, dict) or set(row) != {'min_width_mm', 'max_length_mm', 'reason'}
                or not isinstance(row['reason'], str) or not row['reason'].strip() or p['net'] is None):
            raise ValueError('neckdown requires physical pad, width, length and engineering reason')
        w, length = positive(row['min_width_mm']), positive(row['max_length_mm'])
        trunk = specs.get(p['net'], {}).get('min_track_width_mm', 0)
        minimum = max(c.get('track_width_mm') or 0, c.get('net_min_track_width_mm', {}).get(p['net'], 0))
        if w < minimum-TOL or w >= trunk-TOL or length > 5:
            raise ValueError('neckdown requires bounded length and fabrication-safe width below explicit trunk width')
    return raw


def allowed(board, candidate, plan):
    """Return only the proven exception track IDs; invalid paths never waive rules."""
    rows = {r['pad']: r for r in plan['pads']}
    pads = {p['id']: p for p in board['pads']}
    tracks = {t['id']: t for t in candidate['tracks']}
    vias = {v['id']: v for v in candidate['vias']}
    specs = plan.get('net_requirements', {})
    # Round to the same six-decimal board-coordinate precision as construction.
    at = lambda p: tuple(round(x, 6) for x in p)
    claimed = set()
    issues = []
    for pid, policy in policies(board, plan).items():
        pad = pads[pid]; row = rows.get(pid, {}); net = pad['net']
        trunk = specs[net]['min_track_width_mm']
        named = row.get('items', [])
        if not isinstance(named, list):
            continue
        narrow = [tracks[i] for i in named if i in tracks and tracks[i]['net'] == net
                  and tracks[i]['width_mm'] < trunk-TOL]
        if not narrow:
            continue
        # No arbitrary branching, disconnected fragments, cross-layer narrow
        # paths, or reuse of another source pad's exception.
        layer = narrow[0]['layer']
        graph = defaultdict(list)
        for t in narrow:
            graph[at(t['a'])].append((at(t['b']), t['id']))
            graph[at(t['b'])].append((at(t['a']), t['id']))
        start = at(pad['at'])
        good = (layer in pad['layers'] and len(graph[start]) == 1
                and all(len(edges) <= 2 for edges in graph.values())
                and all(t['layer'] == layer and t['width_mm'] >= policy['min_width_mm']-TOL
                        for t in narrow)
                and sum(track_length(t) for t in narrow) <= policy['max_length_mm']+TOL)
        seen = set(); current = start
        if good:
            while True:
                next_edges = [(p, i) for p, i in graph[current] if i not in seen]
                if not next_edges:
                    break
                if len(next_edges) != 1:
                    good = False; break
                current, i = next_edges[0]; seen.add(i)
            good &= len(seen) == len(narrow) and not seen & claimed
        # A layer transition may occur only at an explicitly named same-net via
        # at the exact neckdown endpoint. Full-width continuation is mandatory.
        transit = {layer}
        for i in named:
            v = vias.get(i)
            if v and v['net'] == net and at(v['at']) == current and layer in v['layers']:
                transit.update(v['layers'])
        good &= any(t['net'] == net and t['width_mm'] >= trunk-TOL and t['layer'] in transit
                    and current in (at(t['a']), at(t['b'])) for i in named if (t := tracks.get(i)))
        if good:
            claimed.update(seen)
        else:
            issues.append(['neckdown', pid, 'invalid pad-local path or full-width transition'])
    return claimed, issues
