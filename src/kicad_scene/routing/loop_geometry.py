"""Explicit engineering loop proxies for placement, not actual copper/PI analysis."""
from __future__ import annotations

import math
from html import escape

from shapely.geometry import MultiPoint

from .geometry import positive


def validate_loops(loops, pads):
    if not isinstance(loops, list) or len(loops) > 32:
        raise ValueError('invalid critical loops')
    seen = set()
    for loop in loops:
        identifier = loop['id']
        ids = loop['pads']
        if (not isinstance(identifier, str) or not identifier.strip() or identifier in seen
                or not isinstance(ids, list) or not 3 <= len(ids) <= 32
                or len(set(ids)) != len(ids) or not set(ids) <= set(pads)):
            raise ValueError('invalid critical loop identity or ordered pad IDs')
        seen.add(identifier)
        positive(loop['max_perimeter_mm'])
        positive(loop['max_area_mm2'])
        positive(loop.get('weight', 1), True)


def loop_metrics(pads, loops):
    """Ordered center chords and their convex hull; no inferred return current.

    Partial placement defers a loop until all its declared terminals exist.
    The convex hull avoids cancellation for crossing chords.
    """
    if not loops:
        return []
    by_id = {p['id']: p['at'] for p in pads}
    rows = []
    for loop in loops:
        if not all(i in by_id for i in loop['pads']):
            continue
        points = [by_id[i] for i in loop['pads']]
        perimeter = sum(math.dist(a, b) for a, b in zip(points, points[1:] + points[:1]))
        area = MultiPoint(points).convex_hull.area
        max_length, max_area = loop['max_perimeter_mm'], loop['max_area_mm2']
        rows.append({'id': loop['id'], 'pads': loop['pads'],
                     'perimeter_mm': perimeter, 'hull_area_mm2': area,
                     'max_perimeter_mm': max_length, 'max_area_mm2': max_area,
                     'within_limits': perimeter <= max_length + 1e-8 and area <= max_area + 1e-8,
                     'score': loop.get('weight', 1) * (perimeter / max_length + area / max_area)})
    return rows


def loops_preserved(before, after):
    """No hidden trade of one critical loop for another or for shorter signals."""
    by_id = {r['id']: r for r in after}
    return all(r['id'] in by_id and by_id[r['id']]['within_limits']
               and all(by_id[r['id']][key] <= r[key] + 1e-8
                       for key in ('perimeter_mm', 'hull_area_mm2')) for r in before)


def annotate_loops(svg, pads, loops):
    """Label dashed ordered center chords explicitly as non-copper proxies."""
    if not loops:
        return svg
    by_id = {p['id']: p['at'] for p in pads}
    out = ['<g id="critical-loop-proxies" fill="none" stroke="#a0519a" stroke-width=".15" stroke-dasharray=".35 .2">',
           '<title>Critical loop pad-center proxies, not actual copper or return paths</title>']
    for row in loop_metrics(pads, loops):
        points = [by_id[i] for i in row['pads']]
        d = 'M ' + ' L '.join(f'{x},{y}' for x, y in points) + ' Z'
        label = escape(f"{row['id']}: {row['perimeter_mm']:.2f} mm; hull {row['hull_area_mm2']:.2f} mm²")
        out.append(f'<path d="{d}"><title>{label}</title></path>')
    out.append('</g>')
    return svg.replace('</svg>', '\n'.join(out) + '\n</svg>')
