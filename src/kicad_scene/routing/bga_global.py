"""Prospective BGA channel allocation (experimental, finite candidate model).

Allocate physical launch and escape copper *before* trunk routing. A channel
reservation is provisional, never a completed net. The allocator sees all
requested groups together; it does not claim global trunk routability.
"""
from copy import deepcopy
from itertools import product, combinations
import math
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
from shapely.geometry import Point
from shapely.ops import unary_union
from shapely.strtree import STRtree
from .bga_layers import _bank_shifts
from .bga_allocation import launch_catalog
from .bga_channels import bank_channels
from .geometry import audit, digest, clearance, hole_spacing, shape, copper, constraint_layer
from .placement import clean, preserves_connections
from .timing_bundle import _routing_region, _contains_copper, _region_track_copper
from ..track_geometry import track_copper


def _members(request):
    return [m for p in request['timing']['pairs'] for m in p['group']['members']]


def _option(board, key, launches, shifts, layer=None, channels=()):
    tracks=[v['track'] for v in launches.values()]+[t for ch in channels for t in ch['tracks']]
    vias=[v['via'] for v in launches.values()]
    physical={l:unary_union([_region_track_copper(t) for t in tracks if t['layer']==l]+[Point(*v['at']).buffer(v['diameter_mm']/2,quad_segs=32) for v in vias if l in v['layers']]) for l in board['layers']}
    drills=unary_union([Point(*v['at']).buffer(v['drill_mm']/2,quad_segs=32) for v in vias])
    anchors=[]
    if channels:
        for ch in channels:
            pts=list(ch['anchors'].values());w=max(t['width_mm'] for t in ch['tracks']);radius=(math.dist(pts[0],pts[-1])/2+w/2)/math.cos(math.pi/8)+.02
            anchors.append(Point(*(sum(p[i] for p in pts)/len(pts) for i in range(2))).buffer(radius,quad_segs=16))
    return dict(key=key,launches=launches,shifts=[list(s) for s in shifts],layer=layer,channels=list(channels),tracks=tracks,vias=vias,physical=physical,drills=drills,anchors=anchors,nets={t['net'] for t in tracks},cost=sum(ch['length_mm']+2*ch['neckdown_mm'] for ch in channels))


def _conflict(board,a,b):
    # Conservative union clearance: distinct requests are kept apart even if
    # they share a supply net. The independent board audit is still mandatory.
    if a['drills'].distance(b['drills'])<hole_spacing(board)-1e-6:return True
    for l in board['layers']:
        g,h=a['physical'][l],b['physical'][l]
        if g.is_empty or h.is_empty:continue
        gap=max(clearance(board,n,None,l) for n in a['nets']|b['nets'])
        if g.intersects(h) or g.distance(h)<gap-1e-6:return True
        # A clear launch anchor is needed by the subsequent full-width trunk.
        # Prevent other planned copper from consuming that handoff area.
        if l==a['layer'] and any(p.distance(h)<gap-1e-6 or p.intersects(h) for p in a['anchors']):return True
        if l==b['layer'] and any(p.distance(g)<gap-1e-6 or p.intersects(g) for p in b['anchors']):return True
        if l==a['layer']==b['layer'] and any(p.intersects(q) for p in a['anchors'] for q in b['anchors']):return True
    return False


def _timing_options(board,request,layers,pitch,width,diameter,drill,bank_limit,catalog):
    members=_members(request);key=request['timing']['id'];policy=request['bundle_routing'];nets={m['net'] for m in members};nominal=request['timing']['pairs'][0]['group']['width_mm'];shifts=_bank_shifts(board,members,pitch)
    # Cache each bank's four launch configurations and per-layer channels.
    choices={};candidate,conflict=catalog
    for side in ('from','to'):
        ids=[m[side] for m in members]
        for shift in sorted({v[0 if side=='from' else 1] for v in shifts}):
            sites=[candidate(pid,shift,None,0.) for pid in ids]
            if not all(sites) or any(conflict(a,b) for a,b in combinations(sites,2)):continue
            launch={v['pid']:{'track':v['track'],'via':v['via']} for v in sites}
            c=deepcopy(board);c['tracks'].extend(v['track'] for v in launch.values());c['vias'].extend(v['via'] for v in launch.values())
            for layer in layers:
                region,guard=_routing_region(c,nets,layer,policy)
                if region is not None and any(not _contains_copper(region,guard,track_copper(v['track'])) or not _contains_copper(region,guard,Point(*v['via']['at']).buffer(diameter/2)) for v in launch.values()):continue
                channels=list(bank_channels(c,launch,ids,side,layer,policy,nominal,width,pitch,region,guard,limit=bank_limit))
                if channels:choices[side,shift,layer]=(launch,channels)
    for layer in layers:
        for a,z in shifts:
            if ('from',a,layer) not in choices or ('to',z,layer) not in choices:continue
            la,ca=choices['from',a,layer];lz,cz=choices['to',z,layer]
            for x,y in product(ca,cz):
                p=_option(board,key,la,[a],layer,[x]);q=_option(board,key,lz,[z],layer,[y])
                if not _conflict(board,p,q):yield _option(board,key,{**la,**lz},[a,z],layer,[x,y])


def _ordinary_options(board,pid,layers,pitch,width,diameter,drill,catalog,limit):
    """Enumerate actual single-pad escapes, not only interstitial sites."""
    pads={p['id']:p for p in board['pads']};p=pads[pid];part=next(x for x in board['parts'] if x['id']==p['part'])
    bounds=shape(part['envelope']).bounds;at=p['at'];dirs=[(-1,0),(1,0),(0,-1),(0,1)]
    distances=[at[0]-bounds[0],bounds[2]-at[0],at[1]-bounds[1],bounds[3]-at[1]]
    # The two nearest package edges are a bounded catalog, not manual paths.
    directions=[d for _,d in sorted(zip(distances,dirs))[:2]]
    candidate,_=catalog
    for shift in product((pitch/2,-pitch/2),repeat=2):
        site=candidate(pid,shift,None,0.)
        if not site:continue
        launch={pid:{'track':site['track'],'via':site['via']}}
        c={**board,'tracks':board['tracks']+[site['track']],'vias':board['vias']+[site['via']]}
        for layer in layers:
            for direction in directions:
                for ch in bank_channels(c,launch,[pid],'ordinary',layer,{},width,width,pitch,limit=limit,outward=direction):
                    yield _option(board,pid,launch,[shift],layer,[ch])


def _trunk_reachability(board, request, options):
    """Optimistic static single-layer reachability, not a detailed route.

    Ignore intra-bundle coupling, turns, tuning and other proposed channels.
    A continuous single-conductor centerline must be possible for each member
    on the common trunk layer. Use relaxed clearances to avoid rejecting
    candidates at numerical boundaries. Recompute on every static input.
    """
    members=_members(request);nets={m['net'] for m in members}
    w=min(p['group']['width_mm'] for p in request['timing']['pairs']);cu=copper(board)
    bylayer={};valid=[];rejected={}
    for option in options:
        layer=option['layer']
        if layer not in bylayer:
            region,guard=_routing_region(board,nets,layer,request['bundle_routing'])
            edge=max(board['rules']['edge_clearance_mm'],(board.get('constraints') or {}).get('edge_clearance_mm') or 0,(constraint_layer(board,layer) or {}).get('min_edge_clearance') or 0)
            # Optimistic relaxation: continuous centerlines with 1 um slack
            # on the nominal radius/clearance, not an exact bottleneck proof.
            slack=.001;radius=max(0.,w/2-slack)
            free=shape(board['outline']).buffer(-max(0.,edge+radius-slack))
            if region is not None:free=free.intersection(region.buffer(-max(0.,guard+radius-slack)))
            obstacles=[shape(k['shape']).buffer(radius) for k in board['keepouts'] if layer in k['layers']]
            obstacles.extend(g.buffer(max(0.,radius+min(clearance(board,n,other,layer) for n in nets)-slack)) for _,other,g,_,_ in cu[layer] if other not in nets)
            free=free.difference(unary_union(obstacles))
            bylayer[layer]=[free] if free.geom_type=='Polygon' and not free.is_empty else [g for g in getattr(free,'geoms',[]) if g.geom_type=='Polygon' and not g.is_empty]
        a,z=option['channels'];components=bylayer[layer]
        ok=all(any(g.covers(Point(*a['anchors'][m['from']])) and g.covers(Point(*z['anchors'][m['to']])) for g in components) for m in members)
        if ok:valid.append(option)
        else:rejected[layer]=rejected.get(layer,0)+1
    return valid,rejected


def allocate_bga_channels(board, requests, site_pads=(), *, ordinary_pads=(), layers=('In2.Cu','B.Cu'), pitch=.8, width=.1, diameter=.48, drill=.25, bank_limit=2, time_limit=20., balance_corridors=True, complete_nets=False, trunk_reachability=False):
    """Jointly reserve ordered banks, actual local channels and supply/ordinary sites.

    Candidate count is bounded by four shifts per bank, available layers, and
    bank_limit. No caller-specified channel paths. With ordinary_pads, maximize
    assigned terminal coverage (timing requests remain atomic); otherwise retain
    the legacy timing-first objective. With complete_nets, require all ordinary
    terminals of a net or none, prioritize site-only demands, then maximize
    potential pad-to-pad links. Prefer compatible endpoint layers and lower
    corridor overlap and channel cost.
    With trunk_reachability, screen disconnected fixed single-layer domains.
    This is a local resource model, not a proof of trunk feasibility.
    """
    before=audit(board);site_pads=list(site_pads);ordinary_pads=list(ordinary_pads);requests=list(requests)
    if not clean(before):raise ValueError('unclean channel baseline')
    if type(bank_limit) is not int or not 1<=bank_limit<=4 or not layers or len(set(layers))!=len(layers) or not set(layers)<=set(board['layers']) or 'F.Cu' in layers or time_limit<=0:raise ValueError('invalid channel planning policy')
    if not 0<drill<diameter or not 0<width or not 0<pitch:raise ValueError('invalid physical launch policy')
    padmap={p['id']:p for p in board['pads']};existing={t['id'] for t in board['tracks']+board['vias']}
    def check_pads(ids):
        if any(pid not in padmap or not padmap[pid]['net'] or padmap[pid]['layers']!=['F.Cu'] or padmap[pid]['drill_mm'] for pid in ids):raise ValueError('expected assigned top SMD lands')
        if any(f'bga:t:{pid}' in existing or f'bga:v:{pid}' in existing for pid in ids):raise ValueError('already escaped pad')
    ordinary_by_net={}
    check_pads(ordinary_pads)
    for pid in ordinary_pads:ordinary_by_net.setdefault(padmap[pid]['net'],[]).append(pid)
    if complete_nets:
        for n,ids in ordinary_by_net.items():
            if len(ids)<2 or set(ids)!={p['id'] for p in board['pads'] if p['net']==n}:
                raise ValueError('complete-net allocation requires every ordinary net terminal')
    claimed=set();keys=set();opts=[];counts={};reachability_rejections={};catalog=launch_catalog(board,width=width,diameter=diameter,drill=drill);candidate,_=catalog
    for r in requests:
        key=r['timing']['id'];pads=[m[k] for m in _members(r) for k in ('from','to')]
        if key in keys or len(set(pads))!=len(pads) or claimed.intersection(pads) or set(layers)&set(r.get('protected_layers',[])):raise ValueError('overlapping or protected channel requests')
        check_pads(pads)
        keys.add(key);claimed.update(pads);v=list(_timing_options(board,r,layers,pitch,width,diameter,drill,bank_limit,catalog))
        if trunk_reachability:
            v,rejected=_trunk_reachability(board,r,v)
            reachability_rejections[key]=rejected
        counts[key]=len(v);opts.extend(v)
    for pid in site_pads+ordinary_pads:
        if pid in claimed or pid in keys:raise ValueError('pad requested twice')
        check_pads([pid]);claimed.add(pid);keys.add(pid);v=[]
        if pid in ordinary_pads:
            v=list(_ordinary_options(board,pid,layers,pitch,width,diameter,drill,catalog,1))
        else:
            for shift in product((pitch/2,-pitch/2),repeat=2):
                site=candidate(pid,shift,None,0.)
                if site:v.append(_option(board,pid,{pid:{'track':site['track'],'via':site['via']}},[shift]))
        counts[pid]=len(v);opts.extend(v)
    # Spatial broad phase includes all copper and handoff discs, then applies
    # layer-specific distances. Same-request options are mutually exclusive.
    envelopes=[unary_union([*o['physical'].values(),*o['anchors']]).envelope for o in opts];tree=STRtree(envelopes);rows=[];cols=[];upper=[]
    def add(indices):
        rows.extend([len(upper)]*len(indices));cols.extend(indices);upper.append(1.)
    for key in sorted(keys):
        ii=[i for i,o in enumerate(opts) if o['key']==key]
        if ii:add(ii)
    max_gap=max(clearance(board,n,None,l) for n in [None,*board['nets']] for l in board['layers']);margin=max(max_gap,hole_spacing(board));conflicts=0
    for i,g in enumerate(envelopes):
        for j in tree.query(g.buffer(margin+1e-6)):
            j=int(j)
            if j<=i or opts[i]['key']==opts[j]['key']:continue
            if _conflict(board,opts[i],opts[j]):add([i,j]);conflicts+=1
    # A soft prospective congestion term for overlapping authorized corridors.
    # It biases layer selection without declaring two groups geometrically
    # incompatible just because their routing regions overlap.
    data=[1.]*len(rows);overlaps=[];region_by_key={r['timing']['id']:shape(r['bundle_routing']['routing_region']) for r in requests if 'routing_region' in r['bundle_routing']}
    if balance_corridors:
        for a,b in combinations(sorted(region_by_key),2):
            ga,gb=region_by_key[a],region_by_key[b];weight=ga.intersection(gb).area/min(ga.area,gb.area)
            if weight<=1e-8:continue
            for l in layers:
                ia=[i for i,o in enumerate(opts) if o['key']==a and o['layer']==l];ib=[i for i,o in enumerate(opts) if o['key']==b and o['layer']==l]
                if not ia or not ib:continue
                y=len(opts)+len(overlaps);rows.extend([len(upper)]*(len(ia)+len(ib)+1));cols.extend(ia+ib+[y]);data.extend([1.]*(len(ia)+len(ib))+[-1.]);upper.append(1.);overlaps.append((a,b,l,weight))
    # Selection sums for all terminals of a net must be equal, including
    # when one terminal has no candidate. Layer changes remain legal.
    layer_terms=[]
    if complete_nets:
        def row(indices,values,bound):
            rows.extend([len(upper)]*len(indices));cols.extend(indices);data.extend(values);upper.append(bound)
        bykey={k:[i for i,o in enumerate(opts) if o['key']==k] for k in keys}
        for ids in ordinary_by_net.values():
            first=bykey[ids[0]]
            for pid in ids[1:]:
                other=bykey[pid];values=[1.]*len(first)+[-1.]*len(other)
                row(first+other,values,0.);row(first+other,[-v for v in values],0.)
            for a,b in combinations(ids,2):
                for la,lb in product(layers,repeat=2):
                    if la==lb:continue
                    ia=[i for i in bykey[a] if opts[i]['layer']==la];ib=[i for i in bykey[b] if opts[i]['layer']==lb]
                    if not ia or not ib:continue
                    y=len(opts)+len(overlaps)+len(layer_terms)
                    row(ia+ib+[y],[1.]*(len(ia)+len(ib))+[-1.],1.)
                    layer_terms.append((a,b,la,lb))
    selected=[];status='no_candidates';gap=None;timing_keys={r['timing']['id'] for r in requests}
    if opts:
        nv=len(opts)+len(overlaps)+len(layer_terms);A=coo_matrix((data,(rows,cols)),shape=(len(upper),nv)).tocsc()
        # Legacy mode prioritizes complete timing groups. Mixed mode values
        # each assigned physical terminal equally across request classes.
        costs=np.array([-(len(site_pads)+1)*(len(keys)+1) if o['key'] in timing_keys and not ordinary_pads else 0 for o in opts],float)
        costs-=np.array([len(o['launches']) for o in opts]);max_cost=max(o['cost'] for o in opts);costs+=np.array([(.001 if balance_corridors else 1.)*(o['cost']/(1+max_cost)/(len(opts)+1)+i/(len(opts)+1)**2) for i,o in enumerate(opts)])
        if complete_nets:
            # All site-only requests dominate potential signal link counts.
            # Combined soft penalties are strictly less than one link.
            timing_links={r['timing']['id']:len(_members(r)) for r in requests}
            ordinary_links={ids[0]:len(ids)-1 for ids in ordinary_by_net.values()}
            priority=1+sum(timing_links.values())+sum(ordinary_links.values())
            costs=np.array([-priority if o['key'] in site_pads else -timing_links.get(o['key'],ordinary_links.get(o['key'],0)) for o in opts],float)
            costs+=np.array([.1*(o['cost']/(1+max_cost)+i/(len(opts)+1))/(len(opts)+1) for i,o in enumerate(opts)])
        costs=np.r_[costs,[(.3 if complete_nets else .5)*w/max(1,sum(v[3] for v in overlaps)) for _,_,_,w in overlaps],[.2/max(1,len(layer_terms))]*len(layer_terms)]
        # Overlap rows have a -1 auxiliary term and may take a negative value.
        res=milp(costs,integrality=np.ones(nv),bounds=Bounds(0,1),constraints=LinearConstraint(A,-np.inf,np.array(upper)),options={'time_limit':time_limit,'mip_rel_gap':0.});status='optimal' if res.status==0 else 'bounded';gap=getattr(res,'mip_gap',None)
        if res.x is not None:selected=[i for i,x in enumerate(res.x[:len(opts)]) if x>.5]
    c=deepcopy(board);alloc={}
    for i in selected:
        o=opts[i];c['tracks'].extend(deepcopy(o['tracks']));c['vias'].extend(deepcopy(o['vias']));alloc[o['key']]={k:deepcopy(o[k]) for k in ('launches','shifts','layer','channels')}
    full=[n for n,ids in sorted(ordinary_by_net.items()) if all(k in alloc for k in ids)]
    partial=[n for n,ids in sorted(ordinary_by_net.items()) if any(k in alloc for k in ids) and n not in full]
    if complete_nets and partial:return board,{'status':'blocked','reason':'solver returned partial ordinary demand','rolled_back':True}
    after=audit(c)
    if not clean(after) or not preserves_connections(before,after):return board,{'status':'blocked','reason':'physical audit rejected provisional allocation','findings':after['findings'],'rolled_back':True}
    return c,dict(status='accepted',solver_status=status,mip_gap=gap,options_per_request=counts,candidate_count=len(opts),conflicts=conflicts,overlap_terms=len(overlaps),same_layer_overlap_score=sum(w for a,b,l,w in overlaps if a in alloc and b in alloc and alloc[a]['layer']==alloc[b]['layer']==l),allocations=alloc,assigned_timing_groups=sum(k in timing_keys for k in alloc),assigned_ordinary_channels=sum(k in ordinary_pads for k in alloc),assigned_site_pads=sum(k in site_pads for k in alloc),baseline_digest=digest(board),candidate_digest=digest(c),allocation_objective='complete_nets' if complete_nets else 'terminal_coverage' if ordinary_pads else 'timing_first',fully_reserved_ordinary_nets=full,partial_ordinary_nets=partial,unreserved_ordinary_nets=sorted(set(ordinary_by_net)-set(full)-set(partial)),ordinary_layer_mismatches=sum(a in alloc and b in alloc and alloc[a]['layer']==la and alloc[b]['layer']==lb for a,b,la,lb in layer_terms),static_trunk_reachability=trunk_reachability,static_trunk_rejections=reachability_rejections,scope='local launch copper and trunk handoff reservations only')


def release_bga_allocation(board, allocation):
    """Release only exact reserved copper; never remove completed trunks."""
    c=deepcopy(board);tracks=[v['track'] for v in allocation['launches'].values()]+[t for ch in allocation['channels'] for t in ch['tracks']];vias=[v['via'] for v in allocation['launches'].values()]
    if allocation['channels'] and any(t['net'] in {v['net'] for v in tracks} and t not in tracks for t in c['tracks']):raise ValueError('cannot release a consumed channel reservation')
    for t in tracks:c['tracks'].remove(t)
    for v in vias:c['vias'].remove(v)
    return c


def route_reserved_channels(board,request,allocation,**kwargs):
    """Consume a planner-generated channel reservation or roll back intact."""
    from .bga_layers import route_allocated_bga_bundle
    if request.get('baseline_digest')!=digest(board):raise ValueError('stale channel intent')
    if not allocation['channels'] or allocation['layer'] is None:raise ValueError('expected complete channel reservation')
    base=deepcopy(board)
    for ch in allocation['channels']:
        for t in ch['tracks']:base['tracks'].remove(t)
    q=deepcopy(request);q['baseline_digest']=digest(base)
    c,r=route_allocated_bga_bundle(base,q,[allocation['layer']],allocation,channel_escape=True,allocated_channels=allocation['channels'],**kwargs)
    if r['status']!='accepted':return board,{**r,'reserved_channels_retained':True,'rolled_back':True}
    if any(t not in c['tracks'] for ch in allocation['channels'] for t in ch['tracks']):return board,{'status':'blocked','reason':'channel reservation was not consumed exactly','rolled_back':True}
    return c,{**r,'used_joint_channel_allocation':True}
