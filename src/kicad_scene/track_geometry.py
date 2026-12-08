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


def accordion_train_dimensions(amplitude, leg_separation=None, radius_ratio=1.0, cells=1):
    """One continuous train with uniform centerline leg pitch, no inserted gaps."""
    if type(cells) is not int or not 1 <= cells <= 64:
        raise ValueError('invalid accordion cell count')
    r, single_span, extra = accordion_dimensions(amplitude, leg_separation, radius_ratio)
    b = single_span - 2*r
    return r, (2*cells-1)*b+2*r, cells*extra


def arc_meander(first, direction, sign, amplitude, leg_separation=None, radius_ratio=1.0, cells=1):
    """Continuous rounded accordion: equal pitch at upper and lower crests.

    Only the two outer transitions are quarter turns onto the original
    baseline. Interior crests join directly to their neighboring legs; when
    B=2*r each is one 180-degree arc. No additional inter-cell lead exists.
    """
    r, span, _ = accordion_train_dimensions(amplitude, leg_separation, radius_ratio, cells)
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
    for i in range(cells):
        x = r+2*i*b
        line((x,r),(x,amplitude-r))
        if abs(b-2*r)<1e-9:
            arc((x,amplitude-r),(x+r,amplitude),(x+b,amplitude-r))
        else:
            arc((x,amplitude-r),(x+r-q,amplitude-r+q),(x+r,amplitude))
            line((x+r,amplitude),(x+b-r,amplitude))
            arc((x+b-r,amplitude),(x+b-r+q,amplitude-r+q),(x+b,amplitude-r))
        line((x+b,amplitude-r),(x+b,r))
        if i+1 < cells:
            x += b
            if abs(b-2*r)<1e-9:
                arc((x,r),(x+r,0),(x+b,r))
            else:
                arc((x,r),(x+r-q,r-q),(x+r,0))
                line((x+r,0),(x+b-r,0))
                arc((x+b-r,0),(x+b-r+q,r-q),(x+b,r))
    arc((span-r,r),(span-q,r-q),(span,0))
    return pieces


def sweep_train_dimensions(radius, angle, cells=1):
    """Tangent four-arc cells, angle in radians, no residual straight legs."""
    if not math.isfinite(radius) or radius <= 0 or not 0 < angle <= math.pi/2 or type(cells) is not int or not 1 <= cells <= 64:
        raise ValueError('invalid sweep train dimensions')
    return (2*radius*(1-math.cos(angle)), 4*cells*radius*math.sin(angle),
            4*cells*radius*(angle-math.sin(angle)))


def sweep_angle(extra, radius, cells):
    """Solve the exact monotone extra-length equation for a fixed radius."""
    if not math.isfinite(extra) or extra <= 0:
        raise ValueError('invalid sweep correction')
    if sweep_train_dimensions(radius, math.pi/2, cells)[2] < extra-1e-10:
        return None
    lo,hi=0.,math.pi/2
    for _ in range(55):
        mid=(lo+hi)/2
        if sweep_train_dimensions(radius,mid,cells)[2]<extra:lo=mid
        else:hi=mid
    return (lo+hi)/2


def sweep_meander(first, direction, sign, radius, angle, cells=1):
    """Exact circular train; merge equal-curvature arcs at successive crests."""
    sweep_train_dimensions(radius,angle,cells)
    if sign not in (-1,1) or abs(math.hypot(*direction)-1)>1e-8:
        raise ValueError('invalid sweep frame')
    normal=(-direction[1]*sign,direction[0]*sign)
    def at(x,y):return [round(first[i]+direction[i]*x+normal[i]*y,6) for i in range(2)]
    x=y=h=0.; pieces=[]
    turns=[angle]+[v for i in range(cells) for v in ((-2*angle,2*angle) if i+1<cells else (-2*angle,angle))]
    for turn in turns:
        signed=math.copysign(radius,turn)
        def point(t):return at(x+signed*(math.sin(h+t)-math.sin(h)),y+signed*(math.cos(h)-math.cos(h+t)))
        a,m,b=point(0),point(turn/2),point(turn)
        if a==m or m==b or a==b:raise ValueError('sweep arc below native coordinate resolution')
        pieces.append({'a':a,'mid':m,'b':b})
        x+=signed*(math.sin(h+turn)-math.sin(h));y+=signed*(math.cos(h)-math.cos(h+turn));h+=turn
    return pieces
