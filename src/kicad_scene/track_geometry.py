"""Native three-point circular track arcs and shared copper/length geometry.

The optional ``mid`` point on a pcb-geometry/1 track denotes a true circular
arc, not a waypoint. Curves are tessellated only for geometric predicates;
length is analytical and native serialization retains all three points.
"""
from __future__ import annotations

import math

from shapely.geometry import LineString

ARC_ERROR_MM = .000002


def arc_parameters(a, mid, b):
    """Return circle center, radius, start angle and signed sweep in radians."""
    x, y = a
    u, v = mid[0]-x, mid[1]-y
    s, t = b[0]-x, b[1]-y
    determinant = 2*(u*t-v*s)
    scale = max(u*u+v*v, s*s+t*t)
    if not scale or abs(determinant) <= 1e-12*scale:
        raise ValueError('degenerate circular track arc')
    cx = ((u*u+v*v)*t-(s*s+t*t)*v)/determinant
    cy = (u*(s*s+t*t)-s*(u*u+v*v))/determinant
    radius = math.hypot(cx,cy)
    start = math.atan2(-cy,-cx)
    middle = math.atan2(v-cy,u-cx)
    end = math.atan2(t-cy,s-cx)
    sweep = (end-start) % math.tau
    if (middle-start) % math.tau > sweep:
        sweep -= math.tau
    if not math.isfinite(radius) or radius <= 0 or not 1e-12 < abs(sweep) < math.tau-1e-12:
        raise ValueError('invalid circular track arc')
    return (x+cx,y+cy),radius,start,sweep


def track_length(track):
    if 'mid' not in track:
        return math.dist(track['a'],track['b'])
    _,radius,_,sweep = arc_parameters(track['a'],track['mid'],track['b'])
    return radius*abs(sweep)


def track_centerline(track):
    if 'mid' not in track:
        return LineString([track['a'],track['b']])
    center,radius,start,sweep = arc_parameters(track['a'],track['mid'],track['b'])
    # Stable chord-angle formula, even for a long-radius shallow arc.
    step = 4*math.asin(math.sqrt(min(1.,ARC_ERROR_MM/(2*radius))))
    count = max(4,math.ceil(abs(sweep)/step))
    if count > 8192:
        raise ValueError('circular track arc exceeds tessellation budget')
    points = [tuple(track['a'])]
    points.extend((center[0]+radius*math.cos(start+sweep*i/count),
                   center[1]+radius*math.sin(start+sweep*i/count)) for i in range(1,count))
    points.append(tuple(track['b']))
    return LineString(points)


def track_copper(track, extra=0.):
    radius=track['width_mm']/2+extra
    if 'mid' in track:
        # Include both centerline sagitta and polygonal cap approximation.
        radius=(radius+ARC_ERROR_MM)/math.cos(math.pi/(4*128))
        return track_centerline(track).buffer(radius,quad_segs=128)
    return track_centerline(track).buffer(radius,quad_segs=16)


def track_tangent(track, at_start=True):
    a,b = (track['a'],track['b']) if at_start else (track['b'],track['a'])
    if 'mid' not in track:
        length = math.dist(a,b)
        return [(b[i]-a[i])/length for i in range(2)]
    _,_,start,sweep = arc_parameters(a,track['mid'],b)
    sign = math.copysign(1.,sweep)
    return [-sign*math.sin(start),sign*math.cos(start)]


def arc_meander(first, direction, sign, amplitude):
    """Semicircular crest with tangent quarter-circle entry and exit.

    No straight crest or faceted approximation. Height A = 2*r, span
    4*r, and extra length (pi-2)*A. Only the two outer transitions are
    quarter circles: the crest is a single 180-degree native arc.
    Coordinates are rounded to native KiCad nanometre precision.
    """
    r=amplitude/2
    q=r/math.sqrt(2)
    normal=(-direction[1]*sign,direction[0]*sign)
    def at(x,y):
        return [round(first[i]+direction[i]*x+normal[i]*y,6) for i in range(2)]
    return [
        {'a':at(0,0),'mid':at(q,r-q),'b':at(r,r)},
        {'a':at(r,r),'mid':at(2*r,2*r),'b':at(3*r,r)},
        {'a':at(3*r,r),'mid':at(4*r-q,r-q),'b':at(4*r,0)},
    ]
