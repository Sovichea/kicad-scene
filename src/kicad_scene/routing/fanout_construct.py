"""Bounded constructive fanout, with conflict allocation of whole escape paths.

A draft is never an approval. The catalog is finite, uses actual copper and
explicit layer/width choices, and is independently rechecked by fanout_audit.
"""
from __future__ import annotations

import copy
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from shapely import intersects_xy
from shapely.geometry import Point
from shapely.ops import unary_union
from shapely.strtree import STRtree

from ..track_geometry import track_copper
from . import fanout_audit as gate
from .geometry import (clearance, constraint_layer, copper, digest, holes,
                       hole_spacing, positive, shape, smd_drill_policy, validate)
from .tuning_windows import windows

TOL = 1e-6
DIRECTIONS = [(round(math.cos(i * math.pi / 4), 12),
               round(math.sin(i * math.pi / 4), 12)) for i in range(8)]


def _point(p, d, distance):
    return [round(p[i] + d[i] * distance, 6) for i in range(2)]


def _routes(a, b):
    """Two octilinear paths plus direct cardinal/diagonal where applicable."""
    dx, dy = (b[i] - a[i] for i in range(2))
    d = min(abs(dx), abs(dy))
    sx, sy = math.copysign(d, dx), math.copysign(d, dy)
    mids = [[a[0] + sx, a[1] + sy], [b[0] - sx, b[1] - sy]]
    seen = set()
    for m in mids:
        pts = [a, [round(x, 6) for x in m], b]
        pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i-1]) > TOL]
        key = tuple(map(tuple, pts))
        if len(pts) > 1 and key not in seen:
            seen.add(key)
            yield pts


class _Space:
    def __init__(self, board, plan=None):
        self.board = board
        self.plan = plan or {}
        self.transit_ids = gate.via_transit_policy(board, self.plan)
        self.layers = board['layers']
        self.pads = {p['id']: p for p in board['pads']}
        self.cu = copper(board, actual=True)
        self.index = {l: STRtree([r[2] for r in self.cu[l]]) for l in self.layers}
        self.drills = holes(board)
        self.holes = STRtree([r[1] for r in self.drills])
        self.drill_nets = {p['id']: p['net'] if p['plated'] else None for p in board['pads']}
        self.drill_nets.update({v['id']: v['net'] for v in board['vias']})
        self.land_ids = [p['id'] for p in board['pads'] if not p['drill_mm']]
        self.lands = [shape(self.pads[i]['shape']) for i in self.land_ids]
        self.land_index = STRtree(self.lands)
        self.hh = hole_spacing(board)
        self.sm = smd_drill_policy(board) or 0
        c = board.get('constraints') or {}
        self.hole_gap = max(board['rules']['hole_clearance_mm'], c.get('hole_clearance_mm') or 0)
        self.cmax = max([clearance(board, n, None, l) for n in [None, *board['nets']] for l in self.layers]
                        + [p.get('clearance_mm') or 0 for p in self.pads.values()])
        outline = shape(board['outline'])
        self.edges = {l: outline.buffer(-max(board['rules']['edge_clearance_mm'],
                      c.get('edge_clearance_mm') or 0,
                      (constraint_layer(board, l) or {}).get('min_edge_clearance') or 0)).buffer(TOL)
                      for l in self.layers}
        self.keepouts = {l: [shape(k['shape']) for k in board['keepouts'] if l in k['layers']]
                         for l in self.layers}
        self.windows = windows(board)
        self.rejections = Counter()

    def reject(self, reason, identifier=''):
        self.rejections[(reason, identifier)] += 1
        return False

    def legal(self, net, layer, geom, *, onward=False, via_transit=False):
        if not self.edges[layer].covers(geom):
            return self.reject('board-edge', layer)
        if any(geom.intersects(k) for k in self.keepouts[layer]):
            return self.reject('keepout', layer)
        # A tuning reservation is not a general fanout corridor.
        if any(w['layer'] == layer and geom.intersects(g) for w, g in self.windows):
            return self.reject('tuning-window', layer)
        for i in self.index[layer].query(geom.buffer(self.cmax + TOL)):
            identifier, other, g, kind, _ = self.cu[layer][int(i)]
            if via_transit and kind == 'region' and any(identifier == r or identifier.startswith(r+':fill:') for r in self.transit_ids):
                continue
            if other == net:
                continue
            gap = max(clearance(self.board, net, other, layer),
                      self.pads.get(identifier, {}).get('clearance_mm') or 0)
            if geom.intersects(g) or geom.distance(g) < gap - TOL:
                return self.reject('copper', identifier)
        for i in self.holes.query(geom.buffer(self.hole_gap + TOL)):
            identifier, g, _ = self.drills[int(i)]
            if self.drill_nets.get(identifier) is None or (onward and self.drill_nets.get(identifier) != net):
                if geom.intersects(g) or geom.distance(g) < self.hole_gap - TOL:
                    return self.reject('drill', identifier)
        return True

    def via(self, net, at, diameter, drill):
        land = Point(at).buffer(diameter / 2, quad_segs=32)
        hole = Point(at).buffer(drill / 2, quad_segs=32)
        # Never synthesize a via-in-pad approval, even on the same net.
        lands = self.land_index.query(land, predicate='intersects')
        if lands.size:
            self.reject('via-in-pad', self.land_ids[int(lands[0])])
            return None
        if any(hole.intersects(self.lands[int(i)]) or hole.distance(self.lands[int(i)]) < self.sm - TOL
               for i in self.land_index.query(hole.buffer(self.sm + TOL))):
            return None
        if any(hole.distance(self.drills[int(i)][1]) < self.hh - TOL
               for i in self.holes.query(hole.buffer(self.hh + TOL))):
            return None
        if self.plan.get('protected_layers'):
            v = {'id':'candidate-via','net':net,'at':at,'layers':self.layers,'diameter_mm':diameter,'drill_mm':drill}
            if any(gate.via_transit_findings(self.board,self.plan,[v])):
                return None
        if not all(self.legal(net, l, land, via_transit=True) for l in self.layers):
            return None
        if any(hole.intersects(g) for _, g in self.windows):
            return None
        return land, hole



class _Grid:
    """Bounded 8-neighbor local trace search; exact geometry still decides.

    The raster uses expanded actual copper. It is a candidate generator, not
    a proof of absence: discretization, corner conservatism and sample limits
    can hide feasible paths.
    """
    def __init__(self, space, net, layer, start, width, radius, step):
        n = int(radius/step); self.n = n; self.step = step
        self.xs = start[0]+np.arange(-n,n+1)*step
        self.ys = start[1]+np.arange(-n,n+1)*step
        self.X,self.Y=np.meshgrid(self.xs,self.ys)
        self.radial=np.hypot(self.X-start[0],self.Y-start[1])
        self.sectors=(np.rint(np.arctan2(self.Y-start[1],self.X-start[0])*4/math.pi).astype(int)%8)
        self.reachable=False
        guard=width/2+.004
        free=intersects_xy(space.edges[layer].buffer(-guard),self.X,self.Y)&(self.radial<=radius+TOL)
        def block(g):
            if g.is_empty:return
            x,y,X,Y=g.bounds
            a,b=np.searchsorted(self.xs,[x,X],side='left');b=min(len(self.xs),b+1)
            c,d=np.searchsorted(self.ys,[y,Y],side='left');d=min(len(self.ys),d+1)
            if a<b and c<d:
                free[c:d,a:b] &= ~intersects_xy(g,self.X[c:d,a:b],self.Y[c:d,a:b])
        # Spatial query avoids rasterizing unrelated geometry on the board.
        domain=Point(start).buffer(radius+space.cmax+guard)
        for i in space.index[layer].query(domain):
            identifier,other,g,_,_=space.cu[layer][int(i)]
            if other!=net:
                gap=max(clearance(space.board,net,other,layer),space.pads.get(identifier,{}).get('clearance_mm') or 0)
                block(g.buffer(gap+guard))
        for g in space.keepouts[layer]:block(g.buffer(guard))
        for w,g in space.windows:
            if w['layer']==layer:block(g.buffer(guard))
        for identifier,g,_ in space.drills:
            if space.drill_nets.get(identifier) is None:block(g.buffer(space.hole_gap+guard))
        if not free[n,n]:
            space.reject('grid-pad-center',layer)
            return
        size=2*n+1; ids=np.arange(size*size).reshape(size,size); sources=[];targets=[];costs=[]
        for dy,dx in ((0,1),(1,0),(1,1),(1,-1)):
            a=ids[max(0,-dy):size-max(0,dy),max(0,-dx):size-max(0,dx)]
            b=ids[max(0,dy):size-max(0,-dy),max(0,dx):size-max(0,-dx)]
            good=free.ravel()[a]&free.ravel()[b]
            if dx and dy:
                # Do not cut through a diagonally adjacent blocked corner.
                good &= free.ravel()[a+dx]&free.ravel()[a+dy*size]
            a,b=a[good],b[good]
            sources.extend((a,b));targets.extend((b,a));costs.extend((np.full(len(a),math.hypot(dx,dy)),)*2)
        mat=coo_matrix((np.concatenate(costs),(np.concatenate(sources),np.concatenate(targets))),shape=(size*size,size*size)).tocsr()
        self.start=int(ids[n,n]);self.dist,self.prev=dijkstra(mat,indices=self.start,return_predecessors=True)
        self.reachable=True

    def sample(self, mask, count):
        reachable=mask.ravel() & np.isfinite(self.dist)
        for sector in range(8):
            indices=np.flatnonzero(reachable & (self.sectors.ravel()==sector))
            if not indices.size:continue
            order=indices[np.argsort(self.dist[indices],kind='stable')]
            selected=[]
            for i in order:
                y,x=divmod(int(i),len(self.xs))
                if any(math.hypot(x-a,y-b)*self.step<.24-TOL for a,b in selected):continue
                selected.append((x,y))
                if len(selected)>=count:break
            yield sector,[y*len(self.xs)+x for x,y in selected]

    def path(self, index):
        cells=[int(index)]
        while cells[-1]!=self.start:
            previous=int(self.prev[cells[-1]])
            if previous<0:return []
            cells.append(previous)
        cells.reverse();size=len(self.xs);coords=[divmod(i,size) for i in cells]
        if len(coords)<2:return []
        points=[coords[0]]
        for a,b,c in zip(coords,coords[1:],coords[2:]):
            if (b[0]-a[0],b[1]-a[1])!=(c[0]-b[0],c[1]-b[1]):points.append(b)
        points.append(coords[-1])
        return [[round(float(self.xs[x]),6),round(float(self.ys[y]),6)] for y,x in points]

def _request(board, plan, request):
    keys = {'layers', 'width_mm', 'net_widths', 'via', 'max_options_per_pad',
            'max_pads', 'time_limit_s', 'radius_mm', 'grid_mm'}
    if not isinstance(request, dict) or set(request) - keys:
        raise ValueError('unknown constructive fanout request fields')
    layers = request['layers']
    if (not isinstance(layers, list) or not 1 <= len(layers) <= 4 or len(set(layers)) != len(layers)
            or not set(layers) <= set(board['layers']) or set(layers) & set(plan.get('protected_layers', []))):
        raise ValueError('request must name distinct unprotected routing layers')
    width = positive(request.get('width_mm', .2))
    widths = request.get('net_widths', {})
    if not isinstance(widths, dict) or not set(widths) <= set(board['nets']):
        raise ValueError('invalid per-net width overrides')
    for v in widths.values():
        positive(v)
    c = board.get('constraints') or {}
    via = request.get('via')
    if via is not None:
        if not isinstance(via, dict) or set(via) != {'diameter_mm', 'drill_mm'}:
            raise ValueError('via requires explicit diameter and drill')
        if plan.get('protected_layers') and not plan.get('via_transit'):
            raise ValueError('through vias across protected layers require a separate reviewed transit policy')
        vd, dr = positive(via['diameter_mm']), positive(via['drill_mm'])
        if (vd <= dr or vd < (c.get('via_diameter_mm') or 0)-TOL
                or dr < (c.get('via_drill_mm') or 0)-TOL or (vd-dr)/2 < (c.get('via_ring_mm') or 0)-TOL):
            raise ValueError('via below effective fabrication minimum')
    limit = request.get('max_options_per_pad', 24)
    max_pads = request.get('max_pads', 128)
    seconds = positive(request.get('time_limit_s', 10))
    radius = positive(request.get('radius_mm', 7.5))
    if (type(limit) is not int or not 1 <= limit <= 96 or type(max_pads) is not int
            or not 1 <= max_pads <= 128 or seconds > 60 or radius > 15):
        raise ValueError('constructive fanout search budget exceeded')
    grid = request.get('grid_mm')
    if grid is not None and (not .05 <= positive(grid) <= .25 or (2*radius/grid+1)**2 > 100000):
        raise ValueError('grid step or grid cell budget exceeded')
    return layers, width, widths, via, limit, max_pads, seconds, radius, grid


def _options(space, pad, part, dims, layers, via, radius, limit, other_pads, grid, neck=None, peer_pads=(), contract=None):
    board, net, pid = space.board, pad['net'], pad['id']
    envelope = shape(part['envelope'])
    start = pad['at']
    base_id = 'construct:' + pid
    options = []
    seen = set()
    origin = part['origin']
    directions = sorted(DIRECTIONS, key=lambda d: -sum((start[i]-origin[i])*d[i] for i in range(2)))

    trunks = dict(dims)
    if neck:
        c = board.get('constraints') or {}
        dims = {l: (max(neck['min_width_mm'], c.get('track_width_mm') or 0,
                         (constraint_layer(board,l) or {}).get('min_track_width') or 0,
                         c.get('net_min_track_width_mm',{}).get(net,0))
                    if l in pad['layers'] else w) for l,w in trunks.items()}

    def segments(points, layer):
        return [{'id': '', 'net': net, 'layer': layer, 'a': a, 'b': b, 'width_mm': dims[layer]}
                for a, b in zip(points, points[1:]) if math.dist(a,b)>TOL]

    cache = {}
    def track_shape(t, onward=False):
        key = (t['layer'], tuple(t['a']), tuple(t['b']), t['width_mm'], onward)
        if key not in cache:
            g = track_copper(t)
            cache[key] = g if space.legal(net, t['layer'], g, onward=onward) else None
        return cache[key]

    def check_tracks(ts):
        return all(track_shape(t) is not None for t in ts)

    def widened(ts):
        if not neck:
            return ts
        # Try the earliest feasible width transition. Only the contiguous
        # launch on the source layer may be narrow; the rest is full width.
        wide = lambda t: {**t, 'width_mm':trunks[t['layer']]}
        full = [wide(t) for t in ts]
        if check_tracks(full):
            return full
        prefix = []
        used = 0.
        for i,t in enumerate(ts):
            if t['layer'] != ts[0]['layer']:
                break
            length = math.dist(t['a'],t['b'])
            budget = neck['max_length_mm']-used
            if budget <= TOL:
                break
            top = min(length,budget)
            splits = sorted({min(top,float(x)) for x in np.arange(.1,top+.1,.1)} | {top})
            for split in splits:
                a = prefix.copy()
                if split >= length-TOL:
                    a.append(t)
                    b = [wide(z) for z in ts[i+1:]]
                else:
                    point = [round(x+(y-x)*split/length,6) for x,y in zip(t['a'],t['b'])]
                    a.append({**t,'b':point})
                    b = [wide({**t,'a':point})]+[wide(z) for z in ts[i+1:]]
                if b and check_tracks(a+b):
                    return a+b
            prefix.append(t); used += length
        return None

    def add(ts, v, land_hole, destination, onward, family):
        if not ts:
            return
        if contract and not gate.pad_requirement_matches(contract, destination, ts, [v] if v else []):
            return
        ts = widened(ts)
        if ts is None:
            return
        if onward is not None:
            onward = {**onward, 'width_mm':trunks[onward['layer']]}
        if not ts or not check_tracks(ts):
            return
        if onward is not None:
            if track_shape(onward, onward=True) is None:
                return
            # Match the independent verifier's corridor endpoint rule even
            # for same-net vias already present in the seed.
            endpoint, layer = destination['at'], destination['layer']
            if any(layer in existing['layers'] and
                   math.dist(endpoint, existing['at']) <
                   existing['diameter_mm']/2 + onward['width_mm']/2 - TOL
                   for existing in board['vias']):
                return
        key = (tuple((t['layer'],tuple(t['a']),tuple(t['b'])) for t in ts),
               tuple(v['at']) if v else (), tuple(onward['b']) if onward else (), destination['id'])
        if key in seen:
            return
        seen.add(key)
        items = defaultdict(list)
        for t in ts:
            items[t['layer']].append(track_shape(t))
        if onward:
            items[onward['layer']].append(track_shape(onward, onward=True))
        if v:
            for l in board['layers']:
                items[l].append(land_hole[0])
        gs = {l: unary_union(g) for l,g in items.items()}
        cost = sum(math.dist(t['a'],t['b']) for t in ts) + (2 if v else 0) + (1 if onward else 0)
        options.append({'pid':pid,'net':net,'tracks':ts,'via':v,'hole':land_hole[1] if v else None,
                        'geoms':gs,'dest':destination,'onward':onward,'cost':cost,'family':family,
                        'peer':destination['id'] if destination['kind']=='peer' else None,
                        'full_width':all(t['width_mm']>=trunks[t['layer']]-TOL for t in ts)})

    def corridor(prefix, v, lh, a, l, d, family):
        if contract:
            return
        width = trunks[l]
        margin = clearance(board, net, None, l)
        # Step to the first legal endpoint beyond the package, then reserve
        # the exact onward segment that the independent gate will recheck.
        target = envelope.buffer(width/2 + margin + .01)
        for distance in np.arange(.25, radius + .001, .25):
            b = _point(a,d,float(distance))
            if math.dist(start,b) > radius:
                break
            if target.covers(Point(b)):
                continue
            if v and math.dist(b,v['at']) < v['diameter_mm']/2 + width/2 + TOL:
                continue
            ts = prefix + segments([a,b],l)
            if not check_tracks(ts):
                # Longer collinear segments cannot escape an earlier obstacle.
                break
            tail_len = max(1., 4*(width+margin))
            accepted = 0
            for od in sorted(DIRECTIONS,key=lambda z:-sum(x*y for x,y in zip(d,z))):
                if sum(x*y for x,y in zip(d,od)) < -TOL:
                    continue
                end = _point(b,od,tail_len)
                onward = segments([b,end],l)[0]
                prior = len(options)
                add(ts,v,lh,{'kind':'corridor','id':'','layer':l,'at':b,'onward_at':end},onward,family)
                accepted += len(options) - prior
                if accepted >= 3:
                    break
            if accepted:
                break

    def plane_options(prefix, v, lh, family):
        if v is None or contract:
            return
        for region in board['regions']:
            if region['net'] != net or region.get('fill_status') == 'provisional':
                continue
            rid, layer = region['id'], region['layer']
            if rid in space.transit_ids:
                # This is prospective; final gate independently refills and
                # proves the same-net contact and reference window survival.
                target = shape(region['shape'])
            else:
                target = unary_union([g for i,n,g,k,_ in space.cu[layer]
                    if k=='region' and n==net and (i==rid or i.startswith(rid+':fill:'))])
            if target.intersects(lh[0]) and target.difference(envelope).area > TOL:
                add(prefix,v,lh,{'kind':'plane','id':rid,'layer':layer},None,('plane',family,rid))

    def grid_options(l):
        if grid is None:
            return
        search = _Grid(space, net, l, start, dims[l], radius, grid)
        if not search.reachable:
            return
        target = envelope.buffer(trunks[l]/2 + clearance(board,net,None,l) + .01)
        outside = ~intersects_xy(target, search.X, search.Y)
        # Diversified endpoints, sampled by exit sector, not merely the
        # globally shortest path (which would miss alternate channels).
        for sector, choices in (search.sample(outside, 3) if not contract else ()):
            for idx in choices:
                pts = search.path(idx)
                if len(pts)<2:
                    continue
                ts = segments(pts,l)
                a,b = pts[-2:]
                dx,dy = b[0]-a[0],b[1]-a[1]
                length = max(1.,4*(trunks[l]+clearance(board,net,None,l)))
                for d in sorted(DIRECTIONS,key=lambda d:-(dx*d[0]+dy*d[1])):
                    if dx*d[0]+dy*d[1]<-TOL:
                        continue
                    end = _point(b,d,length)
                    tail = segments([b,end],l)[0]
                    add(ts,None,None,{'kind':'corridor','id':'','layer':l,'at':b,'onward_at':end},tail,('grid',sector))
        for other in [*other_pads,*peer_pads]:
            if l not in other['layers']:
                continue
            target_mask = intersects_xy(shape(other['shape']),search.X,search.Y)
            indices = np.flatnonzero(target_mask.ravel() & np.isfinite(search.dist))
            for idx in sorted(indices,key=lambda i:search.dist[i])[:3]:
                kind='peer' if other['part']==pad['part'] else 'pad'
                add(segments(search.path(idx),l),None,None,{'kind':kind,'id':other['id'],'layer':l},None,('grid-'+kind,other['id']))
        if not via or contract:
            return
        # Search bent launch paths to nearby via sites, then construct a
        # full target-layer continuation. Try bounded distinct radial bands.
        for low,high in ((.55,1.1),(1.1,1.8),(1.8,2.6),(2.6,3.3)):
            for sector,choices in search.sample((search.radial>=low)&(search.radial<high),12):
                for idx in choices:
                    pts=search.path(idx)
                    if len(pts)<2:
                        continue
                    a=pts[-1];lh=space.via(net,a,via['diameter_mm'],via['drill_mm'])
                    if lh is None:
                        continue
                    prefix=segments(pts,l)
                    if not check_tracks(prefix):
                        continue
                    v={'id':'','net':net,'at':a,'layers':list(board['layers']),**via}
                    before=len(options)
                    plane_options(prefix,v,lh,("grid",sector))
                    for target_layer in layers:
                        if target_layer==l or target_layer not in dims:
                            continue
                        for d in directions:
                            corridor(prefix,v,lh,a,target_layer,d,('grid-via',sector,target_layer))
                    if len(options)>before:
                        break

    for l in layers:
        if l not in pad['layers'] or l not in dims:
            continue
        grid_options(l)
        # Direct same-net connections can be far shorter than a corridor.
        for other in [*other_pads,*peer_pads]:
            if l not in other['layers'] or math.dist(start,other['at']) > radius:
                continue
            for pts in _routes(start,other['at']):
                kind='peer' if other['part']==pad['part'] else 'pad'
                add(segments(pts,l),None,None,{'kind':kind,'id':other['id'],'layer':l},None,(kind,other['id']))
        if contract and not via:
            continue
        for d in directions:
            corridor([],None,None,start,l,d,('direct',d))
        for d in directions:
            for dist in (.45,.85,1.25):
                a = _point(start,d,dist)
                prefix = segments([start,a],l)
                if not check_tracks(prefix):
                    break
                for od in directions:
                    if abs(sum(x*y for x,y in zip(d,od))) < .999:
                        corridor(prefix,None,None,a,l,od,('bend',d))
        if not via:
            continue
        # Inward, outward and tangential via locations, with a real second
        # layer continuation. No naked via is ever a candidate.
        for d in directions:
            for dist in (.65, .85, 1.1, 1.4, 1.8, 2.3):
                a = _point(start,d,dist)
                prefix = segments([start,a],l)
                if not check_tracks(prefix):
                    break
                lh = space.via(net,a,via['diameter_mm'],via['drill_mm'])
                if lh is None:
                    continue
                v = {'id':'','net':net,'at':a,'layers':list(board['layers']),**via}
                plane_options(prefix,v,lh,d)
                for target in layers:
                    if target == l or target not in dims:
                        continue
                    for od in directions:
                        corridor(prefix,v,lh,a,target,od,('via',d,target))
                    for other in other_pads:
                        if target not in other['layers'] or math.dist(start,other['at']) > radius:
                            continue
                        for pts in _routes(a,other['at']):
                            add(prefix+segments(pts,target),v,lh,{'kind':'pad','id':other['id'],'layer':target},None,('via-pad',d,target))
    # Diversify the retained catalog rather than keeping only nearly identical
    # shortest routes; conflict allocation can then choose alternate topology.
    options.sort(key=lambda o:o['cost'])
    families = defaultdict(list)
    for o in options:
        families[str(o['family'])].append(o)
    selected = []
    while families and len(selected)<limit:
        for f in sorted(families,key=lambda f:families[f][0]['cost']):
            selected.append(families[f].pop(0))
            if not families[f]:
                del families[f]
            if len(selected)==limit:
                break
    for o in selected:
        o['tracks'] = copy.deepcopy(o['tracks'])
        o['via'] = copy.deepcopy(o['via'])
        for i,t in enumerate(o['tracks']):
            t['id'] = gate.reservation_id(board, f'{base_id}:t:{i}')
        if o['via']:
            o['via']['id'] = gate.reservation_id(board, base_id+':v')
        if o['dest']['kind']=='corridor':
            o['dest']['id']=o['tracks'][-1]['id']
    return selected, len(options)


def _allocate(board, options, seconds, priority=(), *, recovery=None):
    """Maximum coverage over a finite catalog; no global feasibility claim."""
    if not options:
        return [], 'no-candidates', 0
    priority = set(priority)
    by_pad = defaultdict(list)
    for i,o in enumerate(options):
        by_pad[o['pid']].append(i)
    pairs = defaultdict(set)

    def conflict(i, j, kind):
        pairs[tuple(sorted((i, j)))].add(kind)
    for l in board['layers']:
        entries = [(i,o['geoms'][l]) for i,o in enumerate(options) if l in o['geoms']]
        tree = STRtree([g for _,g in entries])
        maxgap = max(clearance(board,n,None,l) for n in [None,*board['nets']])
        for j,(i,g) in enumerate(entries):
            a = options[i]
            for k in tree.query(g.buffer(maxgap+TOL)):
                k=int(k)
                if k<=j:continue
                z,h=entries[k]; b=options[z]
                if a['pid']==b['pid'] or a['net']==b['net']:continue
                if g.intersects(h) or g.distance(h)<clearance(board,a['net'],b['net'],l)-TOL:
                    conflict(i, z, "copper-clearance:" + l)
    drills=[(i,o['hole']) for i,o in enumerate(options) if o['hole'] is not None]
    tree=STRtree([h for _,h in drills]); gap=hole_spacing(board)
    for j,(i,h) in enumerate(drills):
        for k in tree.query(h.buffer(gap+TOL)):
            k=int(k)
            if k<=j:continue
            z,g=drills[k]
            if options[i]['pid']!=options[z]['pid'] and h.distance(g)<gap-TOL:
                conflict(i, z, "drill-spacing")
    c = board.get('constraints') or {}
    hole_gap = max(board['rules']['hole_clearance_mm'], c.get('hole_clearance_mm') or 0)
    for i,o in enumerate(options):
        if o['onward'] is None:
            continue
        g = track_copper(o['onward'])
        for k in tree.query(g.buffer(hole_gap+TOL)):
            z,h = drills[int(k)]
            if o['pid'] != options[z]['pid'] and o['net'] != options[z]['net'] and (
                    g.intersects(h) or g.distance(h)<hole_gap-TOL):
                conflict(i, z, "onward-track-to-drill")
    # A corridor endpoint must clear all selected via lands, including
    # same-net vias. Copper clearance alone cannot express this obligation.
    via_options = [(i, o['via']) for i, o in enumerate(options) if o.get('via')]
    if via_options:
        via_index = STRtree([Point(v['at']) for _, v in via_options])
        max_radius = max(v['diameter_mm']/2 for _, v in via_options)
        for i, o in enumerate(options):
            if o['onward'] is None or o.get('dest', {}).get('kind') != 'corridor':
                continue
            endpoint = Point(o['dest']['at'])
            radius = o['onward']['width_mm']/2
            for k in via_index.query(endpoint.buffer(radius+max_radius+TOL)):
                z, v = via_options[int(k)]
                if (o['pid'] != options[z]['pid'] and o['dest']['layer'] in v['layers']
                        and endpoint.distance(Point(v['at'])) < radius+v['diameter_mm']/2-TOL):
                    conflict(i, z, "onward-end-to-via:" + o["dest"]["layer"])
    groups=list(by_pad.values())+list(sorted(pairs))
    rows=[];cols=[];coeff=[];lower=[];upper=[]
    for j,group in enumerate(groups):
        rows.extend([j]*len(group));cols.extend(group);coeff.extend([1]*len(group))
        lower.append(0.);upper.append(1.)
    dependencies={}
    for i,o in enumerate(options):
        if o.get('peer') is None:
            continue
        # One hop only: the peer must independently reach a real destination
        # with a full-width path. No cyclic proof or shared narrow launch.
        eligible=[j for j in by_pad.get(o['peer'],[]) if not options[j].get('peer')
                  and options[j].get('full_width') and options[j]['net']==o['net']]
        dependencies[i]=set(eligible)
        j=len(lower)
        rows.extend([j]*(1+len(eligible)));cols.extend([i,*eligible]);coeff.extend([1,*([-1]*len(eligible))])
        lower.append(-np.inf);upper.append(0.)
    n=len(options)
    mat=coo_matrix((coeff,(rows,cols)),shape=(len(lower),n)).tocsc()
    # Coverage dominates all possible secondary length/via preferences.
    scale=(len(by_pad)+1)*(1+max(o['cost'] for o in options))
    # Critical contracted destinations dominate ordinary coverage; a cheap
    # generic corridor must not displace an engineering-required launch.
    critical_scale = scale * (len(by_pad)+1)
    costs=np.array([-scale-(critical_scale if o['pid'] in priority else 0)
                    +o['cost']+i/(n+1)*1e-5 for i,o in enumerate(options)])
    result=milp(costs,integrality=np.ones(n),bounds=Bounds(0,1),
                constraints=LinearConstraint(mat,lower,upper),options={'time_limit':seconds,'mip_rel_gap':0.})
    selected=[i for i,x in enumerate(result.x) if x>.5] if result.x is not None else []
    chosen=set(selected)
    if (any(len(chosen.intersection(g))>1 for g in groups) or
            any(i in chosen and not chosen.intersection(eligible) for i,eligible in dependencies.items())):
        raise ValueError('allocator returned infeasible assignment')
    status = 'catalog-optimal' if result.status==0 else 'bounded'
    if result.status != 0:
        # HiGHS can reach its time bound before producing an incumbent.
        # Keep a deterministic feasible partial assignment in that case;
        # never report a bounded search as an impossibility proof.
        adjacency=defaultdict(set)
        for i,j in pairs:
            adjacency[i].add(j);adjacency[j].add(i)
        greedy=[];blocked=set();remaining=set(by_pad)
        while remaining:
            eligible={p:[i for i in by_pad[p] if i not in blocked and i not in dependencies] for p in remaining}
            p=min(remaining,key=lambda p:(p not in priority,len(eligible[p]),p))
            remaining.remove(p)
            if not eligible[p]:continue
            i=min(eligible[p],key=lambda i:(sum(options[j]['pid'] in remaining for j in adjacency[i]),options[i]['cost'],i))
            greedy.append(i);blocked.update(adjacency[i])
        occupied={options[i]['pid'] for i in greedy}
        for i,eligible in sorted(dependencies.items(),key=lambda pair:(options[pair[0]]['cost'],pair[0])):
            if (options[i]['pid'] not in occupied and i not in blocked and set(greedy).intersection(eligible)):
                greedy.append(i);blocked.update(adjacency[i]);occupied.add(options[i]['pid'])
        quality=lambda values:(sum(options[i]['pid'] in priority for i in values),len(values),-sum(options[i]['cost'] for i in values))
        if quality(greedy)>quality(selected):
            selected=sorted(greedy);status='bounded-greedy'
    if recovery is not None:
        chosen = set(selected)
        selected_pads = {options[i]['pid'] for i in chosen}
        conflicts_by_option = defaultdict(list)
        for (i, j), kinds in pairs.items():
            if j in chosen:
                conflicts_by_option[i].append((options[j]['pid'], kinds))
            if i in chosen:
                conflicts_by_option[j].append((options[i]['pid'], kinds))
        for pid, indices in sorted(by_pad.items()):
            if pid in selected_pads:
                continue
            blockers = defaultdict(set)
            reasons = defaultdict(set)
            peers = defaultdict(set)
            open_count = 0
            for i in indices:
                related = conflicts_by_option[i]
                missing_peer = i in dependencies and not chosen.intersection(dependencies[i])
                for other, kinds in related:
                    blockers[other].add(i)
                    reasons[other].update(kinds)
                if missing_peer:
                    peers[options[i]['peer']].add(i)
                if not related and not missing_peer:
                    open_count += 1
            recovery[pid] = {
                'retained_candidates': len(indices),
                'candidates_unblocked_by_current_selection': open_count,
                'selected_blockers': [
                    {'pad': other, 'blocked_candidates': len(blockers[other]),
                     'reasons': sorted(reasons[other])}
                    for other in sorted(blockers, key=lambda p: (-len(blockers[p]), p))
                ],
                'unsatisfied_shared_peers': [
                    {'pad': other, 'affected_candidates': len(peers[other])}
                    for other in sorted(peers)
                ],
            }
    return selected,status,len(pairs)


def _placement_pressure(board, allocation, failed_pads):
    """Aggregate blockers by distinct pads, not by search sampling density."""
    parts = {p['id']: p['part'] for p in board['pads']}
    kinds = {r['id']: kind for kind in ('pads', 'tracks', 'vias', 'regions')
             for r in board[kind]}
    groups = defaultdict(set)
    for pad in failed_pads:
        for row in allocation.get('blocker_diagnostics', {}).get(pad, ()):
            reason, obj = row['reason'], row['object']
            if not obj:
                continue
            base, sep, index = obj.rpartition(':fill:')
            if obj not in kinds and sep and index.isdecimal() and kinds.get(base) == 'regions':
                obj = base
            groups[reason, obj].add(pad)
        for row in allocation.get('joint_recovery', {}).get('pads', {}).get(pad, {}).get('selected_blockers', ()):
            groups['competing-escape', row['pad']].add(pad)

    rows = []
    for (reason, obj), pads in groups.items():
        kind = kinds.get(obj)
        if reason == 'competing-escape':
            action = 'compare a joint escape or an alternate via bank'
        elif kind == 'regions' or reason in {'keepout', 'tuning-window', 'board-edge'}:
            action = 'preserve the boundary; test a different side, layer, or via bank first'
        elif kind == 'pads' and any(parts.get(obj) != parts.get(p) for p in pads):
            action = 'test moving or rotating eligible neighboring parts before freezing placement'
        else:
            action = 'inspect the local launch and test a legal alternate'
        rows.append({'reason': reason, 'object': obj, 'object_kind': kind,
                     'object_part': parts.get(obj), 'affected_pads': sorted(pads),
                     'affected_pad_count': len(pads), 'suggested_trial': action})
    rows.sort(key=lambda r: (-r['affected_pad_count'], r['reason'], r['object']))
    return {'observed_obstacles': len(rows), 'highest_pressure': rows[:8],
            'scope': 'Sampled rejections and retained candidate conflicts only; not proof of causation, permission to move locked geometry, or a routability guarantee.'}


def _requirement_review(board, plan, request, allocation, report):
    """Measured package evidence for escalation, never an approval or impossibility proof."""
    pads = {p['id']: p for p in board['pads']}
    by_part = defaultdict(list)
    for p in pads.values():
        by_part[p['part']].append(p)
    c = board.get('constraints') or {}
    via = request.get('via')
    rows = []
    for row in report['pads']:
        if not row.get('required') or row['status'] == 'pass':
            continue
        pad = pads[row['pad']]
        local = shape(pad['shape'])
        neighbors = []
        for peer in by_part[pad['part']]:
            layers = sorted(set(pad['layers']) & set(peer['layers']))
            if peer['id'] == pad['id'] or not layers:
                continue
            gap = local.distance(shape(peer['shape']))
            neighbors.append({'pad': peer['id'], 'net': peer['net'], 'layers': layers,
                              'center_spacing_mm': round(math.dist(pad['at'], peer['at']), 6),
                              'copper_gap_mm': round(gap, 6),
                              'same_net': pad['net'] == peer['net']})
        nearest = sorted(neighbors, key=lambda r: (r['copper_gap_mm'], r['pad']))[:4]
        spec = plan.get('net_requirements', {}).get(pad['net'], {})
        contract = plan.get('pad_requirements', {}).get(pad['id'])
        targets = [{'pad': t, 'center_distance_mm':round(math.dist(pad['at'],pads[t]['at']),6),
                    'copper_gap_mm':round(local.distance(shape(pads[t]['shape'])),6)}
                   for t in contract['destination_pads']] if contract else []
        rows.append({'pad': pad['id'], 'part': pad['part'], 'net': pad['net'],
                     'local_pad_bounds_mm': list(local.bounds), 'nearest_package_lands': nearest,
                     'nominal_width_mm': (c.get('net_nominal', {}).get(pad['net']) or {}).get('track_width'),
                     'trunk_minimum_mm': spec.get('min_track_width_mm'),
                     'neckdown': plan.get('neckdowns', {}).get(pad['id']),
                     'critical_pad_requirement': contract, 'critical_target_distances':targets,
                     'retained_candidates': allocation['options_per_pad'].get(pad['id']),
                     'allocation_reason': allocation['unallocated'].get(pad['id'], 'audit-failed')})
    return {'status': 'blocked-review' if report['status'] != 'pass' else 'no-blocker-detected',
            'board_digest': allocation['board_digest'], 'plan_digest': allocation['plan_digest'],
            'request_digest': allocation['request_digest'], 'affected_pads': rows,
            'placement_pressure': _placement_pressure(board, allocation, (r['pad'] for r in rows)),
            'effective_constraints_fingerprint': board.get('constraints_fingerprint'),
            'fabrication_minima': {k: c.get(k) for k in ('track_width_mm', 'via_diameter_mm',
                'via_drill_mm', 'via_ring_mm', 'clearance_mm')},
            'requested_via': via,
            'equal_drill_center_spacing_mm': round(via['drill_mm'] + hole_spacing(board), 6) if via else None,
            'hole_to_hole_clearance_mm': hole_spacing(board),
            'decision_rule': ('Show measured geometry and rule provenance; compare compliant alternatives and '
                'isolated hypothetical dimensions. If a material requirement change is needed or compliant '
                'correction is exhausted, request and record a human decision before proceeding.'),
            'limitations': ('Land gaps are measured pair distances, not proof of a straight usable channel. '
                'A via between two foreign-net boundaries needs its land diameter plus both clearances. '
                'Bounded search failure does not establish global unroutability. No approval is inferred.')}


def construct(board, request, seed=None):
    validate(board)
    if (board.get('constraints') or {}).get('unsupported'):
        raise ValueError('unsupported fabrication constraints')
    plan=copy.deepcopy(seed if seed is not None else gate.existing_plan(board))
    if plan.get('schema')!=gate.SCHEMA or plan.get('placement_digest')!=gate.placement_key(board):
        raise ValueError('constructive planning requires a current revision-bound seed')
    layers,width,widths,via,limit,max_pads,seconds,radius,grid=_request(board,plan,request)
    from .neckdown import policies
    neckdowns = policies(board,plan)
    contracted = gate.pad_requirements(board,plan)
    combined,_=gate._merge(board,plan)
    if any(isinstance(r.get('destination'),dict) and r['destination'].get('kind')=='corridor'
           for r in plan['pads']):
        seed_report,_ = gate.verify(board,plan)
        for row in seed_report['pads']:
            if row.get('onward_reservation') and not any(t['id']==row['onward_reservation']['id'] for t in combined['tracks']):
                combined['tracks'].append(row['onward_reservation'])
    space=_Space(combined,plan)
    pads=space.pads; parts={p['id']:p for p in board['parts']}
    pending=[r for r in plan['pads'] if r['strategy']=='unresolved']
    if len(pending)>max_pads:
        raise ValueError('unresolved pad count exceeds constructive search budget')
    c=board.get('constraints') or {}; nominal=c.get('net_nominal',{})
    options=[];counts={};generated={};blockers={}
    pending_ids={r['pad'] for r in pending}
    shared=plan.get('shared_escape_nets',{})
    for row in sorted(pending,key=lambda r:r['pad']):
        p=pads[row['pad']]; net=p['net']; spec=plan.get('net_requirements',{}).get(net,{})
        nominal_width=(nominal.get(net) or {}).get('track_width') or 0
        w=widths.get(net,max(width,nominal_width))
        dims={l:max(w,c.get('track_width_mm') or 0,(constraint_layer(board,l) or {}).get('min_track_width') or 0,
                    c.get('net_min_track_width_mm',{}).get(net,0),spec.get('min_track_width_mm',0))
              for l in layers if l in spec.get('allowed_layers',layers)}
        v=via
        if v and (not spec.get('allow_vias', True) or v['diameter_mm']<spec.get('min_via_diameter_mm',0)-TOL or v['drill_mm']<spec.get('min_via_drill_mm',0)-TOL):
            v=None
        targets=sorted((q for q in pads.values() if q['net']==net and q['part']!=p['part']),key=lambda q:math.dist(p['at'],q['at']))[:6]
        contract=contracted.get(p['id'])
        if contract:
            dims={l:w for l,w in dims.items() if l in contract['allowed_layers']}
            if contract['max_vias']==0:
                v=None
            targets=[pads[i] for i in contract['destination_pads']]
        space.rejections.clear()
        peers=sorted((q for q in pads.values() if not contract and net in shared and q['net']==net and
                      q['part']==p['part'] and q['id']!=p['id'] and q['id'] in pending_ids),
                     key=lambda q:math.dist(p['at'],q['at']))[:6]
        opts,total=_options(space,p,parts[p['part']],dims,layers,v,radius,limit,targets,grid,neckdowns.get(p['id']),peers,contract)
        options.extend(opts); counts[p['id']]=len(opts);generated[p['id']]=total
        blockers[p['id']]=[{'reason':reason,'object':identifier,'rejected_checks':n}
                          for (reason,identifier),n in space.rejections.most_common(8)]
    recovery = {}
    chosen,solver,conflicts=_allocate(combined,options,seconds,contracted,recovery=recovery)
    by_pad={r['pad']:r for r in plan['pads']}
    known={r['id'] for kind in ('pads','tracks','vias','regions') for r in combined[kind]}
    selected_by_pad={options[i]['pid']:options[i] for i in chosen}
    for i in chosen:
        o=options[i]; rows=o['tracks']+([o['via']] if o['via'] else [])
        if any(r['id'] in known for r in rows):
            raise ValueError('constructive reservation identity collision')
        known.update(r['id'] for r in rows)
        plan['tracks'].extend(o['tracks'])
        if o['via']:plan['vias'].append(o['via'])
        if o.get('peer'):
            peer=selected_by_pad[o['peer']]
            items=[r['id'] for r in rows]+[o['peer']]+[r['id'] for r in peer['tracks']]
            if peer['via']:items.append(peer['via']['id'])
            by_pad[o['pid']].update(strategy='constructed-shared',items=items,destination=copy.deepcopy(peer['dest']))
        else:
            by_pad[o['pid']].update(strategy='constructed-'+('via' if o['via'] else 'direct'),
                                     items=[r['id'] for r in rows],destination=o['dest'])
    report,svg=gate.verify(board,plan)
    allocation={'schema':'pcb-fanout-construction/1','board_digest':digest(board),'request_digest':digest(request),
                'plan_digest':digest(plan),'solver':solver,'generated_candidates':sum(generated.values()),
                'retained_candidates':len(options),'pair_conflicts':conflicts,'requested_pads':len(pending),
                'allocated_pads':len(chosen),'options_per_pad':counts,'generated_per_pad':generated,
                'unallocated':{r['pad']:('no-candidate' if not counts[r['pad']] else 'joint-conflict-or-budget')
                               for r in pending if by_pad[r['pad']]['strategy']=='unresolved'},
                'blocker_diagnostics':{pid:blockers[pid] for pid in counts if by_pad[pid]['strategy']=='unresolved'},
                'joint_recovery': {'scope': 'Retained routes against this selection only; counts can overlap.',
                                   'pads': recovery},
                'audit_status':report['status'],'scope':'finite local catalog; rejection counts are diagnostic samples, not proven causal blockers; no global routability or approval claim'}
    if contracted:
        allocation['critical_pad_contracts']={'required':len(contracted),
            'verified':sum(r['status']=='pass' for r in report['pads'] if r['pad'] in contracted),
            'priority':'critical contracted pad coverage, then total coverage, then cost'}
    allocation['requirement_review'] = _requirement_review(board, plan, request, allocation, report)
    return plan,allocation,report,svg


def cli(args):
    try:
        board=gate.load_board(args.board)
        request=json.loads(Path(args.request).read_text())
        seed=json.loads(Path(args.seed_plan).read_text()) if args.seed_plan else None
        out=Path(args.output)
        outputs=[out,out.with_suffix('.allocation.json'),out.with_suffix('.audit.json'),out.with_suffix('.audit.svg')]
        inputs=[Path(args.board),Path(args.request)]+([Path(args.seed_plan)] if args.seed_plan else [])
        if len({p.resolve() for p in outputs+inputs})!=len(outputs+inputs) or any(p.exists() for p in outputs):
            raise ValueError('constructive planning requires distinct new outputs')
        plan,allocation,report,svg=construct(board,request,seed)
        out.parent.mkdir(parents=True,exist_ok=True)
        for path,value in zip(outputs,(plan,allocation,report,svg)):
            path.write_text(value if isinstance(value,str) else json.dumps(value,indent=2,allow_nan=False)+'\n',encoding='utf-8')
        print(json.dumps({k:allocation[k] for k in ('solver','allocated_pads','requested_pads','audit_status')}))
        return 0 if report['status']=='pass' else 1
    except (OSError,ValueError,KeyError,TypeError) as e:
        print('fanout-plan: '+str(e))
        return 2


def add_parser(sub):
    p=sub.add_parser('fanout-plan',help='construct simultaneous escape draft and independently audit it')
    p.add_argument('board');p.add_argument('--request',required=True);p.add_argument('--seed-plan')
    p.add_argument('-o','--output',required=True);p.set_defaults(func=cli)
