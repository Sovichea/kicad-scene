"""Experimental fixture power allocation from actual supply-via locations.

Power regions are generated from a clearance-aware raster tree; the canonical
zone solver, rather than this planner, produces final copper and antipads.
This is not a PDN impedance or current-carrying-capacity design.
"""
from copy import deepcopy
from pathlib import Path
import json, sys, math, time
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.ndimage import distance_transform_edt
from shapely import intersects_xy
from shapely.geometry import LineString,Point,box
from shapely.ops import unary_union
from kicad_scene.routing.geometry import audit,copper,shape,clearance
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene.routing.planner import plane_escape
from benchmark_six_layer_bga import RAILS,save,export,zone_specs,filled,bounded,TrialTimeout


def polyshape(p):
    return {'kind':'polygon','outer':[list(x) for x in p.exterior.coords[:-1]],'holes':[[list(x) for x in h.coords[:-1]] for h in p.interiors]}


def supply_escape_recovery(board, statuses):
    c=deepcopy(board);report={}
    for p in c['pads']:
        if p['net'] not in RAILS or statuses.get(p['id']):continue
        prior=audit(c);trial=deepcopy(c)
        q={'defaults':{'width_mm':.1},'plane_escape':{'diameter_mm':.48,'drill_mm':.25,'width_mm':.1,'escape_radius_tenths':12,'escape_step_mm':.1}}
        try:ok=bounded(lambda:plane_escape(trial,p,q),5)
        except TrialTimeout:ok=False
        if ok and clean(audit(trial)) and preserves_connections(prior,audit(trial)):
            c=trial;report[p['id']]='accepted'
        else:report[p['id']]='blocked'
    return c,report


def allocate_zone(board,net,prior,step=.2,neck=.18,expand=.65):
    layer='In3.Cu';outline=shape(board['outline']).buffer(-.5)
    # Reserve actual foreign via/pad copper and existing power-domain outlines.
    obstacles=[g.buffer(clearance(board,net,n,layer)+.035) for _,n,g,_,_ in copper(board)[layer] if n!=net]
    obstacles.extend(g.buffer(.2) for g in prior)
    free=outline.difference(unary_union(obstacles));legal=free.buffer(-neck/2)
    minx,miny,maxx,maxy=outline.bounds
    xs=np.arange(minx,maxx+1e-8,step);ys=np.arange(miny,maxy+1e-8,step);nx,ny=len(xs),len(ys);ids=np.arange(nx*ny).reshape(nx,ny)
    mask=intersects_xy(legal,xs[:,None],ys[None,:]);dist=distance_transform_edt(mask)*step
    row=[];col=[];values=[]
    for dx,dy in [(1,0),(0,1),(1,1),(1,-1)]:
        a=(slice(max(0,-dx),min(nx,nx-dx)),slice(max(0,-dy),min(ny,ny-dy)))
        z=(slice(max(0,dx),min(nx,nx+dx)),slice(max(0,dy),min(ny,ny+dy)))
        mid=intersects_xy(legal,(xs[a[0]]+xs[z[0]])[:,None]/2,(ys[a[1]]+ys[z[1]])[None,:]/2)
        ok=mask[a]&mask[z]&mid
        src,dst=ids[a][ok],ids[z][ok];cost=step*math.hypot(dx,dy)*(1+.15/np.maximum(.1,np.minimum(dist[a][ok],dist[z][ok])))
        row.extend([src,dst]);col.extend([dst,src]);values.extend([cost,cost])
    graph=coo_matrix((np.concatenate(values),(np.concatenate(row),np.concatenate(col))),shape=(nx*ny,nx*ny)).tocsr()
    anchors=[v for v in board['vias'] if v['net']==net];sites={};miss=[]
    for v in anchors:
        p=np.array(v['at']);ix,iy=np.rint((p-[minx,miny])/step).astype(int);opts=[]
        for x in range(max(0,ix-3),min(nx,ix+4)):
            for y in range(max(0,iy-3),min(ny,iy+4)):
                q=(xs[x],ys[y]);length=math.dist(p,q)
                if mask[x,y] and length<=.4 and legal.buffer(1e-7).covers(LineString([p,q]) if length>1e-8 else Point(q)):opts.append((length,int(ids[x,y])))
        if opts:sites[v['id']]=(min(opts)[1],v['at'])
        else:miss.append(v['id'])
    if not sites:return None,{'status':'blocked','unreachable':miss}
    def xy(i):return (float(xs[i//ny]),float(ys[i%ny]))
    key=sorted(sites)[0];initial,p=sites.pop(key);tree={initial};lines=[Point(p),LineString([p,xy(initial)])];connected=[key]
    while sites:
        lengths,prev,_=dijkstra(graph,directed=False,indices=sorted(tree),return_predecessors=True,min_only=True)
        key=min(sites,key=lambda k:(lengths[sites[k][0]],k));at,p=sites.pop(key)
        if not np.isfinite(lengths[at]):miss.extend([key,*sites]);break
        path=[at];cur=at
        while cur not in tree:
            cur=int(prev[cur]);assert cur>=0;path.append(cur)
        tree.update(path);lines.append(LineString([p,xy(at)]));lines.append(LineString([xy(i) for i in path]) if len(path)>1 else Point(xy(at)));connected.append(key)
    # Produce a wide polygon wherever clearance permits. Clip near BGA via columns.
    # Keep the actual connected part; no invented fill across gaps.
    geometry=unary_union(lines).buffer(expand,quad_segs=6).intersection(free)
    polygons=[p for p in getattr(geometry,'geoms',[geometry]) if p.geom_type=='Polygon']
    if not polygons:return None,{'status':'blocked','unreachable':miss}
    # A zone outline may contain holes, but native export's outline parser only
    # supports a single outer ring. Use the outer boundary, after rejecting
    # any enclosed earlier power zone; the fill solver makes via antipads.
    from shapely.geometry import Polygon
    poly=max(polygons,key=lambda p:p.area);shell=Polygon(poly.exterior)
    if any(shell.intersects(g.buffer(.19)) for g in prior):return None,{'status':'blocked','reason':'enclosed previous domain','unreachable':miss}
    zone={'id':'AUTO_PWR_'+net,'net':net,'layer':layer,'shape':polyshape(shell),'fill_status':'unfilled','reserve_outline':False,'connect_clearance':.12,'min_thickness':.15,'connect_pads':'yes','pad_connection':2}
    return zone,{'status':'proposed','connected_via_sites':connected,'unreachable':miss,'area_mm2':shell.area}


def run(out):
    base=json.loads((out/'pre-fill.json').read_text());statuses=json.loads((out/'supply-escapes.json').read_text())
    c,recovery=supply_escape_recovery(base,statuses);save(out,'supply-recovery',recovery);print('escape recovery',recovery,flush=True)
    zones=zone_specs()[:2];prior=[];reports={}
    for n in RAILS[1:]:
        z,r=allocate_zone(c,n,prior);reports[n]=r
        if z:zones.append(z);prior.append(shape(z['shape']))
        print(n,r,flush=True)
    c['regions']=zones
    from kicad_scene.routing.geometry import _refilled_regions
    from kicad_scene import zone_fill
    f=_refilled_regions(json.dumps(c,sort_keys=True,separators=(',',':')))
    for z in c['regions']:
        g=f[z['id']][z['layer']];z['fill_status']='generated';z['fills']=[{'layer':z['layer'],'shape':polyshape(p)} for p in zone_fill._polygons(g)]
    save(out,'power-plan-report',reports);save(out,'power-improved',c);a=audit(c);save(out,'power-improved-audit',a);print('power audit',len(a['findings']),{n:(a['nets'][n]['components'],a['nets'][n]['terminals']) for n in RAILS},flush=True)
    native,na=export(out,'power-improved',c);print('native',len(na['findings']),na['joined_links'],flush=True)

if __name__=='__main__':run(Path(sys.argv[1]))
