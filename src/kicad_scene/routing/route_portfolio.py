"""Select compatible complete physical routes, within a finite candidate model."""
from collections import defaultdict
from itertools import combinations
import numpy as np
from scipy.optimize import milp, Bounds, LinearConstraint
from scipy.sparse import coo_matrix
from shapely.geometry import Point
from shapely.ops import unary_union
from .geometry import clearance, hole_spacing
from .tuning_windows import window_region
from ..track_geometry import track_copper


def footprint(option):
    shapes=defaultdict(list)
    for t in option['tracks']:
        shapes[t['layer'],t['net']].append(track_copper(t))
    for v in option['vias']:
        g=Point(*v['at']).buffer(v['diameter_mm']/2,quad_segs=32)
        for l in v['layers']:shapes[l,v['net']].append(g)
    cu={k:unary_union(g) for k,g in shapes.items()}
    holes=unary_union([Point(*v['at']).buffer(v['drill_mm']/2,quad_segs=24) for v in option['vias']])
    windows=[(w['layer'],window_region(w)) for w in option.get('tuning_windows',[])]
    ids={t['id'] for k in ('tracks','vias','tuning_windows') for t in option.get(k,[])}
    return cu,holes,windows,ids


def conflicts(board,a,b):
    ca,ha,wa,ia=a;cb,hb,wb,ib=b
    if ia&ib:return True
    if not ha.is_empty and not hb.is_empty and ha.distance(hb)<hole_spacing(board)-1e-5:return True
    for (l,n),g in ca.items():
        for (k,m),h in cb.items():
            if l!=k or n==m:continue
            d=g.distance(h)
            if d<1e-7 or d<clearance(board,n,m,l)-1e-5:return True
    for windows,cu,holes in ((wa,cb,hb),(wb,ca,ha)):
        for l,g in windows:
            if g.intersects(holes) or any(k==l and g.intersects(h) for (k,n),h in cu.items()):return True
    return any(l==k and g.intersection(h).area>1e-9 for l,g in wa for k,h in wb)


def select_routes(board,fixed,options,required,*,exclude=(),time_limit=20.):
    """Maximize joined links, then retain reference geometry on ties.

    Caller must verify provenance, connectivity, plane refill and timing.
    """
    if not options:return [],{'status':'blocked','reason':'empty portfolio'}
    fps=[footprint(o) for o in options];ff=footprint(fixed)
    byunit=defaultdict(list);forbidden=[];edges=[]
    for i,o in enumerate(options):
        byunit[o['unit']].append(i)
        if conflicts(board,ff,fps[i]):forbidden.append(i)
    if not set(required)<=set(byunit):return [],{'status':'blocked','reason':'missing required unit'}
    for i,j in combinations(range(len(options)),2):
        if options[i]['unit']!=options[j]['unit'] and conflicts(board,fps[i],fps[j]):edges.append((i,j))
    rows=[];lo=[];hi=[]
    def add(indices,low,high):rows.append(tuple(indices));lo.append(low);hi.append(high)
    for key,ids in byunit.items():add(ids,1 if key in required else 0,1)
    for i in forbidden:add([i],0,0)
    for i,j in edges:add([i,j],0,1)
    for ids in exclude:
        if ids:add(ids,0,len(ids)-1)
    rr=[];cc=[]
    for k,ids in enumerate(rows):rr.extend([k]*len(ids));cc.extend(ids)
    matrix=coo_matrix((np.ones(len(rr)),(rr,cc)),shape=(len(rows),len(options))).tocsc()
    weights=np.array([o['joined']*(len(options)+1)+int(o.get('reference',False)) for o in options],dtype=float)
    res=milp(-weights,integrality=np.ones(len(options)),bounds=Bounds(0,1),constraints=LinearConstraint(matrix,lo,hi),options={'time_limit':time_limit})
    ids=[] if res.x is None else [i for i,x in enumerate(res.x) if x>.5]
    valid=bool(ids) and all(lo[k]-1e-6<=sum(i in ids for i in row)<=hi[k]+1e-6 for k,row in enumerate(rows))
    return (ids if valid else []),{'status':'accepted' if valid else 'blocked','solver_status':int(res.status),'gap':getattr(res,'mip_gap',None),'candidates':len(options),'conflicts':len(edges),'fixed_conflicts':len(forbidden),'selected_joined':sum(options[i]['joined'] for i in ids) if valid else 0}
