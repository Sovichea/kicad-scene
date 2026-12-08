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


def accordion_dimensions(amplitude, leg_separation=None, radius_ratio=1.0):
    """Centerline height A, leg separation B, and fraction of maximum radius.

    With B omitted it follows A, preserving the original semicircular policy
    at ratio 1. The longitudinal run is B+2*r, not B alone.
    """
    b = amplitude if leg_separation is None else leg_separation
    if any(type(v) not in (int, float) or not math.isfinite(v) or v <= 0
           for v in (amplitude, b, radius_ratio)) or radius_ratio > 1:
        raise ValueError('invalid accordion dimensions or corner radius ratio')
    r = min(amplitude, b)*radius_ratio/2
    return r, b+2*r, 2*amplitude-(8-2*math.pi)*r


def accordion_amplitude(extra, maximum, leg_separation=None, radius_ratio=1.0):
    """Invert the monotonic extra-length equation, capped by the height limit."""
    _, _, capacity = accordion_dimensions(maximum, leg_separation, radius_ratio)
    target = min(extra, capacity)
    slope = 2-(4-math.pi)*radius_ratio
    if leg_separation is None or target <= slope*leg_separation:
        return target/slope
    return (target+(4-math.pi)*radius_ratio*leg_separation)/2


def arc_meander(first, direction, sign, amplitude, leg_separation=None, radius_ratio=1.0):
    """Rounded rectangular cell; degenerate straight pieces are omitted.

    Four tangent 90-degree arcs, or a single 180-degree crest when B=2*r.
    If A=B=2*r, both straight legs disappear as well. All shapes use native
    circular arcs and straight segments, not faceted approximations.
    """
    r, span, _ = accordion_dimensions(amplitude, leg_separation, radius_ratio)
    b = amplitude if leg_separation is None else leg_separation
    q = r/math.sqrt(2)
    normal=(-direction[1]*sign,direction[0]*sign)
    def at(x,y):
        return [round(first[i]+direction[i]*x+normal[i]*y,6) for i in range(2)]
    pieces=[]
    def line(a,b):
        if at(*a)!=at(*b):pieces.append({'a':at(*a),'b':at(*b)})
    def arc(a,m,b):
        pieces.append({'a':at(*a),'mid':at(*m),'b':at(*b)})
    arc((0,0),(q,r-q),(r,r))
    line((r,r),(r,amplitude-r))
    if abs(b-2*r)<1e-9:
        arc((r,amplitude-r),(2*r,amplitude),(r+b,amplitude-r))
    else:
        arc((r,amplitude-r),(2*r-q,amplitude-r+q),(2*r,amplitude))
        line((2*r,amplitude),(b,amplitude))
        arc((b,amplitude),(b+q,amplitude-r+q),(b+r,amplitude-r))
    line((b+r,amplitude-r),(b+r,r))
    arc((b+r,r),(span-q,r-q),(span,0))
    return pieces
