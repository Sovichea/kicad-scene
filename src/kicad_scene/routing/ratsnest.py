"""Shared minimum spanning forest of audited disconnected pad groups."""
from __future__ import annotations

import math

from .geometry import audit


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
