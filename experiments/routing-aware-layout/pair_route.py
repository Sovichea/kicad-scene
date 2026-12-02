"""Bounded joint USB pair corridor experiment. Geometry only; no SI/EMC claims.
Existing traces of the selected two-terminal pair are transactionally replaced.
All foreign copper, including V6.1 additive regions, is an obstacle.
"""
import argparse, copy, itertools, json, math, shutil, subprocess, sys, tempfile
from pathlib import Path
import numpy as np
from shapely.geometry import LineString, Point, box
from shapely.ops import unary_union
from power_shape import copper, BOARD, KEEP, RF
D=Path(__file__).resolve().parent

def clean(points):
    out=[]
    for v in points:
        p=tuple(map(float,v))
        if out and math.dist(out[-1],p)<1e-8:continue
        while len(out)>=2:
            a,b=out[-2:];u=(b[0]-a[0],b[1]-a[1]);v=(p[0]-b[0],p[1]-b[1])
            if abs(u[0]*v[1]-u[1]*v[0])>1e-8 or u[0]*v[0]+u[1]*v[1]<0:break
            out.pop()
        out.append(p)
    return out

def angles(q):
    h=[math.atan2(b[1]-a[1],b[0]-a[0]) for a,b in zip(q,q[1:])]
    return [abs(math.degrees(math.atan2(math.sin(b-a),math.cos(b-a)))) for a,b in zip(h,h[1:])]

def fan(a,b,ob,leading):
    dx=b[0]-a[0];dy=b[1]-a[1];sy=1 if dy>=0 else -1;d=min(abs(dx),abs(dy));out={}
    if dx< -1e-8:return []
    for frac in (1,.75,.5,.25,0):
        t=d*frac;vec=[(dx-t,0),(t,sy*t),(0,dy-sy*t)]
        for perm in itertools.permutations(vec):
            q=[a]
            for x,y in perm:q.append((q[-1][0]+x,q[-1][1]+y))
            q[-1]=b;q=clean(q)
            if len(q)<2:continue
            if leading and abs(q[1][1]-q[0][1])>1e-6:continue
            if not leading and abs(q[-1][1]-q[-2][1])>1e-6:continue
            ls=LineString(q)
            if not ob.intersects(ls):out[tuple(q)]=(ls.length+.08*(len(q)-2),q)
    return [q for _,q in sorted(out.values(),key=lambda v:(v[0],v[1]))[:6]]

def terminal(c,ref,pin,n):
    a=[p for f in c['parts'] if f['ref']==ref for p in f['world_pads'] if p['pin']==pin and p['net']==n and p['shape'] not in ('p','b','n')]
    if len(a)!=1:raise ValueError('ambiguous terminal '+ref+'.'+pin)
    return a[0]['x'],a[0]['y']

def pair_metrics(paths,w,gap,tolerance=.006):
    """Measure actual parallel overlap by centerline projections; not EM coupling."""
    a,b=paths;lengths=[LineString(p).length for p in paths];near=0.
    for s,e in zip(a,a[1:]):
        u=np.array(e)-s;L=np.linalg.norm(u)
        if L<1e-8:continue
        u=u/L;n=np.array([-u[1],u[0]])
        for f,g in zip(b,b[1:]):
            v=np.array(g)-f;M=np.linalg.norm(v)
            if M<1e-8 or abs(np.dot(u,v/M))<1-1e-8:continue
            dist=abs(np.dot(np.array(f)-s,n))-w
            if abs(dist-gap)>tolerance:continue
            x,y=sorted([np.dot(np.array(f)-s,u),np.dot(np.array(g)-s,u)])
            near+=max(0,min(L,y)-max(0,x))
    return dict(lengths_mm=lengths,skew_mm=abs(lengths[0]-lengths[1]),parallel_target_gap_overlap_mm=float(near),minimum_trace_edge_gap_mm=LineString(a).distance(LineString(b))-w,bends=sum(len(angles(p)) for p in paths),right_angle_bends=sum(v>45.001 for p in paths for v in angles(p)))

def old_path(base,n,source):
    ts=[t for t in base['traces'] if t['net']==n];edges={}
    for t in ts:
        a,b=tuple(t['a']),tuple(t['b']);edges.setdefault(a,[]).append(b);edges.setdefault(b,[]).append(a)
    ends=[k for k,v in edges.items() if len(v)==1]
    if len(ends)!=2 or any(len(v)>2 for v in edges.values()):raise ValueError('only unbranched pair supported')
    q=[min(ends,key=lambda p:math.dist(p,source))];used={q[0]}
    while True:
        nxt=[v for v in edges[q[-1]] if v not in used]
        if not nxt:break
        q.append(nxt[0]);used.add(q[-1])
    if len(used)!=len(edges):raise ValueError('disconnected pair')
    return q

def optimize(base,cfg):
    ns=[base['nets'].index(x['net']) for x in cfg['members']];w=cfg['width_mm'];gap=cfg['gap_mm'];sep=w+gap+cfg['gap_margin_mm'];layer=cfg['layer'];crop=box(*cfg['search_box_mm']);pts=[(terminal(base,*m['start'],n),terminal(base,*m['end'],n)) for m,n in zip(cfg['members'],ns)]
    if len(ns)!=2 or len(set(ns))!=2:raise ValueError('two distinct nets required')
    if layer!='F.Cu':raise ValueError('only front-layer experiment supported')
    if not BOARD.covers(crop.buffer(w/2)) or KEEP.intersects(crop.buffer(w/2)):raise ValueError('invalid search region')
    if not all(math.isfinite(v) and v>0 for v in (w,gap,sep,cfg['search_step_mm'],cfg['max_skew_mm_assumed'],cfg['minimum_segment_mm'])):raise ValueError('invalid geometry budget')
    if any(v['net'] in ns for v in base['vias']) or any(t['net'] in ns and t['layer']!=layer for t in base['traces']) or any(p['net'] in ns for p in base.get('power_polygons',[])):raise ValueError('existing via/branch/region unsupported')
    for n in ns:
        terms={(f['ref'],p['pin']) for f in base['parts'] for p in f['world_pads'] if p['net']==n and p['shape'] not in ('n','p','b')}
        m=cfg['members'][ns.index(n)]
        if terms!={tuple(m['start']),tuple(m['end'])}:raise ValueError('pair must have exactly declared terminals')
    before=pair_metrics([old_path(base,n,p[0]) for n,p in zip(ns,pts)],w,gap)
    c=copy.deepcopy(base);c['traces']=[t for t in c['traces'] if t['net'] not in ns];o,_,_=copper(c)
    obs={n:unary_union([g.buffer((.2 if k in RF else .15)+cfg['clearance_margin_mm']+w/2,quad_segs=32) for (k,l),gs in o.items() if l==layer and k!=n for g in gs if g.distance(crop)<1]) for n in ns}
    # The experiment enumerates a common +45-degree straight corridor, with
    # paired offsets and independently generated octilinear pin fanouts.
    x0,y0,x1,y1=cfg['corridor_start_box_mm'];step=cfg['search_step_mm'];best=None;tested=0;feasible=0
    for L in cfg['corridor_lengths_mm']:
        for x,y in itertools.product(np.arange(x0,x1+1e-8,step),np.arange(y0,y1+1e-8,step)):
            opts=[]
            for i,(n,(a,b)) in enumerate(zip(ns,pts)):
                sign=1 if i==0 else -1;s=(x-sign*sep/(2*2**.5),y+sign*sep/(2*2**.5));e=(s[0]+L/2**.5,s[1]+L/2**.5)
                if LineString([s,e]).intersects(obs[n]):break
                pp=fan(a,s,obs[n],True);qq=fan(e,b,obs[n],False);ls=[]
                for p,q in itertools.product(pp,qq):
                    z=clean(p+q);a0=angles(z)
                    if any(v>90.001 for v in a0) or any(math.dist(a,b)<cfg['minimum_segment_mm']-1e-8 for a,b in zip(z,z[1:])):continue
                    line=LineString(z)
                    if not line.is_simple or not crop.covers(line):continue
                    ls.append((z,line,sum(v>45.001 for v in a0),len(a0)))
                if not ls:break
                opts.append(ls)
            if len(opts)!=2:continue
            for (p,P,rp,bp),(q,Q,rq,bq) in itertools.product(*opts):
                tested+=1
                if P.distance(Q)<w+gap+1e-5:continue
                skew=abs(P.length-Q.length)
                if skew>cfg['max_skew_mm_assumed']:continue
                feasible+=1
                # Prefer less bending and less total length after meeting the
                # specified pair gap/skew. Avoid tuning to meaningless precision.
                score=(rp+rq,bp+bq,P.length+Q.length,skew)
                if best is None or score<best[0]:best=(score,[p,q],L)
        if best is not None:break
    if best is None:return base,dict(status='blocked_no_legal_pair',before=before,tested=tested,feasible=feasible)
    _,paths,L=best;paths=[[[round(x,6),round(y,6)] for x,y in p] for p in paths];after=pair_metrics(paths,w,gap)
    if after['minimum_trace_edge_gap_mm']<gap-1e-6 or after['skew_mm']>cfg['max_skew_mm_assumed'] or after['parallel_target_gap_overlap_mm']<=before['parallel_target_gap_overlap_mm']:raise ValueError('pair gate failed')
    for n,p in zip(ns,paths):
        c['traces'] += [dict(net=n,layer=layer,a=a,b=b,width=w) for a,b in zip(p,p[1:])]
    # No via additions, power region modifications or changes to other layers.
    c['pair_report']=dict(status='geometric_candidate',members=cfg['members'],before=before,after=after,common_corridor_mm=L,tested=tested,feasible=feasible,paths=paths,limitations=['Single same-layer corridor family, two-terminal pair only. No paired-via routing yet.','Length and gap are geometric measurements; no impedance, timing or EMC claim.','Skew budget is provisional agent intent, not USB compliance.'])
    return c,c['pair_report']

def accept(base,c,a):
    for key in ('parts','vias','power_polygons','plane_fills'):
        if base[key]!=c[key]:raise ValueError('protected geometry changed '+key)
    s=a['summary'];g=s['ground']
    if s['non_ground_geometric_links_connected']!=s['non_ground_geometric_links_required'] or g['attached']!=g['terminals'] or g['model_connected_groups']!=1:raise ValueError('connectivity regression')
    for key in ('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs','movable_courtyard_overlaps'):
        if s[key]:raise ValueError('geometry regression '+key)

def main():
    p=argparse.ArgumentParser();p.add_argument('--baseline',type=Path,default=D/'v61_candidate.json');p.add_argument('--intent',type=Path,default=D/'pair_intent.json');args=p.parse_args();base=json.loads(args.baseline.read_text());cfg=json.loads(args.intent.read_text());c,r=optimize(base,cfg)
    if r['status'].startswith('blocked'):
        print(json.dumps(r,indent=2));return 2
    ns={base['nets'].index(x['net']) for x in cfg['members']}
    if [t for t in c['traces'] if t['net'] not in ns]!=[t for t in base['traces'] if t['net'] not in ns]:raise ValueError('foreign tracks changed')
    with tempfile.TemporaryDirectory() as tmp:
        tmp=Path(tmp);shutil.copyfile(D/'audit.py',tmp/'audit.py');(tmp/'candidate.json').write_text(json.dumps(c,separators=(',',':')))
        subprocess.run([sys.executable,str(tmp/'audit.py')],check=True,timeout=120);a=json.loads((tmp/'audit.json').read_text());accept(base,c,a);r['status']='accepted_geometric_candidate';r['geometry_gate']='passed';(tmp/'candidate.json').write_text(json.dumps(c,separators=(',',':')));(tmp/'pair_report.json').write_text(json.dumps(r,indent=2,allow_nan=False))
        for f in ('candidate.json','audit.json','pair_report.json'):shutil.copyfile(tmp/f,D/f)
    print(json.dumps(r,indent=2));return 0
if __name__=='__main__':raise SystemExit(main())
