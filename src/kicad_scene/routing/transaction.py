"""Bounded two-terminal routing transactions on the internal PCB model.

The transaction is read-only. It returns a candidate board and a compact
report; callers decide whether to serialize or accept the candidate.
"""
from __future__ import annotations

from ..track_geometry import track_copper, track_length

import copy
import math

import numpy as np
from shapely import intersects_xy
from shapely.geometry import Point
from shapely.ops import unary_union, nearest_points
from shapely.strtree import STRtree

from .geometry import (
    audit,
    clearance,
    constraint_layer,
    hole_spacing,
    copper,
    digest,
    holes,
    positive,
    shape,
    validate,
)
from .kernel import RoutingKernel, load_kernel
from .tuning_windows import obstacles as tuning_obstacles, drill_obstacles


def prepare(b,i):
    validate(b)
    branch=i['schema']=='pcb-route-branch/1'
    if i['schema'] not in ('pcb-route-intent/1','pcb-route-branch/1') or i['baseline_digest']!=digest(b):raise ValueError('unsupported or stale intent')
    board_fingerprint=b.get('constraints_fingerprint')
    intent_fingerprint=i.get('constraints_fingerprint')
    if intent_fingerprint is not None and board_fingerprint is not None and intent_fingerprint!=board_fingerprint:
        raise ValueError('route intent constraints are stale for this board')
    constraints=b.get('constraints') or {}
    if board_fingerprint is not None and constraints.get('fingerprint') not in (None,board_fingerprint):
        raise ValueError('board constraints are stale or do not match the fingerprint')
    if i.get('max_turn_deg',45) != 45:raise ValueError('only explicit 45 degree turn limit is supported')
    n=i['net'];pads=[p for p in b['pads'] if p['net']==n]
    if n not in b['nets'] or len(i['terminals'])!=2 or len(set(i['terminals']))!=2 or not set(i['terminals'])<={p['id'] for p in pads} or (not branch and len(pads)!=2):raise ValueError('invalid route terminal pair')
    if any(z['net']==n for z in b['regions']):raise ValueError('target net has protected copper region')
    if n in i['protected_nets']:raise ValueError('protected net')
    active=i['active_layers'];ls=b['layers']
    if not 1<=len(active)<=3 or len(set(active))!=len(active) or not set(active)<=set(ls):raise ValueError('unsupported active layer count')
    if set(active)&set(i['protected_layers']) or not set(i['protected_layers'])<=set(ls):raise ValueError('protected or unknown layer')
    if not branch and any(t['net']==n and t['layer'] not in active for t in b['tracks']):raise ValueError('target has copper on protected/inactive layer')
    if not set(i['protected_nets'])<=set(b['nets']):raise ValueError('unknown protected net')
    for k in ('width_mm','grid_mm','max_length_mm','via_diameter_mm','via_drill_mm'):positive(i[k])
    if i['via_diameter_mm']<=i['via_drill_mm'] or i['grid_mm']>.25 or type(i['max_vias'])!=int or i['max_vias']<0:raise ValueError('invalid routing dimensions/budget')
    for layer in active:
        cl=constraint_layer(b,layer)
        if cl and cl.get('min_track_width') is not None and i['width_mm']<cl['min_track_width']-1e-9:
            raise ValueError('route width below effective minimum for '+layer)
    c=b.get('constraints') or {}
    if c.get('via_diameter_mm') is not None and i['via_diameter_mm']<c['via_diameter_mm']-1e-9:
        raise ValueError('route via below effective minimum diameter')
    if c.get('via_drill_mm') is not None and i['via_drill_mm']<c['via_drill_mm']-1e-9:
        raise ValueError('route via drill below effective minimum')
    if c.get('via_ring_mm') is not None and (i['via_diameter_mm']-i['via_drill_mm'])/2<c['via_ring_mm']-1e-9:
        raise ValueError('route via ring below effective minimum')
    region=i['region_mm'];shape({'kind':'rect','bounds':region})
    if type(i['max_cells'])!=int or not 4<=i['max_cells']<=500000:raise ValueError('invalid search budget')
    costs=i['costs'];w=[positive(x) for x in costs['layer_weights']]
    if len(w)!=len(active) or len(w)>1 and w[0]!=w[1] or len(w)==3 and w[2]<=w[0]:raise ValueError('kernel requires equal outer costs and more costly third slot')
    w=(w+[w[0],w[0]*1.65])[:3] if len(w)==1 else (w+[w[0]*1.65])[:3]
    values=np.array(w+[positive(costs['via']),positive(costs['secondary_via_extra'],True),positive(costs['bend'],True),positive(costs['extra_turn'],True)],np.float32)
    if not np.isfinite(values).all():raise ValueError('invalid costs')
    return [next(p for p in pads if p['id']==id) for id in i['terminals']],values

def compact(points):
    out=[]
    for p in points:
        if out and p==out[-1]:continue
        while len(out)>1:
            a,b=out[-2:];u=(b[0]-a[0],b[1]-a[1]);v=(p[0]-b[0],p[1]-b[1])
            if abs(u[0]*v[1]-u[1]*v[0])>1e-8 or u[0]*v[0]+u[1]*v[1]<0:break
            out.pop()
        out.append(p)
    return out

def connected_copper(board, pad, current):
    """Physical copper reachable from the terminal; no synthetic pad aliases."""
    net=pad['net'];rows={l:[r for r in items if r[1]==net] for l,items in current.items()}
    indexes={l:STRtree([r[2] for r in items]) for l,items in rows.items()}
    bridges={};queue=[]
    for layer,items in rows.items():
        for index,row in enumerate(items):
            if row[4] is not None:bridges.setdefault(row[4],[]).append((layer,index))
            if row[0]==pad['id']:queue.append((layer,index))
    seen=set()
    while queue:
        layer,index=queue.pop()
        if (layer,index) in seen:continue
        seen.add((layer,index));row=rows[layer][index];geom=row[2]
        if row[4] is not None:queue.extend(bridges[row[4]])
        queue.extend((layer,int(j)) for j in indexes[layer].query(geom.buffer(1e-7)) if geom.distance(rows[layer][int(j)][2])<1e-7)
    return [(layer,rows[layer][index]) for layer,index in sorted(seen)]


def run(base,i,kernel):
    pads,costs=prepare(base,i);before=audit(base);n=i['net'];b=copy.deepcopy(base);branch=i['schema']=='pcb-route-branch/1'
    if not branch:
        b['tracks']=[t for t in b['tracks'] if t['net']!=n];b['vias']=[v for v in b['vias'] if v['net']!=n]
    elif any(set(i['terminals'])<=set(g) for g in before['nets'][n]['groups']):
        return base,{'schema':'pcb-route-report/1','status':'accepted','reason':'already connected','net':n,'candidate_digest':digest(base)}
    report={'schema':'pcb-route-report/1','baseline_digest':digest(base),'intent_digest':digest(i),'constraints_fingerprint':base.get('constraints_fingerprint'),'status':'blocked','net':n,'scope':'explicit two-terminal route; immutable regions and unrelated objects; geometry only'}
    def blocked(reason):return base,{**report,'reason':reason,'candidate_digest':digest(base)}
    active=i['active_layers'];step=i['grid_mm'];w=i['width_mm'];vd=i['via_diameter_mm'];dr=i['via_drill_mm'];x0,y0,x1,y1=i['region_mm'];W=math.floor((x1-x0)/step+1e-8)+1;H=math.floor((y1-y0)/step+1e-8)+1;N=W*H
    if min(W,H)<2 or N>i['max_cells']:return blocked('grid budget exceeded')
    xx=x0+step*np.arange(W)[None,:];yy=y0+step*np.arange(H)[:,None];cu=copper(b);board=shape(b['outline']);edge=b['rules']['edge_clearance_mm'];guard=.015;ks=[(k['layers'],shape(k['shape'])) for k in b['keepouts']]
    npth={p['id'] for p in b['pads'] if p['drill_mm'] and not p['plated']}
    mechanical=[g for id,g,_ in holes(b) if id in npth]
    hc=max(b['rules']['hole_clearance_mm'],(b.get('constraints') or {}).get('hole_clearance_mm') or 0)
    hh=hole_spacing(b)
    def mark(g):return intersects_xy(g,xx,yy)
    masks=np.ones((3,H,W),np.uint8);vm=np.ones((H,W),np.uint8)
    # Mask openings impose a copper exclusion independently of copper spacing.
    mask_limit=(b.get('constraints') or {}).get('mask_to_copper_mm')
    mask_default=(b.get('project_context') or {}).get('board_rules',{}).get('pad_to_mask_clearance',0) or 0
    mask_obstacles={l:[] for l in b['layers']}
    if mask_limit is not None:
        for p in b['pads']:
            if p['net']==n or p.get('pad_type')=='np_thru_hole':continue
            sides=p.get('mask_layers')
            sides=({v.replace('.Mask','.Cu') for v in sides} if sides is not None else set(p['layers'])&{'F.Cu','B.Cu'})
            margin=p.get('mask_margin_mm')
            opening=shape(p['shape']).buffer(mask_default if margin is None else margin)
            if opening.is_empty:continue
            for l in sides&set(b['layers']):mask_obstacles[l].append(opening.buffer(mask_limit))
    for k,l in enumerate(active):
        obs=[g.buffer(clearance(b,n,q,l)+w/2+guard) for _,q,g,_,_ in cu[l] if q!=n]+[g.buffer(w/2+guard) for ls,g in ks if l in ls]
        obs += [g.buffer(w/2+guard) for g in tuning_obstacles(b,l,n)]
        obs += [g.buffer(hc+w/2+guard) for g in mechanical]+[g.buffer(w/2+guard) for g in mask_obstacles[l]]
        masks[k]=mark(unary_union(obs))|~mark(board.buffer(-edge-w/2-guard))
    # A through via is checked against every physical layer, including fixed planes.
    # No hidden plane cuts or new blind/buried via assumptions.
    obstacles=[g.buffer(clearance(b,n,q,l)+vd/2+guard) for l in b['layers'] for _,q,g,_,_ in cu[l] if q!=n]
    obstacles += [g.buffer(hh+dr/2+guard) for _,g,_ in holes(b)]+[g.buffer(vd/2+guard) for _,g in ks]
    obstacles += [g.buffer(vd/2+guard) for g in drill_obstacles(b)]
    obstacles += [g.buffer(hc+vd/2+guard) for g in mechanical]
    obstacles += [g.buffer(vd/2+guard) for gs in mask_obstacles.values() for g in gs]
    from .geometry import smd_drill_policy, smd_lands
    smd_min = smd_drill_policy(b)
    if smd_min is not None:
        obstacles += [g.buffer(smd_min+dr/2+guard) for _,g in smd_lands(b)]
    vm[:]=(~mark(unary_union(obstacles)))&mark(board.buffer(-edge-vd/2-guard))
    if not i['max_vias']:vm[:]=0
    def endpoint(p):
        def snapped(at,geometry,layers):
            x,y=at;ix,iy=round((x-x0)/step),round((y-y0)/step)
            if not(0<=ix<W and 0<=iy<H):return []
            if not geometry.covers(Point(x0+ix*step,y0+iy*step)):return []
            return [(ix,iy,k) for k,l in enumerate(active) if l in layers and not masks[k,iy,ix]]
        # A reserved outward launch is usable only if its real track contacts
        # the original pad and the real via. No synthetic terminal or alias.
        via=next((v for v in b['vias'] if v['id']=='fanout:v:'+p['id'] and v['net']==p['net']),None)
        trace=next((t for t in b['tracks'] if t['id']=='fanout:t:'+p['id'] and t['net']==p['net']),None)
        if via and trace and trace['layer'] in p['layers']:
            land=Point(*via['at']).buffer(via['diameter_mm']/2,quad_segs=32)
            from shapely.geometry import LineString
            line=track_copper(trace)
            if line.intersects(shape(p['shape'])) and line.intersects(land):
                target=via.get('fanout_target_layer')
                access=snapped(via['at'],land,[target] if target else via['layers'])
                if access:return access
        return snapped(p['at'],shape(p['shape']),p['layers'])
    access=i.get('connected_access',False)
    if type(access) is not bool:raise ValueError('connected_access must be boolean')
    requested_access=i.get('access_vias',{})
    if not isinstance(requested_access,dict) or not set(requested_access)<=set(i['terminals']):
        raise ValueError('invalid explicit terminal access')
    requested_tracks=i.get('access_tracks',{})
    if (not isinstance(requested_tracks,dict) or not set(requested_tracks)<=set(i['terminals'])
            or any(not isinstance(v,str) or not v for v in requested_tracks.values())
            or set(requested_tracks)&set(requested_access) or requested_tracks and not (branch and access)):
        raise ValueError('invalid explicit track access')
    access_headings={}
    def explicit(p):
        tid=requested_tracks.get(p['id'])
        if tid is not None:
            t=next((t for t in b['tracks'] if t['id']==tid and t['net']==n),None)
            if not t or not any(row[0]==tid for _,row in connected_copper(b,p,cu)):
                raise ValueError('explicit access track is not physically attached to terminal')
            if t['layer'] not in active:return []
            k=active.index(t['layer']);x,y=t['b'];ix,iy=round((x-x0)/step),round((y-y0)/step)
            if not(0<=ix<W and 0<=iy<H) or masks[k,iy,ix] or math.dist((x,y),(x0+ix*step,y0+iy*step))>1e-6:return []
            from ..track_geometry import track_tangent
            v=track_tangent(t,False);h=math.atan2(-v[1],-v[0])/(math.pi/4)
            if abs(h-round(h))>1e-6:return []
            access_headings[p['id']]=round(h)%8
            return [(ix,iy,k)]
        vid=requested_access.get(p['id'])
        if vid is None:return None
        v=next((v for v in b['vias'] if v['id']==vid and v['net']==n),None)
        if not v or not any(row[0]==vid for _,row in connected_copper(b,p,cu)):
            raise ValueError('explicit access via is not physically attached to terminal')
        x,y=v['at'];ix,iy=round((x-x0)/step),round((y-y0)/step)
        land=Point(x,y).buffer(v['diameter_mm']/2)
        if not(0<=ix<W and 0<=iy<H) or not land.covers(Point(x0+ix*step,y0+iy*step)):return []
        return [(ix,iy,k) for k,l in enumerate(active) if l in v['layers'] and not masks[k,iy,ix]]
    if access and branch:
        def extended(p,other):
            requested=explicit(p)
            if requested is not None:return requested
            legal=set(endpoint(p));target=Point(*other['at'])
            for layer,row in connected_copper(b,p,cu):
                if layer not in active:continue
                k=active.index(layer);g=row[2]
                nearest=nearest_points(g,target)[0]
                samples=[g.centroid,nearest,g.representative_point()]
                for sample in samples:
                    ix,iy=round((sample.x-x0)/step),round((sample.y-y0)/step)
                    for ox,oy in ((0,0),(1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
                        gx,gy=ix+ox,iy+oy
                        if 0<=gx<W and 0<=gy<H and not masks[k,gy,gx] and g.covers(Point(x0+gx*step,y0+gy*step)):
                            legal.add((gx,gy,k))
            def rank(q):return (math.hypot(x0+q[0]*step-other['at'][0],y0+q[1]*step-other['at'][1]),q)
            # Keep several physically attached launch sites on each layer.
            return [q for k in range(len(active)) for q in sorted((q for q in legal if q[2]==k),key=rank)[:3]]
        starts,ends=extended(pads[0],pads[1]),extended(pads[1],pads[0])
    else:
        starts,ends=[explicit(p) if p["id"] in requested_access else endpoint(p) for p in pads]
    if not starts or not ends:return blocked('no legal endpoint access')
    buf=np.zeros(20000,np.int32);choices=[];occupied={x['id'] for k in ('pads','tracks','vias','regions') for x in b[k]}
    def new_id(k,j):
        id=f'route:{n}:{k}:{j}'
        while id in occupied:id+=':'
        return id
    trials=[(start,end) for start in starts for end in ends]
    if access and branch:
        trials=sorted(trials,key=lambda pair:(math.dist(pair[0][:2],pair[1][:2])+ (0 if pair[0][2]==pair[1][2] else 30),pair))[:8]
    for start,end in trials:
        vmask=vm.copy()
        for _ in range(6):
            if requested_tracks or 'max_turn_deg' in i:
                sh=access_headings.get(pads[0]['id'],8);eh=access_headings.get(pads[1]['id'],8);th=(eh+4)%8 if eh!=8 else 8
                cnt=kernel.corridor_multi(masks,vmask,W,H,*start,*end,len(active)-1,buf,len(buf),costs,sh=sh,th=th,max_turn=1)
            else:cnt=kernel.corridor_multi(masks,vmask,W,H,*start,*end,len(active)-1,buf,len(buf),costs)
            if cnt<2:break
            path=[(int(q%N%W),int(q%N//W),int(q//N)) for q in buf[:cnt]]
            sites=[p[:2] for p,q in zip(path,path[1:]) if p[2]!=q[2]]
            bad=next((q for j,p in enumerate(sites) for q in sites[j+1:] if math.dist(p,q)*step<max(vd,dr+hh)+guard),None)
            if bad is not None:vmask[bad[1],bad[0]]=0;continue
            if len(sites)>i['max_vias']:break
            def mm(p):return [round(x0+p[0]*step,6),round(y0+p[1]*step,6)]
            ts=[];vs=[];piece=[mm(path[0])];cost=0.;heading=None
            def emit(layer,pts):
                z=compact(pts)
                for a,c in zip(z,z[1:]):ts.append(dict(id=new_id('t',len(ts)),net=n,layer=active[layer],a=a,b=c,width_mm=w))
            for p,q in zip(path,path[1:]):
                if p[2]!=q[2]:
                    emit(p[2],piece);vs.append(dict(id=new_id('v',len(vs)),net=n,at=mm(p),diameter_mm=vd,drill_mm=dr,layers=b['layers']));piece=[mm(q)];cost+=float(costs[3]+(costs[4] if 2 in (p[2],q[2]) else 0));heading=None
                else:
                    piece.append(mm(q));dx,dy=q[0]-p[0],q[1]-p[1];h=round(math.atan2(dy,dx)/(math.pi/4))%8;cost+=math.hypot(dx,dy)*float(costs[p[2]])
                    if heading is not None:
                        turn=min(abs(h-heading),8-abs(h-heading));cost+=float(costs[5]+costs[6]*(turn-1)) if turn else 0
                    heading=h
            emit(path[-1][2],piece);length=sum(track_length(t) for t in ts)
            if length>i['max_length_mm']:break
            cand={**b,'tracks':b['tracks']+ts,'vias':b['vias']+vs};after=audit(cand)
            if (not any(set(i['terminals'])<=set(g) for g in after['nets'][n]['groups']) if branch else after['nets'][n]['components']!=1) or (branch and after['nets'][n]['components']>=before['nets'][n]['components']) or any(after['nets'][q]!=before['nets'][q] for q in b['nets'] if q!=n) or any(x not in before['findings'] for x in after['findings']) or after['baseline_pad_findings']!=before['baseline_pad_findings'] or after['fixed_overlap']!=before['fixed_overlap']:break
            if requested_tracks or 'max_turn_deg' in i:
                from .timing_bundle import _angular
                if any(v[-1]!='branch' for v in _angular(cand,{n})['violations']):break
            choices.append((cost,length,len(vs),cand,after));break
    if not choices:return blocked('bounded search or independent geometry gate rejected all routes')
    cost,length,nv,cand,after=min(choices,key=lambda x:x[:3]);return cand,{**report,'status':'accepted','candidate_digest':digest(cand),'cost':cost,'length_mm':length,'vias':nv,'audit':after,'feasible_candidates':len(choices)}

def route_two_terminal(board, intent, kernel: RoutingKernel | None = None):
    """Evaluate one two-terminal or branch transaction without mutating input."""
    kernel = kernel or load_kernel()
    candidate, report = run(board, intent, kernel)
    return candidate, report


def evaluate(board, intent, kernel: RoutingKernel | None = None,
             verify=None):
    """Evaluate a transaction and optionally run authoritative verification."""
    candidate, report = route_two_terminal(board, intent, kernel)
    if verify is not None:
        report["verification"] = verify(candidate, intent, report)
        if report["status"] == "accepted" and report["verification"].get("status") != "accepted":
            report["status"] = "rejected"
            report["reason"] = report["verification"].get("reason", "authoritative verification rejected candidate")
    return candidate, report
