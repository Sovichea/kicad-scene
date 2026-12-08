"""Experimental coplanar ordered timing-bundle planner.

Search one envelope, derive ordered lane offsets, optionally widen a common
straight run, and allocate tuning reservations from actual free geometry.
Outputs are proposals, not approval of new placement reservations.
"""
from __future__ import annotations
from copy import deepcopy
from collections import defaultdict
import heapq
import math
import itertools

import numpy as np
from shapely import intersects_xy
from shapely.geometry import LineString, box
from shapely.ops import unary_union

from ..track_geometry import (arc_meander, accordion_amplitude,
    accordion_train_dimensions, sweep_train_dimensions, sweep_angle, sweep_meander, arc_parameters, track_copper, track_centerline, track_length, track_tangent)
from .geometry import audit, clearance, constraint_layer, copper, digest, holes, positive, shape
from .group import _offset, _unit, _normal, _add, group_nets, audit_group, pair_spacing_measurement
from .placement import clean, preserves_connections
from .timing import _policy, _offset_piece, audit_timing
from .transaction import compact
from .tuning_windows import windows, window_region

DIRS=((1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1))

def _rounded(p): return [round(float(x),6) for x in p]

def _dot(a,b): return sum(x*y for x,y in zip(a,b))

def _layout(board,spec,policy):
    pads={p['id']:p for p in board['pads']}
    groups=[p['group'] for p in spec['pairs']]
    if any(g.get('sections') is not None or g.get('access_points') or g.get('tuning') or g.get('region_mm') or any(m.get('escapes') for m in g['members']) or g.get('escape_width_mm',g['width_mm'])!=g['width_mm'] for g in groups):
        raise ValueError('bundle proposal requires unrouted groups without manual sections, escapes or reservations')
    w,gap=groups[0]['width_mm'],groups[0]['gap_mm']; pitch=w+gap
    if any((g['width_mm'],g['gap_mm'])!=(w,gap) for g in groups):
        raise ValueError('bundle proposal requires uniform pair geometry')
    members=[m for g in groups for m in g['members']]
    if any(groups[0]['allowed_layers'][0] not in pads[m[k]]['layers'] for m in members for k in ('from','to')):
        raise ValueError('bundle pads must be accessible on the common layer')
    rows=[[pads[m[side]]['at'] for m in members] for side in ('from','to')]
    normals=[_unit(row[0],row[1]) for row in rows]
    if any(not any(math.dist(n,d)<1e-6 for d in DIRS[::2]) for n in normals):
        raise ValueError('bundle endpoints require cardinal pin banks')
    centers=[_rounded(np.mean(row,axis=0)) for row in rows]
    offsets=[[_dot([p[i]-c[i] for i in range(2)],n) for p in row] for row,c,n in zip(rows,centers,normals)]
    if any(math.dist(p,_add(c,n,d))>1e-6 for row,c,n,ds in zip(rows,centers,normals,offsets) for p,d in zip(row,ds)) or any(abs(a-b)>1e-6 for a,b in zip(*offsets)):
        raise ValueError('bundle pin banks must be ordered, collinear and have identical signed offsets')
    ds=offsets[0]
    inter=positive(policy.get('min_inter_pair_gap_mm',.15))
    if any(abs(ds[i+1]-ds[i]-pitch)>1e-6 for i in range(0,len(ds),2)) or any(ds[i+1]-ds[i]<w+inter-1e-6 for i in range(1,len(ds)-1,2)):
        raise ValueError('pair order or pin spacing incompatible with bundle')
    heads=[DIRS.index((round(n[1]),round(-n[0]))) for n in normals]
    return groups,centers,ds,heads,w,inter


def _routing_region(board, nets, layer, policy):
    """Hard caller-authorized area; never expand its boundary."""
    if 'routing_region' not in policy:
        if 'region_guard_mm' in policy: raise ValueError('region guard requires routing_region')
        return None,0.
    region=shape(policy['routing_region'])
    if policy['routing_region']['kind'] not in ('rect','polygon'):
        raise ValueError('routing region requires rectangle or polygon')
    guard=max(clearance(board,n,q,layer) for n in nets for q in [None,*board['nets']] if q!=n)
    if 'region_guard_mm' in policy:
        requested=positive(policy['region_guard_mm'],True)
        if requested<guard-1e-9:raise ValueError('region guard below effective clearance')
        guard=requested
    return region,guard


def _contains_copper(region, guard, copper):
    return region.covers(copper) and copper.distance(region.boundary)>=guard-1e-9


def _region_track_copper(track):
    # Straight round caps also need a conservative polygonal approximation.
    extra=0. if 'mid' in track else track['width_mm']/2*(1/math.cos(math.pi/64)-1)
    return track_copper(track,extra)


def audit_bundle_region(board,nets,layer,policy):
    """Independently verify physical tracks and proposed reservations.

    Fixed endpoint pads are not generated routing.
    """
    region,guard=_routing_region(board,nets,layer,policy)
    if region is None:return {'status':'unrestricted','violations':[]}
    bad=[];distances=[]
    for t in board['tracks']:
        if t['net'] not in nets:continue
        cu=_region_track_copper(t);distance=cu.distance(region.boundary)
        distances.append(distance if region.covers(cu) else -distance)
        if t['layer']!=layer or not _contains_copper(region,guard,cu):bad.append([t['id'],'outside routing region or guard'])
    for w in board.get('tuning_windows',[]):
        if not ({w['net'],w.get('partner_net')} & nets):continue
        if w['layer']!=layer or not region.covers(window_region(w)):bad.append([w['id'],'reservation outside routing region'])
    for key in ('vias','regions'):
        for item in board.get(key,[]):
            if item['net'] in nets:bad.append([item['id'],'unsupported bundle copper'])
    return {'status':'blocked' if bad else 'accepted','violations':bad,'region_area_mm2':region.area,
            'guard_mm':guard,'min_boundary_distance_mm':min(distances,default=None)}


def _backbones(board,groups,centers,offsets,headings,width,policy,region=None,region_guard=0.):
    """Heading-state A* over the full miter envelope. No per-pair search."""
    step=positive(policy.get('grid_mm',1.))
    if not .125<=step<=2: raise ValueError('bundle grid outside .125 to 2 mm')
    # Preserve the requested resolution when possible; smaller ordered banks
    # can have centers on a finer lattice than the original bundle.
    steps=sorted({step,step/2,step/4,.5,.4,.25,.2,.125},reverse=True)
    step=next((v for v in steps if .125<=v<=step+1e-9 and all(abs((b-a)/v-round((b-a)/v))<1e-6 for a,b in zip(*centers))),None)
    if step is None: return
    layer=groups[0]['allowed_layers'][0]; outline=shape(board['outline'])
    nets=set().union(*(group_nets(g) for g in groups)); excluded={m[k] for g in groups for m in g['members'] for k in ('from','to')}
    radius=(max(map(abs,offsets))+width/2)/math.cos(math.pi/8)+.02
    obstacles=[geom.buffer(radius+max(clearance(board,n,other,layer) for n in nets)) for id,other,geom,_,_ in copper(board)[layer] if id not in excluded]
    obstacles.extend(shape(k['shape']).buffer(radius) for k in board['keepouts'] if layer in k['layers'])
    obstacles.extend(g.buffer(radius) for w,g in windows(board) if w['layer']==layer)
    obstacles.extend(g.buffer(radius+board['rules']['hole_clearance_mm']) for id,g,_ in holes(board) if id not in excluded)
    edge=max(board['rules']['edge_clearance_mm'],(board.get('constraints') or {}).get('edge_clearance_mm') or 0,(constraint_layer(board,layer) or {}).get('min_edge_clearance') or 0)
    legal=outline.buffer(-edge-radius).difference(unary_union(obstacles))
    if region is not None:legal=legal.intersection(region.buffer(-region_guard-radius))
    domain=outline if region is None else outline.intersection(region)
    if domain.is_empty:return
    sx,sy=centers[0]; x0,y0,x1,y1=domain.bounds
    xs=sx+np.arange(math.ceil((x0-sx)/step),math.floor((x1-sx)/step)+1)*step
    ys=sy+np.arange(math.ceil((y0-sy)/step),math.floor((y1-sy)/step)+1)*step
    if len(xs)*len(ys)>250000: return
    if not len(xs) or not len(ys):return
    start=(int(np.argmin(abs(xs-sx))),int(np.argmin(abs(ys-sy))))
    end=(int(np.argmin(abs(xs-centers[1][0]))),int(np.argmin(abs(ys-centers[1][1]))))
    if math.dist([xs[start[0]],ys[start[1]]],centers[0])>1e-6 or math.dist([xs[end[0]],ys[end[1]]],centers[1])>1e-6:return
    nodes=intersects_xy(legal,xs[:,None],ys[None,:]); safe=legal.buffer(-step*math.sqrt(2)/4)
    edges=[intersects_xy(safe,(xs+dx*step/2)[:,None],(ys+dy*step/2)[None,:]) for dx,dy in DIRS]
    # A disk-shaped turn envelope is unnecessarily conservative at a BGA
    # launch: copper behind the pin bank cannot obstruct a straight exit.
    # Discover a short straight launch to the first legal grid point, checking
    # all actual offset tracks against obstacles, not just the centerline.
    terminal_copper=[(other,geom) for id,other,geom,_,_ in copper(board)[layer] if id not in excluded]
    fixed=[shape(k['shape']) for k in board['keepouts'] if layer in k['layers']]
    fixed += [g for w,g in windows(board) if w['layer']==layer]
    fixed += [g.buffer(board['rules']['hole_clearance_mm']) for id,g,_ in holes(board) if id not in excluded]
    usable=outline.buffer(-edge)
    if region is not None: usable=usable.intersection(region.buffer(-region_guard))
    member_nets=[m['net'] for g in groups for m in g['members']]
    def launch(node,head,reverse):
        if nodes[node]:return node
        dx,dy=DIRS[head];normal=(-dy,dx);sgn=-1 if reverse else 1
        a=np.array([xs[node[0]],ys[node[1]]]);limit=math.ceil((2*radius+2)/step)
        for k in range(1,limit+1):
            q=(node[0]+sgn*k*dx,node[1]+sgn*k*dy)
            if not (0<=q[0]<len(xs) and 0<=q[1]<len(ys)):return None
            b=np.array([xs[q[0]],ys[q[1]]])
            if not nodes[q]:continue
            ok=True
            for n,d in zip(member_nets,offsets):
                shift=np.asarray(normal)*d
                cu=LineString([a+shift,b+shift]).buffer(width/2+1e-5)
                if not usable.covers(cu) or any(cu.intersects(g) for g in fixed) or any(cu.distance(g)<clearance(board,n,other,layer)-1e-6 for other,g in terminal_copper):
                    ok=False;break
            if ok:return q
        return None
    start=launch(start,headings[0],False);end=launch(end,headings[1],True)
    if start is None or end is None:return
    # Count physical run length, not grid steps alone: diagonal steps
    # travel sqrt(2) times farther than cardinal steps.
    run_length=2*max(map(abs,offsets))*math.tan(math.pi/8)+width+.1
    run_min=[max(1,math.ceil(run_length/(step*math.hypot(*d)))) for d in DIRS]
    def heuristic(i,j):
        a,b=sorted((abs(i-end[0]),abs(j-end[1]))); return step*(b+(math.sqrt(2)-1)*a)
    max_states=policy.get('max_grid_states',220000)
    if type(max_states) is not int or not 1<=max_states<=1000000: raise ValueError('invalid grid search budget')
    # Alternate costs are deterministic, all use identical hard constraints.
    previous=set(); seen=set()
    for bend_cost in (2.,.65,5.):
        origin=(*start,headings[0],0); queue=[(heuristic(*start),0.,origin)]; cost={origin:0.}; parent={}; expanded=0; goal=None
        while queue and expanded<max_states:
            _,v,s=heapq.heappop(queue)
            if v!=cost.get(s): continue
            i,j,h,run=s; expanded+=1
            if (i,j)==end and h==headings[1] and run>=run_min[h]: goal=s; break
            for hh in (h,(h-1)%8,(h+1)%8):
                if hh!=h and run<run_min[h]:continue
                dx,dy=DIRS[hh]; ii,jj=i+dx,j+dy
                if not (0<=ii<len(xs) and 0<=jj<len(ys)) or not nodes[ii,jj] or not edges[hh][i,j]:continue
                rr=min(run_min[hh],run+1) if hh==h else 1
                new=(ii,jj,hh,rr); nv=v+step*math.hypot(dx,dy)+(bend_cost if hh!=h else 0)+(.18*step if (ii,jj) in previous and bend_cost!=2. else 0)
                if nv+1e-10<cost.get(new,math.inf):
                    cost[new]=nv;parent[new]=s;heapq.heappush(queue,(nv+heuristic(ii,jj),nv,new))
        if goal is None: continue
        states=[];p=goal
        while True:
            states.append(p)
            if p==origin: break
            p=parent[p]
        previous.update((i,j) for i,j,_,_ in states)
        pts=compact([centers[0],*[_rounded([xs[i],ys[j]]) for i,j,_,_ in reversed(states)],centers[1]])
        key=tuple(map(tuple,pts))
        if key not in seen:
            seen.add(key);yield pts,expanded


def _angular(board,nets):
    """Check actual joints, not the proposed centerline heading."""
    joints=defaultdict(list)
    for t in board['tracks']:
        if t['net'] not in nets:continue
        for k in ('a','b'):
            joints[t['net'],t['layer'],tuple(t[k])].append((track_tangent(t,k=='a'),'mid' in t))
    worst=0.; bad=[]
    for key,ts in joints.items():
        if len(ts)==1:continue
        if len(ts)!=2:bad.append([*key,'branch']);continue
        angle=math.degrees(math.acos(max(-1.,min(1.,-_dot(ts[0][0],ts[1][0])))))
        worst=max(worst,angle)
        if angle>(.01 if any(t[1] for t in ts) else 45.001):bad.append([*key,angle])
    return {'max_abrupt_change_deg':worst,'violations':bad}


def _bundle_spacing(board,groups,minimum):
    cu={g['id']:unary_union([track_copper(t) for t in board['tracks'] if t['net'] in group_nets(g)]) for g in groups}
    return min((a.distance(b) for a,b in itertools.combinations(cu.values(),2)),default=math.inf) >= minimum-1e-5


def _emit_layout(base,groups,backbone,offsets,bay=None):
    board=deepcopy(base);reports={};pads={p['id']:p for p in base['pads']}
    for i,g in enumerate(groups):
        d=(offsets[2*i]+offsets[2*i+1])/2
        center=_offset(backbone,d)
        if bay:
            j,begin,finish,pitch=bay; u=_unit(backbone[j],backbone[j+1]); n=_normal(backbone[j],backbone[j+1]); a=backbone[j]
            expanded=(i-(len(groups)-1)/2)*pitch; shift=expanded-d
            def at(t,v):return _add(_add(a,u,t),n,v)
            # One common bay. Each lane makes an ordered 45-degree expansion
            # and contraction; inner/outer transitions share the same axial interval.
            center=compact([*center[:j+1],at(begin,d),at(begin+abs(shift),expanded),at(finish-abs(shift),expanded),at(finish,d),*center[j+1:]])
        r={'id':g['id'],'status':'accepted','tracks':{},'lengths_mm':{},'escape_tracks':[],'transitions':[],'auxiliary':[],'tuning':[]}
        for rank,m in enumerate(g['members']):
            n=m['net'];path=_offset(center,(-.5+rank)*(g['width_mm']+g['gap_mm']))
            if math.dist(path[0],pads[m['from']]['at'])>1e-5 or math.dist(path[-1],pads[m['to']]['at'])>1e-5 or not LineString(path).is_simple: raise ValueError('invalid offset path or terminal')
            path[0]=pads[m['from']]['at'];path[-1]=pads[m['to']]['at'];pieces=[{'id':f"group:{g['id']}:{rank}:bundle:{k}",'net':n,'layer':g['allowed_layers'][0],'width_mm':g['width_mm'],'a':a,'b':b} for k,(a,b) in enumerate(zip(path,path[1:])) if a!=b]
            board['tracks'].extend(pieces);r['tracks'][n]=[t['id'] for t in pieces];r['lengths_mm'][n]=sum(map(track_length,pieces))
        reports[g['id']]=r
    return board,reports


def _bays(backbone,offsets,groups,policy):
    """Discover expansion locations from the routed backbone, no user lanes."""
    yield None
    margin=max(map(abs,offsets))*math.tan(math.pi/8)+1.
    for j,(a,b) in sorted(enumerate(zip(backbone,backbone[1:])),key=lambda x:-math.dist(*x[1])):
        length=math.dist(a,b)
        if a[0]!=b[0] and a[1]!=b[1]:continue
        for pitch in policy.get('bay_pitches_mm',([3.,2.75,2.5,2.25,2.,1.75,4.,5.] if 'routing_region' in policy else [3.,4.,5.])):
            if not 0<pitch<=8:raise ValueError('invalid bay pitch')
            shift=max(abs((i-(len(groups)-1)/2)*pitch-(offsets[2*i]+offsets[2*i+1])/2) for i in range(len(groups)))
            if length-2*margin-2*shift<6:continue
            # Prefer a bounded local expansion instead of fanning out across the board.
            for span in sorted({min(length-2*margin,2*shift+v) for v in (14.,18.,22.)}):
                for fraction in (0.,.5,1.):
                    begin=margin+(length-2*margin-span)*fraction
                    yield j,begin,begin+span,pitch


def _frame(angle):
    # Exact axes for cardinal runs, canonical positive-X diagonals.
    if angle==0:return (1.,0.),(0.,1.)
    if angle==90:return (0.,1.),(-1.,0.)
    t=math.radians(angle);u=(math.cos(t),math.sin(t));return u,(-u[1],u[0])


def _runs(board,r,names):
    lookup={t['id']:t for t in board['tracks']}; rows=[]
    for n in names:
        rows.append([lookup[i] for i in r['tracks'][n] if 'mid' not in lookup[i] and i not in r.get('escape_tracks',[])])
    for records in itertools.product(*rows):
        for angle in (0,90,45,-45):
            u,v=_frame(angle)
            if any(abs(_dot(t['a'],v)-_dot(t['b'],v))>2e-6 for t in records):continue
            ends=[sorted(_dot(t[k],u) for k in ('a','b')) for t in records]
            lo=max(e[0] for e in ends);hi=min(e[1] for e in ends)
            if hi-lo<1.:continue
            yield records,angle,lo,hi,sum(_dot(t['a'],v) for t in records)/len(records)


def _window_frame(angle,lo,hi,low,high):
    if angle==0:return {'axis':'x','bounds_mm':[lo,low,hi,high]}
    if angle==90:return {'axis':'y','bounds_mm':[-high,lo,-low,hi]}
    return {'axis':'u','angle_deg':angle,'bounds_mm':[lo,low,hi,high]}


def _shape_rank(option,single):
    area,amp,cells,span=option[:4]
    # Avoid excess decoupled length for single-member skew. For coupled
    # tuning use the fewest cells that fit the actual authorized free space.
    return (span,cells,area,amp) if single else (cells,area,span,amp)


def _min_radius(width,policy):
    return max(positive(policy.get('min_radius_mm',3*width)),
               positive(policy.get('min_edge_radius_mm',2.5*width))+width/2,
               (width+positive(policy.get('self_gap_mm',.15)))/2)


def _quality(tracks,policy):
    """Conservative sampled nonlocal clearance; local continuity is exempt."""
    from scipy.spatial import cKDTree
    violations=[];radii=[];edges=[];straights=[];near=0
    if not tracks:return {'violations':[['missing track path']]}
    width=tracks[0]['width_mm'];required=width+policy.get('self_gap_mm',.15)
    minstraight=policy.get('min_straight_mm',width)
    minimum=_min_radius(width,policy);adj=defaultdict(list)
    for i,t in enumerate(tracks):
        for k in ('a','b'):adj[tuple(t[k])].append(i)
        if 'mid' in t:
            radius=arc_parameters(t['a'],t['mid'],t['b'])[1];radii.append(radius);edges.append(radius-t['width_mm']/2)
            if radius<minimum-1e-5:violations.append([t['id'],'radius',radius,minimum])
        else:
            length=track_length(t);straights.append(length)
            if length<minstraight-1e-6:violations.append([t['id'],'short straight',length,minstraight])
    endpoints=[p for p,ids in adj.items() if len(ids)==1]
    if len(endpoints)!=2 or any(len(ids)>2 for ids in adj.values()):
        return {'violations':[*violations,['path is not an ordered open chain']]}
    point=endpoints[0];used=set();coords=[]
    while True:
        pending=[i for i in adj[point] if i not in used]
        if not pending:break
        i=pending[0];used.add(i);t=tracks[i];line=track_centerline(t);xy=list(line.coords)
        if tuple(t['a'])!=point:xy.reverse();point=tuple(t['a'])
        else:point=tuple(t['b'])
        coords.extend(xy if not coords else xy[1:])
    if len(used)!=len(tracks) or not LineString(coords).is_simple:
        violations.append(['disconnected or self-intersecting path'])
    else:
        path=LineString(coords);step=min(.02,required/10);length=path.length
        # Vectorized interpolation on the tessellated centerline.
        arr=np.asarray(coords);pos=np.r_[0.,np.cumsum(np.linalg.norm(np.diff(arr,axis=0),axis=1))]
        distances=np.linspace(0,length,math.ceil(length/step)+1)
        pts=np.column_stack([np.interp(distances,pos,arr[:,i]) for i in range(2)])
        pairs=cKDTree(pts).query_pairs(required+step+4e-6,output_type='ndarray')
        if len(pairs):
            nonlocal_pairs=pairs[(distances[pairs[:,1]]-distances[pairs[:,0]])>=2*required-step]
            near=len(nonlocal_pairs)
            if near:violations.append(['nonlocal self clearance',near])
    return {'violations':violations,'min_conductor_radius_mm':min(radii,default=None),
            'min_copper_edge_radius_mm':min(edges,default=None),'min_straight_mm':min(straights,default=None),
            'nonlocal_close_sample_pairs':near}


def audit_bundle_quality(board,nets,policy):
    """Re-run the same quality checks on imported physical copper."""
    result={n:_quality([t for t in board['tracks'] if t['net']==n],policy) for n in sorted(nets)}
    return {'nets':result,'violations':[[n,*v] for n,r in result.items() for v in r['violations']]}


def _tune_options(board,g,r,names,delta,policy,budget,allowed=None,region_guard=0.,*,pending_skew=False,preserve_run=False):
    """Enumerate real free-space reservations and their exact native arc edits."""
    w=g['width_mm'];half=(w+g['gap_mm'])/2 if len(names)==2 else 0.;layer=g['allowed_layers'][0]
    guard=max(policy.get('min_inter_pair_gap_mm',.15),max(clearance(board,n,q,layer) for n in names for q in [None,*board['nets']] if q!=n))
    selfgap=positive(policy.get('self_gap_mm',.15)); minimum=_min_radius(w,policy)
    margin=guard+w/2+half+.00005;leg=w+selfgap;options=[]
    for records,angle,lo,hi,mid in _runs(board,r,names):
        direction,normal=_frame(angle)
        if len(names)==2 and abs(abs(_dot(records[0]['a'],normal)-_dot(records[1]['a'],normal))-2*half)>2e-6:continue
        for cells in range(1,min(policy.get('max_cells',12),policy.get('max_skew_cells',3) if len(names)==1 else 64)+1):
            # Large physical radius is preserved even as the sweep decreases.
            for factor in (1.,1.25,1.5,2.):
                radius=(half+minimum+.00005)*factor
                theta=sweep_angle(delta,radius,cells)
                if theta is None or theta<math.radians(10):continue
                amp,span,extra=sweep_train_dimensions(radius,theta,cells)
                if amp>policy.get('max_amplitude_mm',3.) or hi-lo<span+2*(leg+margin):continue
                options.append((span*amp,amp,cells,span,None,angle,lo,hi,mid,records,radius,theta))
            # Retain the full rounded accordion for larger corrections in short runs.
            for sep in (2*(half+minimum)+.0001,2*(half+minimum)+.2,2*(half+minimum)+.5):
                amp=accordion_amplitude(delta/cells,policy.get('max_amplitude_mm',3.),sep,1.)
                radius,span,extra=accordion_train_dimensions(amp,sep,1.,cells)
                if abs(extra-delta)>1e-6 or radius<half+minimum+.00002 or hi-lo<span+2*(leg+margin):continue
                options.append((span*amp,amp,cells,span,sep,angle,lo,hi,mid,records,radius,None))
    existing=[(i,n,geom,kind) for i,n,geom,kind,_ in copper(board)[layer]]
    obstacles=[shape(k['shape']) for k in board['keepouts'] if layer in k['layers']]+[shape(p['envelope']) for p in board['parts']]+[geom for _,geom in windows(board)]
    edge=max(board['rules']['edge_clearance_mm'],(board.get('constraints') or {}).get('edge_clearance_mm') or 0,(constraint_layer(board,layer) or {}).get('min_edge_clearance') or 0)
    outline=shape(board['outline']).buffer(-edge)
    # Collect cheap legal placements across every eligible run before
    # generating copper. A deterministic local free-space proxy favors
    # using pockets beside existing boundaries over consuming open space.
    placements=[]
    # When another correction is still owed, prefer skew reservations that
    # preserve long contiguous parallel runs. This is a cheap geometric
    # look-ahead, not a substitute for checking the full coupled train.
    parallel=[]
    if preserve_run and len(names)==1:
        halfpair=(g['width_mm']+g['gap_mm'])/2
        for records,angle,lo,hi,mid in _runs(board,r,[m['net'] for m in g['members']]):
            u,v=_frame(angle)
            if abs(abs(_dot(records[0]['a'],v)-_dot(records[1]['a'],v))-2*halfpair)>2e-6:continue
            line=LineString([tuple(t*u[i]+mid*v[i] for i in range(2)) for t in (lo,hi)])
            parallel.append((hi-lo,line))
    from shapely.strtree import STRtree
    obstacle_tree=STRtree(obstacles)
    foreign=[geom for _,n,geom,kind in existing if n not in names or kind!='track']
    foreign_tree=STRtree(foreign)
    for option in options:
        _,amp,cells,span,sep,angle,lo,hi,mid,records,radius,theta=option
        direction,normal=_frame(angle)
        left=lo+leg+margin;right=hi-leg-margin-span
        # All locations are considered, not just the near-end or midpoint.
        for fraction in (.5,.25,.75,0.,1.,.125,.375,.625,.875):
            at=left+(right-left)*fraction
            first=_rounded([at*direction[i]+mid*normal[i] for i in range(2)])
            for sign in (-1,1):
                transverse=mid+sign*amp
                frame=_window_frame(angle,at-leg-margin,at+span+leg+margin,min(mid,transverse)-margin,max(mid,transverse)+margin)
                region=window_region(frame)
                if not outline.covers(region) or (allowed is not None and not allowed.covers(region)):continue
                if len(obstacle_tree.query(region,predicate='intersects')) or len(foreign_tree.query(region,predicate='intersects')):continue
                # Distance from the outside of the candidate to a boundary
                # is a proxy for local packing, NOT an unrouted-net capacity proof.
                near=min(region.distance(outline.boundary),region.distance(allowed.boundary) if allowed is not None else math.inf)
                if obstacles:near=min(near,region.distance(obstacles[obstacle_tree.nearest(region)]))
                if foreign:near=min(near,region.distance(foreign[foreign_tree.nearest(region)]))
                remaining=[]
                for length,line in parallel:
                    parts=line.difference(region.buffer(w+g['gap_mm']))
                    remaining.append(max((p.length for p in getattr(parts,'geoms',[parts])),default=0.))
                lookahead=(-round(max(remaining,default=0.),6),) if parallel else ()
                key=(*lookahead,*_shape_rank(option,len(names)==1),round(near,6),abs(fraction-.5),angle,lo,at,sign)
                placements.append((key,option,at,first,sign,frame,region))
    for _,option,at,first,sign,frame,region in sorted(placements,key=lambda p:p[0]):
        if budget[0]<=0:return
        budget[0]-=1
        _,amp,cells,span,sep,angle,lo,hi,mid,records,radius,theta=option
        direction,normal=_frame(angle)
        center=(sweep_meander(first,direction,sign,radius,theta,cells) if theta is not None else arc_meander(first,direction,sign,amp,sep,1.,cells))
        candidate=deepcopy(board);updated=deepcopy(r);all_good=True;added={}
        for t in records:
            distance=_dot([t['a'][i]-first[i] for i in range(2)],normal)
            pieces=[{**_offset_piece(p,distance),'width_mm':w} for p in center]
            for a,b in zip(pieces,pieces[1:]):b['a']=a['b']
            cu=unary_union([track_copper(p) for p in pieces]);id=t['id']
            if (allowed is not None and not _contains_copper(allowed,region_guard,cu)) or not region.buffer(-guard).covers(cu) or any(qid!=id and cu.distance(geom)<(selfgap if n==t['net'] else clearance(board,t['net'],n,layer))-1e-6 for qid,n,geom,_ in existing if qid not in {q['id'] for q in records}):all_good=False;break
            a,b=sorted((t['a'],t['b']),key=lambda p:_dot(p,direction));kind='skew' if len(names)==1 else 'coupled'
            pieces=[{'a':a,'b':pieces[0]['a'],'width_mm':w},*pieces,{'a':pieces[-1]['b'],'b':b,'width_mm':w}]
            new=[{**p,'id':f'{id}:{kind}:{k}','net':t['net'],'layer':layer} for k,p in enumerate(pieces)]
            if _quality(new,policy)['violations']:all_good=False;break
            added[t['net']]=sum(map(track_length,new))-track_length(t)
            if abs(added[t['net']]-delta)>1e-5:all_good=False;break
            candidate['tracks']=[q for q in candidate['tracks'] if q['id']!=id]+new
            updated['tracks'][t['net']]=[i for i in updated['tracks'][t['net']] if i!=id]+[p['id'] for p in new];updated['lengths_mm'][t['net']]+=added[t['net']]
        if not all_good:continue
        prefix=f"auto:{g['id']}:{'skew' if len(names)==1 else 'coupled'}"
        used={w['id'] for w in candidate.get('tuning_windows',[])}
        wid=prefix
        for serial in itertools.count(2):
            if wid not in used:break
            wid=f'{prefix}:{serial}'
        window={'id':wid,'net':names[0],'layer':layer,**frame,'width_mm':w,'amplitude_mm':amp,'min_radius_mm':minimum,'min_leg_mm':leg,'self_gap_mm':selfgap,'guard_mm':guard,'required_extra_mm':delta-1e-8}
        if theta is not None:window.update(sweep_radius_mm=radius,sweep_angle_deg=math.degrees(theta))
        elif sep is not None:window['leg_separation_mm']=sep
        if len(names)==2:window.update(partner_net=names[1],pair_gap_mm=g['gap_mm'])
        candidate.setdefault('tuning_windows',[]).append(window)
        g2=deepcopy(g);g2['tuning']={'reservation_ids':[*(g.get('tuning') or {}).get('reservation_ids',[]),wid],'max_amplitude_mm':policy.get('max_amplitude_mm',3.),'min_radius_mm':minimum,'max_attempts':policy.get('max_cells',12),'layer':layer}
        try:
            if len(names)==1 and not pair_spacing_measurement(candidate,g2,updated['tracks'])['pass']:continue
            if not clean(audit(candidate)):continue
            # A coupled-first intermediate still owes its original skew
            # correction. Check other group constraints now; the original
            # skew limit is enforced before this pair leaves the allocator.
            check=g2
            if pending_skew:
                if len(names)!=2:raise ValueError('pending skew is only for coupled compensation')
                initial_skew=max(r['lengths_mm'].values())-min(r['lengths_mm'].values())
                check={**g2,'max_skew_mm':max(g2['max_skew_mm'],initial_skew+1e-5)}
            measured=audit_group(candidate,check,updated)
            if measured['status']=='blocked':continue
            if pending_skew:measured['status']='incomplete'
        except ValueError:continue
        detail={'reservation_id':wid,'cells':cells,'amplitude_mm':amp,'added_mm':added,'axis':frame['axis'],'angle_deg':angle,'span_mm':span,'center_radius_mm':radius,'shape':'variable_sweep' if theta is not None else 'rounded_accordion','sweep_angle_deg':math.degrees(theta) if theta is not None else None}
        if len(names)==1:measured['tuning']=[*r.get('tuning',[]),{**detail,'net':names[0]}]
        else:
            sections=[*r.get('coupled_tuning_sections',[]),detail]
            measured['coupled_tuning_sections']=sections
            measured['coupled_tuning']=detail if len(sections)==1 else {'reservation_ids':[v['reservation_id'] for v in sections],'cells':sum(v['cells'] for v in sections),'amplitude_mm':max(v['amplitude_mm'] for v in sections),'added_mm':{n:sum(v['added_mm'][n] for v in sections) for n in names},'span_mm':sum(v['span_mm'] for v in sections),'shape':'distributed'}
        yield candidate,g2,measured


def _corrected_length(g,r,offset):
    """Predict the mean after the required shorter-member compensation."""
    lengths=list(r['lengths_mm'].values())
    return (max(lengths) if max(lengths)-min(lengths)>g['max_skew_mm'] else sum(lengths)/len(lengths))-offset


def _joint_tuning(raw,groups,reports,spec,policy,budget,region,guard,tol,target,sections,stats):
    """Allocate complete pair edits transactionally; split only on fallback.

    Favor skew locations preserving long common runs, and also try reserving
    the coupled train first. Neither order is a commitment. Completed pairs
    are backtracked as a group. Pending skew is private to this search;
    the original skew limit is audited before a pair is returned.
    """
    offsets={p['group']['id']:p.get('offset_mm',0) for p in spec['pairs']}
    def corrected(g,r):return _corrected_length(g,r,offsets[g['id']])
    predicted={g['id']:corrected(g,reports[g['id']]) for g in groups}
    order=sorted(range(len(groups)),key=lambda i:(predicted[groups[i]['id']],groups[i]['id']))
    def skew_options(cur,g,r,preserve=False):
        lengths=r['lengths_mm'];n=min(lengths,key=lengths.get);delta=max(lengths.values())-lengths[n]
        if delta<=g['max_skew_mm']:
            measured=audit_group(cur,g,r)
            if measured['status']!='blocked':yield cur,g,measured
        else:
            yield from itertools.islice(_tune_options(cur,g,r,[n],delta,policy,budget,region,guard,**({'preserve_run':True} if preserve else {})),4)
    def coupled_options(cur,g,r,delta,split,pending):
        if delta<=tol:
            yield cur,g,r;return
        names=[m['net'] for m in g['members']]
        def options(c,gg,rr,d):
            return _tune_options(c,gg,rr,names,d,policy,budget,region,guard,pending_skew=pending)
        if not split:
            yield from itertools.islice(options(cur,g,r,delta),4)
        else:
            for fraction in (.5,.33,.67):
                for c,g2,r2 in itertools.islice(options(cur,g,r,delta*fraction),2):
                    yield from itertools.islice(options(c,g2,r2,delta*(1-fraction)),2)
    def pair_options(cur,g,r,split):
        delta=target-corrected(g,r)
        for c,g2,r2 in skew_options(cur,g,r,preserve=delta>tol):
            yield from coupled_options(c,g2,r2,target-corrected(g2,r2),split,False)
        if budget[0]<=0:return
        if delta>tol:
            for c,g2,r2 in coupled_options(cur,g,r,delta,split,True):
                yield from skew_options(c,g2,r2)
    def search(allow_split):
        nodes=[0]
        def visit(index,cur,gg,rr):
            if index==len(order):return cur,gg,rr
            if budget[0]<=0 or nodes[0]>=48:return None
            i=order[index];g=gg[i];r=rr[g['id']]
            for split in (False,True) if allow_split and target-corrected(g,r)>tol else (False,):
                for c,g2,r2 in pair_options(cur,g,r,split):
                    nodes[0]+=1;stats['joint_pair_candidates']+=1
                    if r2['status']!='blocked':
                        nxt=visit(index+1,c,[g2 if k==i else q for k,q in enumerate(gg)],{**rr,g['id']:r2})
                        if nxt:return nxt
                    stats['joint_backtracks']+=1
                    if budget[0]<=0 or nodes[0]>=48:return None
            return None
        return visit(0,raw,groups,reports)
    result=search(False)
    if result is None and sections==2 and budget[0]>0:
        stats['distributed_fallbacks']+=1
        result=search(True)
        if result is not None:
            for r in result[2].values():
                if len(r.get('coupled_tuning_sections',[]))>1:
                    r['split_decision']={'reason':'no_contiguous_complete_allocation_found',
                        'single_section_feasibility':'undetermined',
                        'scope':'bounded joint search on selected raw topology'}
    return result


def _ordered_partitions(count):
    """Contiguous subsets only; prefer fewer, balanced sub-bundles."""
    for parts in range(2,count+1):
        choices=[]
        for cuts in itertools.combinations(range(1,count),parts-1):
            bounds=(0,*cuts,count)
            chunks=tuple((a,b) for a,b in zip(bounds,bounds[1:]))
            choices.append(chunks)
        yield from sorted(choices,key=lambda p:(sum((b-a)**2 for a,b in p),p))


def _partition_layouts(board,spec,policy,region,guard,stats,limit):
    """Bounded joint search of ordered sub-bundle corridors.

    Each sub-bundle is routed as a common envelope. Alternate allocations
    are backtracked before any timing or board changes are committed. No
    reference path, per-pair waypoint or assigned tuning pocket is read.
    """
    all_groups=[p['group'] for p in spec['pairs']];layer=all_groups[0]['allowed_layers'][0]
    inter=policy.get('min_inter_pair_gap_mm',.15);count=len(all_groups)
    for partition in _ordered_partitions(count):
        if stats['partition_states']>=limit:return
        stats['partitions']+=1
        # Try both orders: routing the constrained side first can matter.
        for order in (partition,tuple(reversed(partition))):
            def visit(k,current,reports,paths,allocated):
                if k==len(order):
                    yield current,reports,paths;return
                if stats['partition_states']>=limit:return
                stats['partition_states']+=1
                lo,hi=order[k];sub={**spec,'pairs':spec['pairs'][lo:hi]}
                groups,centers,offsets,heads,w,_=_layout(current,sub,policy)
                for backbone,states in _backbones(current,groups,centers,offsets,heads,w,policy,region,guard):
                    stats['partition_grid_states']+=states
                    # Try no expansion, then a bounded selection of local bays.
                    for bay in itertools.islice(_bays(backbone,offsets,groups,policy),8 if len(groups)>1 else 1):
                        if stats['partition_states']>=limit:return
                        stats['partition_states']+=1
                        try:
                            raw,rs=_emit_layout(current,groups,backbone,offsets,bay)
                            scope=allocated+groups;nets=set().union(*(group_nets(g) for g in scope))
                            if audit_bundle_region(raw,nets,layer,policy)['violations'] or _angular(raw,nets)['violations'] or not clean(audit(raw)) or not _bundle_spacing(raw,scope,inter):continue
                        except ValueError:continue
                        detail={'pairs':[g['id'] for g in groups],'backbone':backbone,'bay':bay}
                        yield from visit(k+1,raw,{**reports,**rs},paths+[detail],scope)
                        stats['partition_backtracks']+=1
            yield from visit(0,board,{},[],[])


def route_timing_bundle(board,request):
    """Return a routed proposal and resolved intent, or unchanged board on failure.

    The caller must separately approve/authorize proposed tuning reservations
    before using the existing milestone/commit workflow.
    """
    spec,_,_,_,tol,requested_target=_policy(board,request);policy=request.get('bundle_routing')
    if not isinstance(policy,dict):raise ValueError('bundle_routing policy required')
    if set(policy)-{'grid_mm','min_inter_pair_gap_mm','max_grid_states','bay_pitches_mm','max_amplitude_mm','self_gap_mm','min_radius_mm','max_layouts','max_tuning_trials','min_edge_radius_mm','min_straight_mm','max_cells','max_skew_cells','routing_region','region_guard_mm','max_tuning_sections','max_partition_states'}:raise ValueError('unknown bundle routing option')
    max_layouts=policy.get('max_layouts',24);max_trials=policy.get('max_tuning_trials',16000)
    partition_limit=policy.get('max_partition_states',0)
    if type(partition_limit) is not int or not 0<=partition_limit<=512:raise ValueError('invalid partition search budget')
    if type(max_layouts) is not int or not 1<=max_layouts<=128 or type(max_trials) is not int or not 1<=max_trials<=200000:raise ValueError('invalid bundle proposal budget')
    for key,default in (('max_cells',12),('max_skew_cells',3)):
        if type(policy.get(key,default)) is not int or not 1<=policy.get(key,default)<=64:raise ValueError('invalid '+key)
    sections=policy.get('max_tuning_sections',2 if 'routing_region' in policy else 1)
    if type(sections) is not int or not 1<=sections<=2:raise ValueError('max_tuning_sections must be 1 or 2')
    for key in ('min_radius_mm','min_edge_radius_mm','min_straight_mm','self_gap_mm'):
        if key in policy:positive(policy[key])
    before=audit(board)
    if not clean(before):raise ValueError('bundle requires clean baseline')
    groups,centers,offsets,headings,width,inter=_layout(board,spec,policy);nets=set().union(*(group_nets(g) for g in groups));stats=defaultdict(int);best=None
    layer=groups[0]['allowed_layers'][0];region,region_guard=_routing_region(board,nets,layer,policy)
    def layouts():
        for backbone,expanded in _backbones(board,groups,centers,offsets,headings,width,policy,region,region_guard):
            stats['backbones']+=1;stats['grid_states']+=expanded
            for bay in _bays(backbone,offsets,groups,policy):
                if stats['layouts']>=max_layouts:return
                stats['layouts']+=1
                try:
                    raw,rs=_emit_layout(board,groups,backbone,offsets,bay)
                    if audit_bundle_region(raw,nets,layer,policy)['violations']:
                        stats['region_rejections']+=1;stats['layouts']-=1;continue
                    if _angular(raw,nets)['violations'] or not clean(audit(raw)) or not _bundle_spacing(raw,groups,inter):stats['geometry_rejections']+=1;continue
                except ValueError:stats['geometry_rejections']+=1;continue
                yield raw,rs,[{'pairs':[g['id'] for g in groups],'backbone':backbone,'bay':bay}]
    def topology_candidates():
        yield from layouts()
        if best is None and partition_limit:
            yield from _partition_layouts(board,spec,policy,region,region_guard,stats,partition_limit)
    for raw,rs,paths in topology_candidates():
            backbone=paths[0]['backbone'] if len(paths)==1 else None
            bay=paths[0]['bay'] if len(paths)==1 else None
            initial={g['id']:deepcopy(rs[g['id']]['lengths_mm']) for g in groups};budget=[max_trials]
            corrected={p['group']['id']:_corrected_length(p['group'],rs[p['group']['id']],p.get('offset_mm',0)) for p in spec['pairs']}
            target=max(corrected.values()) if requested_target is None else requested_target
            if any(v>target+tol for v in corrected.values()):stats['target_rejections']+=1;continue
            # Screen for an individually legal skew correction before the
            # expensive joint search. A failed bounded screen rejects this
            # fixed backbone/bay only, not the original routing problem.
            possible=True
            for g in groups:
                r=rs[g['id']];lengths=r['lengths_mm'];n=min(lengths,key=lengths.get);delta=max(lengths.values())-lengths[n]
                if delta>g['max_skew_mm'] and next(_tune_options(raw,g,r,[n],delta,policy,budget,region,region_guard),None) is None:
                    possible=False;break
            if not possible:
                stats['skew_screen_rejections']+=1;stats['tuning_trials']+=max_trials-budget[0];continue
            result=_joint_tuning(raw,groups,rs,spec,policy,budget,region,region_guard,tol,target,sections,stats)
            stats['tuning_trials']+=max_trials-budget[0]
            if result is None:stats['joint_rejections']+=1;continue
            current,gs,rs=result
            # Report the skew-corrected length exclusive of coupled additions,
            # regardless of the speculative order used to allocate the edits.
            after_skew={g['id']:{n:v-rs[g['id']].get('coupled_tuning',{}).get('added_mm',{}).get(n,0.) for n,v in rs[g['id']]['lengths_mm'].items()} for g in gs}
            resolved={**spec,'target_length_mm':target,'pairs':[{**p,'group':g} for p,g in zip(spec['pairs'],gs)]}
            checked=audit_timing(current,resolved,rs);geometry=audit(current);angular=_angular(current,nets);quality=audit_bundle_quality(current,nets,policy)
            region_audit=audit_bundle_region(current,nets,layer,policy)
            if region_audit['violations'] or checked['status']=='blocked' or angular['violations'] or quality['violations'] or not clean(geometry) or not preserves_connections(before,geometry) or not _bundle_spacing(current,gs,inter) or any(before['nets'][n]!=geometry['nets'][n] for n in set(board['nets'])-nets):stats['final_rejections']+=1;continue
            total=sum(sum(p['lengths_mm'].values()) for p in checked['pairs'].values());area=sum(window_region(w).area for w in current.get('tuning_windows',[]) if w['id'].startswith('auto:'))
            amplitude=max((w['amplitude_mm'] for w in current.get('tuning_windows',[]) if w['id'].startswith('auto:')),default=0.)
            cells=sum(v['cells'] for p in rs.values() for v in [*p.get('tuning',[]),*p.get('coupled_tuning_sections',[])])
            fragments=sum(max(0,len(p.get('coupled_tuning_sections',[]))-1) for p in rs.values())
            score=(len(paths)-1,round(target,6),fragments,cells,round(area,6),round(amplitude,6),sum(len(p['backbone'])-2 for p in paths),total)
            for g in gs:
                identifier=g['id']
                if rs[identifier].get('split_decision'):checked['pairs'][identifier]['split_decision']=rs[identifier]['split_decision']
            checked.update(routing_region_audit=region_audit,backbone=backbone,bay=bay,sub_bundles=paths,initial_lengths_mm=initial,after_skew_lengths_mm=after_skew,resolved_timing=resolved,angular=angular,quality=quality,score=list(score),proposed_reservations=True,baseline_digest=digest(board),candidate_digest=digest(current),intent_digest=digest(request),rolled_back=False)
            stats['feasible']+=1
            if best is None or score<best[0]:best=score,current,checked
            # A small bounded comparison, not an exhaustive optimum claim.
            if stats['feasible']>=2:break
    if best is None:return board,{'status':'blocked','reason':'no complete ordered bundle within authorized region and proposal budget' if region is not None else 'no complete ordered bundle within proposal budget','search':dict(stats),'rolled_back':True,'baseline_digest':digest(board)}
    _,candidate,report=best;report['search']=dict(stats);return candidate,report


def main(argv=None):
    """Generate a private bundle proposal; never modify the input files."""
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ('baseline','intent','candidate','report'):parser.add_argument(name,type=Path)
    args=parser.parse_args(argv)
    paths=[getattr(args,k).resolve() for k in ('baseline','intent','candidate','report')]
    if len(set(paths))!=4:parser.error('all input and output paths must differ')
    b,s=(json.loads(p.read_text(encoding='utf-8')) for p in paths[:2])
    try:c,r=route_timing_bundle(b,s)
    except (ValueError,KeyError,TypeError) as error:
        c,r=b,{'status':'blocked','reason':str(error),'rolled_back':True}
    paths[2].write_text(json.dumps(c,indent=2)+'\n',encoding='utf-8')
    paths[3].write_text(json.dumps(r,indent=2)+'\n',encoding='utf-8')
    return 0 if r['status']=='accepted' else 2


if __name__=='__main__':raise SystemExit(main())
