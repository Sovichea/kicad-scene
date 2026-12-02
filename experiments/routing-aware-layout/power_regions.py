"""Straight-sided additive power regions; experimental, not a native zone filler."""
import copy,json,math,shutil,subprocess,sys,tempfile
from pathlib import Path
import numpy as np
from shapely.geometry import LineString,MultiPoint
from shapely.ops import unary_union
from power_shape import BOARD,KEEP,RF,copper,geom,mesh,estimate,polys,rho,accept
D=Path(__file__).resolve().parent
N=np.array([(1,0),(1,1),(0,1),(-1,1),(-1,0),(-1,-1),(0,-1),(1,-1)],float)
PAIRS=[(i,j,np.linalg.inv(N[[i,j]])) for i in range(8) for j in range(i+1,8) if abs(np.linalg.det(N[[i,j]]))>.1]
def envelope(g,margin=0):
    """Circumscribed eight-direction envelope, not an inscribed approximation."""
    h=g.convex_hull;pts=np.asarray(h.exterior.coords if h.geom_type=='Polygon' else h.coords)
    limits=np.max(pts@N.T,axis=0)+margin*np.linalg.norm(N,axis=1)
    corners=[]
    for i,j,inv in PAIRS:
        p=inv@limits[[i,j]]
        if np.all(N@p<=limits+1e-9):corners.append(p)
    return MultiPoint(corners).convex_hull

def rings(g):
    return [r for p in polys(g) for r in (p.exterior,*p.interiors)]
def vertex_count(g):return sum(len(r.coords)-1 for r in rings(g))
def bad_edges(g):
    bad=[]
    for r in rings(g):
        for a,b in zip(r.coords,list(r.coords)[1:]):
            dx,dy=b[0]-a[0],b[1]-a[1];L=math.hypot(dx,dy)
            if L<1e-7:continue
            angle=math.degrees(math.atan2(dy,dx));err=abs(angle-45*round(angle/45))
            if err>.5:bad.append((L,err))
    return bad

def expand_regions(c,cfg,fields):
    out,_,_=copper(c);added=[];details=[]
    for n,field in fields.items():
        for l in field[2]:
            forbidden=[envelope(g,(.2 if k in RF or n in RF else .15)+cfg['clearance_margin_mm']+.005) for (k,ll),gs in out.items() if ll==l and k!=n for g in gs]
            allowed=BOARD.difference(unary_union(forbidden+[KEEP]));old=unary_union(out[n,l]);pieces=[]
            for i,t in enumerate(c['traces']):
                if (t['net'],t['layer'])!=(n,l) or math.dist(t['a'],t['b'])<1e-8:continue
                I=estimate(t,field,cfg);target=min(cfg['max_width_mm'],max(cfg['min_target_mm'],2*t['width'],rho(cfg)*I/(cfg['thickness_um'][l]/1000*(cfg['gradient_budget_mv_per_mm_assumed']/1000))))
                target=min(cfg['max_width_mm'],max(t['width'],math.ceil(target/.2-1e-9)*.2))
                pieces.append(envelope(LineString([t['a'],t['b']]),target/2));details.append(dict(track=i,net=n,layer=l,estimated_peak_ma=I*1000,target_width_mm=target))
            if not pieces:continue
            g=unary_union(pieces);r=cfg.get('region_merge_mm',.35)
            # Fill small bays between adjacent copper envelopes with mitered boundaries.
            if r:g=g.buffer(r,join_style='mitre',mitre_limit=8).buffer(-r,join_style='mitre',mitre_limit=8)
            g=g.intersection(allowed);r=cfg.get('region_cleanup_mm',.10)
            if r:g=g.buffer(-r,join_style='mitre',mitre_limit=8).buffer(r,join_style='mitre',mitre_limit=8).intersection(g)
            for p in polys(g):
                if p.intersection(old).area<=1e-5 or p.difference(old).area<=.002:continue
                if not p.is_valid or bad_edges(p):print('bad', n,l,p.is_valid,bad_edges(p)[:20],flush=True);raise ValueError('invalid or non-octilinear region')
                added.append(dict(net=n,layer=l,outer=list(map(list,p.exterior.coords)),holes=[list(map(list,h.coords)) for h in p.interiors]));out[n,l].append(p)
    return added,details

def run(base,cfg):
    before={};after={};fields={}
    for it in cfg['nets']:
        n=it['net'];before[str(n)]=[]
        for h in cfg['mesh_mm']:
            r,f=mesh(base,cfg,it,h);before[str(n)].append(r);fields[n]=f
    c=copy.deepcopy(base);p,details=expand_regions(base,cfg,fields);c['power_polygons']=p
    for it in cfg['nets']:after[str(it['net'])]=[mesh(c,cfg,it,h)[0] for h in cfg['mesh_mm']]
    old,_,_=copper(base);new,_,_=copper(c);area={f'{n}/{l}':unary_union(new[n,l]).area-unary_union(old[n,l]).area for n in fields for l in ('F.Cu','B.Cu')}
    return c,dict(before=before,after=after,added_area_mm2=area,polygon_count=len(p),width_trials=details,outline_vertices=sum(vertex_count(geom(x)) for x in p),non_octilinear_edges=sum(len(bad_edges(geom(x))) for x in p),limitations=cfg['limitations']+['Additive region outlines are octilinear; underlying pad and track envelopes remain rounded. Minimum finished copper neck and thermal relief are not validated.'])
if __name__=='__main__':
    cfg=json.loads((D/'power_intent.json').read_text());base=json.loads((D/'v5_candidate.json').read_text());c,r=run(base,cfg)
    with tempfile.TemporaryDirectory(prefix='region-trial-') as tmp:
        tmp=Path(tmp);shutil.copyfile(D/'audit.py',tmp/'audit.py');(tmp/'candidate.json').write_text(json.dumps(c,separators=(',',':')))
        subprocess.run([sys.executable,str(tmp/'audit.py')],check=True,timeout=120)
        a=json.loads((tmp/'audit.json').read_text());accept(base,c,r,a);r['status']='accepted_geometric_dc_region_candidate';r['geometry_gate']='passed';r['numerical_scope']='two pitches only; ideal ground; no convergence certification';(tmp/'power_report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
        for f in ('candidate.json','audit.json','power_report.json'):shutil.copyfile(tmp/f,D/f)
    print(r['added_area_mm2'],r['polygon_count'],r['outline_vertices'])
    for n in r['before']:
        for s in r['before'][n][-1]['cases']:print(n,s,[h['cases'][s]['worst_load_drop_mv'] for h in r['before'][n]],[h['cases'][s]['worst_load_drop_mv'] for h in r['after'][n]])
