"""Experimental tapered supply copper and DC sheet mesh. No native write."""
import copy,json,math
from pathlib import Path
from collections import defaultdict
import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve
from shapely import intersects_xy
from shapely.geometry import Point,box,LineString,Polygon
from shapely.ops import unary_union
D=Path(__file__).resolve().parent
LAYERS=['F.Cu','B.Cu','In2.Cu','In1.Cu']; RF={4,5,6,15,16,40,41,42,43,54,55}
BOARD=box(54.25,50.25,106.75,94.75); KEEP=box(83.45,94.95,96.65,100.35)
def disk(x,y,r):return Point(x,y).buffer(r,quad_segs=32)
def padshape(p):
    x,y,w,h=[p[k] for k in ('x','y','w','h')]
    return disk(x,y,w/2) if p['shape'] in ('c','n') else box(x-w/2,y-h/2,x+w/2,y+h/2)
def polys(g):
    if g.geom_type=='Polygon':return [] if g.is_empty else [g]
    return [p for q in getattr(g,'geoms',[]) for p in polys(q)]
def geom(p):return Polygon(p['outer'],p['holes'])
def copper(c):
    out=defaultdict(list);terms={};bridges=[]
    for f in c['parts']:
        for p in f['world_pads']:
            if p['shape']=='p':continue
            g=padshape(p);n=p['net'];dr=p['drill']
            for l in (LAYERS if dr else ['B.Cu'] if p['shape']=='b' else ['F.Cu']):out[n,l].append(g)
            if p['shape'] not in ('b','n') and n:terms[f['ref'],p['pin'],n]=g
            if dr and n and p['shape']!='n':bridges.append((n,p['x'],p['y'],p['w']/2,dr/2))
    for t in c['traces']:out[t['net'],t['layer']].append(LineString([t['a'],t['b']]).buffer(t['width']/2,quad_segs=16))
    for v in c['vias']:
        n=v['net'];x,y=v['at'];r=v['diameter']/2
        for l in LAYERS:out[n,l].append(disk(x,y,r))
        bridges.append((n,x,y,r,v['drill']/2))
    for p in c.get('power_polygons',[]):out[p['net'],p['layer']].append(geom(p))
    return out,terms,bridges
def rho(cfg):return 1.724e-5*(1+0.00393*(cfg['temperature_c']-20)) # ohm mm

def mesh(c,cfg,intent,h):
    n=intent['net'];out,terms,bridges=copper(c);bs=[b for b in bridges if b[0]==n]
    layers=['F.Cu']+(['B.Cu'] if any(t['net']==n and t['layer']=='B.Cu' for t in c['traces']) else [])
    if any(t['net']==n and t['layer'] not in layers for t in c['traces']+c.get('power_polygons',[])):raise ValueError('unsupported rail layer')
    x=np.arange(54.25+h/2,106.75,h);y=np.arange(50.25+h/2,94.75,h);grids={};count=0;edges=[]
    holes=unary_union([disk(a,b,ri) for _,a,b,ro,ri in bs])
    for l in layers:
        shape=unary_union(out[n,l]).difference(holes);m=intersects_xy(shape,x[None,:],y[:,None]);idx=np.full(m.shape,-1,np.int32);idx[m]=np.arange(count,count+m.sum());count+=int(m.sum());grids[l]=idx
        g=cfg['thickness_um'][l]/1000/rho(cfg)
        for A,B in ((idx[:,:-1],idx[:,1:]),(idx[:-1,:],idx[1:,:])):
            ok=(A>=0)&(B>=0);edges.append((A[ok],B[ok],np.full(ok.sum(),g)))
    def nodes(l,shape):
        a,b,d,e=shape.bounds;ii=np.where((x>=a)&(x<=d))[0];jj=np.where((y>=b)&(y<=e))[0]
        m=intersects_xy(shape,x[ii][None,:],y[jj][:,None]);v=grids[l][np.ix_(jj,ii)][m];return v[v>=0]
    for _,a,b,ro,ri in bs:
        hubs=[];ann=disk(a,b,ro).difference(disk(a,b,ri))
        for l in layers:
            q=nodes(l,ann)
            if not len(q):raise ValueError('via unresolved at mesh pitch')
            hub=count;count+=1;hubs.append(hub);g=cfg['thickness_um'][l]/1000/rho(cfg)
            edges.append((q,np.full(len(q),hub),np.full(len(q),20*g)))
        if len(hubs)==2:
            t=cfg['via_plating_um_assumed']/1000;r=rho(cfg)*cfg['via_length_mm_assumed']/(2*math.pi*(ri+t/2)*t);edges.append((np.array(hubs[:1]),np.array(hubs[1:]),np.array([1/r])))
    A=np.concatenate([a for a,b,g in edges]);B=np.concatenate([b for a,b,g in edges]);G=np.concatenate([g for a,b,g in edges]);mat=coo_matrix((np.r_[G,G,-G,-G],(np.r_[A,B,A,B],np.r_[A,B,B,A])),shape=(count,count)).tocsr()
    _,labels=connected_components(mat,directed=False);src=nodes('F.Cu',terms[(*intent['source'],n)])
    if not len(src) or len(set(labels[src]))!=1:raise ValueError('source disconnected')
    connected=labels==labels[src[0]];fixed=np.zeros(count,bool);fixed[src]=True;unknown=np.flatnonzero(connected&~fixed);system=mat[unknown][:,unknown].tocsc();results={};volts={}
    for name,loads in intent['cases'].items():
        rhs=np.zeros(count);tn={}
        for ref,ma in loads.items():
            pins=intent['pins'][ref]
            for pin in pins:
                q=nodes('F.Cu',terms[ref,pin,n]);
                if not len(q) or not connected[q].all():raise ValueError(f'load {ref}.{pin} disconnected at {h}')
                rhs[q]+=ma/1000/len(pins)/len(q);tn[ref,pin]=q
        drop=np.zeros(count);drop[unknown]=spsolve(system,rhs[unknown]);drop[~connected]=np.nan
        if not np.isfinite(drop[connected]).all():raise ValueError('nonfinite mesh')
        balance=mat@np.nan_to_num(drop);loss=np.sum(G*np.nan_to_num(drop[A]-drop[B])**2)
        results[name]=dict(loads_ma=loads,source_current_ma=float(-sum(balance[src])*1000),max_kcl_residual_a=float(np.max(abs(balance[unknown]-rhs[unknown]))),loss_mw=float(loss*1000),load_drop_mv={f'{r}.{p}':float(np.mean(drop[q])*1000) for (r,p),q in tn.items()},worst_load_drop_mv=max(float(np.max(drop[q])*1000) for q in tn.values()));volts[name]=drop
    return dict(step_mm=h,nodes=count,disconnected_cells=int((~connected).sum()),cases=results),(x,y,grids,volts)

def estimate(t,field,cfg):
    x,y,grids,vs=field;idx=grids[t['layer']];a,b=t['a'],t['b'];L=math.dist(a,b)
    if L<.1:return 0.
    def sample(p):return idx[np.argmin(abs(y-p[1])),np.argmin(abs(x-p[0]))]
    u,v=sample(a),sample(b)
    if min(u,v)<0:return 0.
    slopes=[abs(z[u]-z[v])/L for z in vs.values() if np.isfinite(z[[u,v]]).all()]
    return max(slopes,default=0)*cfg['thickness_um'][t['layer']]/1000*t['width']/rho(cfg)

def expand(c,cfg,fields):
    out,_,_=copper(c);added=[];details=[]
    for n,field in fields.items():
        for l in field[2]:
            foreign=[g.buffer((.2 if k in RF or n in RF else .15)+cfg['clearance_margin_mm'],quad_segs=16) for (k,ll),gs in out.items() if ll==l and k!=n for g in gs];allowed=BOARD.difference(unary_union(foreign+[KEEP]));old=unary_union(out[n,l]);pieces=[]
            for i,t in enumerate(c['traces']):
                if (t['net'],t['layer'])!=(n,l):continue
                a=np.array(t['a']);b=np.array(t['b']);L=float(np.linalg.norm(b-a))
                if L<1e-8:continue
                I=estimate(t,field,cfg);target=min(cfg['max_width_mm'],max(cfg['min_target_mm'],2*t['width'],rho(cfg)*I/(cfg['thickness_um'][l]/1000*(cfg['gradient_budget_mv_per_mm_assumed']/1000))));m=max(2,math.ceil(L/.10)+1);pts=np.linspace(a,b,m);step=L/(m-1);base=t['width']/2
                rad=np.array([max(base,min(target/2,Point(*p).distance(allowed.boundary)-.005)) if allowed.covers(Point(*p)) else base for p in pts]);slope=cfg['taper_slope']*step
                for j in range(1,m):rad[j]=min(rad[j],rad[j-1]+slope)
                for j in range(m-2,-1,-1):rad[j]=min(rad[j],rad[j+1]+slope)
                norm=np.array([-(b-a)[1],(b-a)[0]])/L
                g=unary_union([disk(*p,r) for p,r in zip(pts,rad)]+[Polygon([pts[j]+norm*rad[j],pts[j+1]+norm*rad[j+1],pts[j+1]-norm*rad[j+1],pts[j]-norm*rad[j]]) for j in range(m-1)]).intersection(allowed)
                track=LineString([a,b]).buffer(base,quad_segs=16);pieces.extend(p for p in polys(g) if p.intersection(track).area>1e-8)
                details.append(dict(track=i,net=n,layer=l,estimated_peak_ma=I*1000,target_width_mm=target,min_local_width_mm=float(2*rad.min()),max_local_width_mm=float(2*rad.max())))
            for p in polys(unary_union(pieces)):
                if p.difference(old).area>1e-4:added.append(dict(net=n,layer=l,outer=list(map(list,p.exterior.coords)),holes=[list(map(list,h.coords)) for h in p.interiors]));out[n,l].append(p)
    return added,details

def run(base,cfg):
    before={};after={};fields={}
    for it in cfg['nets']:
        n=it['net'];before[str(n)]=[]
        for h in cfg['mesh_mm']:
            r,f=mesh(base,cfg,it,h);before[str(n)].append(r);fields[n]=f
    c=copy.deepcopy(base);p,details=expand(base,cfg,fields);c['power_polygons']=p
    for it in cfg['nets']:after[str(it['net'])]=[mesh(c,cfg,it,h)[0] for h in cfg['mesh_mm']]
    old,_,_=copper(base);new,_,_=copper(c);area={f'{n}/{l}':unary_union(new[n,l]).area-unary_union(old[n,l]).area for n in fields for l in ('F.Cu','B.Cu')}
    return c,dict(before=before,after=after,added_area_mm2=area,polygon_count=len(p),width_trials=details,limitations=cfg['limitations'])
def accept(base,c,report,audit):
    for k in ('parts','traces','vias','plane_fills','unrouted'):
        if c[k]!=base[k]:raise ValueError('protected baseline changed: '+k)
    s=audit['summary']
    if any(s[k] for k in ('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs','movable_courtyard_overlaps')):raise ValueError('geometry audit failed')
    if s['non_ground_geometric_links_connected']!=s['non_ground_geometric_links_required'] or s['ground']['attached']!=s['ground']['terminals'] or s['ground']['model_connected_groups']!=1:raise ValueError('connectivity audit failed')
    for n in report['before']:
        for case in report['before'][n][-1]['cases']:
            if report['after'][n][-1]['cases'][case]['worst_load_drop_mv']>=report['before'][n][-1]['cases'][case]['worst_load_drop_mv']:raise ValueError('no DC improvement')
            for phase in ('before','after'):
                for m in report[phase][n]:
                    z=m['cases'][case]
                    if m['disconnected_cells'] or abs(z['source_current_ma']-sum(z['loads_ma'].values()))>.001 or z['max_kcl_residual_a']>1e-7:raise ValueError('DC mesh balance or connectivity failed')

if __name__=='__main__':
    import tempfile,subprocess,sys,shutil
    cfg=json.loads((D/'power_intent.json').read_text());base=json.loads((D/'v5_candidate.json').read_text());c,r=run(base,cfg)
    with tempfile.TemporaryDirectory(prefix='power-trial-') as tmp:
        tmp=Path(tmp);shutil.copyfile(D/'audit.py',tmp/'audit.py');(tmp/'candidate.json').write_text(json.dumps(c,separators=(',',':')))
        subprocess.run([sys.executable,str(tmp/'audit.py')],check=True,timeout=120)
        a=json.loads((tmp/'audit.json').read_text());accept(base,c,r,a)
        r['status']='accepted_geometric_dc_candidate';r['geometry_gate']='passed';r['numerical_scope']='two pitches only; provisional sheet model; not a convergence certification'
        (tmp/'power_report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
        for f in ('candidate.json','audit.json','power_report.json'):shutil.copyfile(tmp/f,D/f)
    print(r['added_area_mm2'],r['polygon_count'])
    for n in r['before']:
        for s in r['before'][n][-1]['cases']:print(n,s,[h['cases'][s]['worst_load_drop_mv'] for h in r['before'][n]],[h['cases'][s]['worst_load_drop_mv'] for h in r['after'][n]])
