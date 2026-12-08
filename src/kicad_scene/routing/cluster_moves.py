"""Explicit rigid group moves on a complete unrouted placement."""
from __future__ import annotations

import math

from .autoplace import _unique
from .placement import moved_board


def validate_groups(groups, refs, parts):
    if not isinstance(groups, list) or len(groups) > 8:
        raise ValueError('invalid coordinated move groups')
    seen = set(parts)
    for group in groups:
        identifier = group['id']
        members = _unique(group['members'], refs, 'coordinated move members')
        rotations = group['rotations_deg']
        if (not isinstance(identifier, str) or not identifier.strip() or identifier in seen
                or not 2 <= len(members) <= 32 or group['root'] not in members
                or not isinstance(rotations, list) or not 1 <= len(rotations) <= 4
                or any(type(a) is not int or a not in (0, 90, 180, 270) for a in rotations)
                or len(set(rotations)) != len(rotations)):
            raise ValueError('invalid coordinated move group')
        seen.add(identifier)


def pose_count(group, radius, step):
    n = math.floor(radius / step + 1e-8)
    return (2 * n + 1)**2 * len(group['rotations_deg'])


def group_candidates(board, placement, group, radius, step, max_poses):
    """Yield bounded joint transformations, not intermediate single-part poses."""
    parts = {p['id']: p for p in board['parts']}
    members = set(group['members'])
    drilled = {p['part'] for p in board['pads'] if p['drill_mm']}
    if any(placement['movable'][r].get('allow_drilled') is not True for r in members & drilled):
        raise ValueError('drilled group member requires explicit permission')
    root = parts[group['root']]['origin']
    n = math.floor(radius / step + 1e-8)
    if pose_count(group, radius, step) > max_poses:
        return
    for ix in range(-n, n + 1):
        for iy in range(-n, n + 1):
            for delta in sorted(group['rotations_deg']):
                if ix == iy == delta == 0:
                    continue
                co, si = round(math.cos(math.radians(delta))), round(math.sin(math.radians(delta)))
                poses = {}
                for ref in sorted(members):
                    part = parts[ref]
                    spec = placement['movable'][ref]
                    angle = (part.get('angle', 0) + delta) % 360
                    if angle not in {a % 360 for a in spec['angles']}:
                        break
                    x, y = (part['origin'][i] - root[i] for i in range(2))
                    origin = [round(root[0] + ix*step + co*x - si*y, 6),
                              round(root[1] + iy*step + si*x + co*y, 6)]
                    if 'region_mm' in spec:
                        a, b, c, d = spec['region_mm']
                        if not (a <= origin[0] <= c and b <= origin[1] <= d):
                            break
                    poses[ref] = {'origin': origin, 'angle': angle}
                if set(poses) != members:
                    continue
                try:
                    candidate = moved_board(board, poses, members, allow_drilled=True)
                except ValueError:
                    continue
                yield candidate, poses
