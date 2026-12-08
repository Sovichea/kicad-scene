"""Conflict-constrained interstitial launch proposals; not trunk routing."""
from copy import deepcopy
from itertools import product, combinations
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
from shapely.geometry import Point
from shapely.strtree import STRtree
from .geometry import (audit, copper, holes, shape, clearance, hole_spacing,
                       smd_lands, smd_drill_policy, constraint_layer, digest)
from .placement import clean, preserves_connections
from .tuning_windows import windows
from ..track_geometry import track_copper


def launch_catalog(board, *, width=.1, diameter=.48, drill=.25):
    """Reusable exact static-board predicates for interstitial launch candidates.

    Enumerating thousands of sites must not rerun a complete board audit for
    each. Callers still independently audit the selected physical proposal.
    """
    pads={p['id']:p for p in board['pads']}
    layers=board['layers'];cu=copper(board,actual=True);ht=holes(board);lands=smd_lands(board);hh=hole_spacing(board);sm=smd_drill_policy(board)
    cit={l:STRtree([q[2] for q in cu[l]]) for l in layers};hit=STRtree([q[1] for q in ht]);lit=STRtree([q[1] for q in lands]);ws=windows(board)
    cmax=max(clearance(board,a,None,l) for l in layers for a in [None,*board['nets']]);edge={l:shape(board['outline']).buffer(-max(board['rules']['edge_clearance_mm'],(board.get('constraints') or {}).get('edge_clearance_mm') or 0,(constraint_layer(board,l) or {}).get('min_edge_clearance') or 0)) for l in layers};ks=[(set(k['layers']),shape(k['shape'])) for k in board['keepouts']];tol=1e-5
    def legal(l,n,g):
        if not edge[l].buffer(1e-6).covers(g) or any(l in ls and g.intersects(s) for ls,s in ks):return False
        if any(l==w['layer'] and g.intersects(s) for w,s in ws):return False
        for i in cit[l].query(g.buffer(cmax+tol)):
            _,n2,g2,_,_=cu[l][int(i)]
            if n==n2:continue
            d=g.distance(g2)
            if d<1e-7 or d<clearance(board,n,n2,l)-tol:return False
        return True
    def candidate(pid,shift,region,guard):
        p=pads[pid];n=p['net'];at=[round(a+b,6) for a,b in zip(p['at'],shift)]
        t={'id':'bga:t:'+pid,'net':n,'a':p['at'],'b':at,'width_mm':width,'layer':'F.Cu'};v={'id':'bga:v:'+pid,'net':n,'at':at,'diameter_mm':diameter,'drill_mm':drill,'layers':list(layers)}
        land=Point(*at).buffer(diameter/2,quad_segs=32);hole=Point(*at).buffer(drill/2,quad_segs=32);top=land.union(track_copper(t))
        if region is not None and (not region.covers(top) or top.distance(region.boundary)<guard-1e-9):return None
        if any(not legal(l,n,top if l=='F.Cu' else land) for l in layers):return None
        if any(hole.distance(ht[int(i)][1])<hh-tol for i in hit.query(hole.buffer(hh+tol))):return None
        if sm is not None and any(hole.intersects(lands[int(i)][1]) or hole.distance(lands[int(i)][1])<sm-tol for i in lit.query(hole.buffer(sm+tol))):return None
        if any(hole.intersects(s) for _,s in ws):return None
        return {'pid':pid,'net':n,'track':t,'via':v,'top':top,'land':land,'hole':hole}
    def conflict(a,b):
        if a['hole'].distance(b['hole'])<hh-tol:return True
        if a['net']==b['net']:return False
        for l in layers:
            g,h=(a['top'],b['top']) if l=='F.Cu' else (a['land'],b['land']);d=g.distance(h)
            if d<1e-7 or d<clearance(board,a['net'],b['net'],l)-tol:return True
        return False
    return candidate,conflict


def allocate_bga_sites(board, requests, *, pitch=.8, width=.1, diameter=.48,
                       drill=.25, time_limit=15., excluded_assignments=()):
    """Atomic ordered bank requests: {id,banks,region?,guard_mm?}.

    Maximize allocated pads, then complete requests. A bounded MILP solution
    is only an escape proposal; the physical audit is an independent gate.
    Complete prior assignments can be excluded to retry different bank shifts.
    """
    before=audit(board)
    if not clean(before):raise ValueError('unclean launch baseline')
    if not (0<drill<diameter and pitch>0 and width>0 and time_limit>0):raise ValueError('invalid launch policy')
    pads={p['id']:p for p in board['pads']};ids=set();claimed=set()
    for r in requests:
        if r['id'] in ids or not 1<=len(r['banks'])<=2 or any(not b for b in r['banks']):raise ValueError('invalid or repeated request')
        ids.add(r['id']);pp=[p for b in r['banks'] for p in b]
        if len(pp)!=len(set(pp)) or claimed.intersection(pp):raise ValueError('pad requested twice')
        claimed.update(pp)
        if any(p not in pads or not pads[p]['net'] or pads[p]['layers']!=['F.Cu'] or pads[p]['drill_mm'] for p in pp):raise ValueError('expected assigned top SMD lands')
        if any(t['id'] in {f'bga:t:{p}' for p in pp} for t in board['tracks']) or any(v['id'] in {f'bga:v:{p}' for p in pp} for v in board['vias']):raise ValueError('already escaped pad')
    candidate,conflict=launch_catalog(board,width=width,diameter=diameter,drill=drill)
    cmax=max(clearance(board,a,None,l) for l in board['layers'] for a in [None,*board['nets']]);hh=hole_spacing(board);tol=1e-5
    opts=[];by_request={};offsets=list(product((pitch/2,-pitch/2),repeat=2))
    for r in requests:
        region=shape(r['region']) if 'region' in r else None;guard=r.get('guard_mm',0.);choices=[]
        for bank in r['banks']:
            good=[]
            for shift in offsets:
                a=[candidate(pid,shift,region,guard) for pid in bank]
                if all(a) and not any(conflict(x,y) for x,y in combinations(a,2)):good.append((shift,a))
            choices.append(good)
        by_request[r['id']]=[]
        for combo in product(*choices):
            sites=[v for _,bank in combo for v in bank]
            if any(conflict(x,y) for x,y in combinations(sites,2)):continue
            idx=len(opts);by_request[r['id']].append(idx);opts.append((r['id'],sites,[list(s) for s,_ in combo]))
    n=len(opts);rows=[];cols=[];upper=[]
    def row(indices):
        i=len(upper);rows.extend([i]*len(indices));cols.extend(indices);upper.append(1.)
    for ii in by_request.values():
        if ii:row(ii)
    site_index=[(i,s) for i,(_,sites,_) in enumerate(opts) for s in sites];tree=STRtree([s['top'] for _,s in site_index]);pairs=set()
    for k,(i,s) in enumerate(site_index):
        for j in tree.query(s['top'].buffer(max(cmax,hh)+tol)):
            if j<=k:continue
            z,q=site_index[int(j)]
            if i==z or opts[i][0]==opts[z][0]:continue
            ij=tuple(sorted((i,z)))
            if ij not in pairs and conflict(s,q):pairs.add(ij)
    for pair in sorted(pairs):row(pair)
    # No-good cuts exclude a complete launch combination that failed routing.
    # Do not exclude individual sites: they may work with different neighbors.
    excluded=0
    for assignment in excluded_assignments:
        if set(assignment)!=ids or not ids:raise ValueError('expected complete excluded assignment')
        indices=[]
        for key,shifts in assignment.items():
            matches=[i for i in by_request[key] if opts[i][2]==shifts]
            if len(matches)!=1:break
            indices.extend(matches)
        if len(indices)!=len(ids):continue
        row(indices);upper[-1]=float(len(indices)-1);excluded+=1
    selected=[];status='no_candidates';message='';gap=None
    if n:
        A=coo_matrix((np.ones(len(rows)),(rows,cols)),shape=(len(upper),n)).tocsc()
        costs=np.array([-len(sites)*(len(requests)+1)-1.+i/(max(n,1)*max(len(requests),1)*10) for i,(_,sites,_) in enumerate(opts)])
        res=milp(costs,integrality=np.ones(n),bounds=Bounds(0,1),constraints=LinearConstraint(A,0,np.array(upper)),options={'time_limit':time_limit,'mip_rel_gap':0.})
        message=str(res.message);status='optimal' if res.status==0 else 'bounded';gap=getattr(res,'mip_gap',None)
        if res.x is not None:selected=[i for i,x in enumerate(res.x) if x>.5]
    c=deepcopy(board);alloc={}
    for i in selected:
        key,sites,shifts=opts[i];alloc[key]={'shifts':shifts,'launches':{s['pid']:{'track':s['track'],'via':s['via']} for s in sites}}
        c['tracks'].extend(s['track'] for s in sites);c['vias'].extend(s['via'] for s in sites)
    after=audit(c)
    if not clean(after) or not preserves_connections(before,after):return board,{'status':'blocked','reason':'independent physical audit rejected allocation','findings':after['findings'],'rolled_back':True}
    return c,{'status':'accepted','solver_status':status,'solver_message':message,'mip_gap':gap,'baseline_digest':digest(board),'candidate_digest':digest(c),'requests':len(requests),'candidate_count':n,'conflicts':len(pairs),'excluded_assignments':excluded,'assigned_requests':len(alloc),'assigned_pads':sum(len(r['launches']) for r in alloc.values()),'requested_pads':len(claimed),'unassigned':{r['id']:('no_legal_candidate' if not by_request[r['id']] else 'conflict_or_search_budget') for r in requests if r['id'] not in alloc},'options_per_request':{r:len(v) for r,v in by_request.items()},'allocations':alloc,'scope':'escape sites only; no trunk connectivity or electrical qualification'}
