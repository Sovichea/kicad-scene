"""Optimize the USB-C connector common trunk, retaining the duplicate-pin branches.
CT200h explicit trunk intent; no generalized branched-net routing claim.
"""
import copy,itertools,json,math,sys,tempfile,subprocess,shutil
from pathlib import Path
from shapely.geometry import box,LineString
from shapely.ops import unary_union
from shapely.prepared import prep
from pair_transition import options
from pair_route import clean,angles,pair_metrics,terminal,accept
from power_shape import copper,RF
D=Path(__file__).resolve().parent

def run(base,cfg):
    ns=[base['nets'].index(m['net']) for m in cfg['members']];w=cfg['width_mm'];gap=cfg['gap_mm'];sep=w+gap+.004;crop=box(*cfg['search_box_mm']);c=copy.deepcopy(base);old=[];ends=[]
    for n,m in zip(ns,cfg['members']):
        a=terminal(base,*m['start'],n);b=tuple(m['junction']);oldpts=m['old_trunk'];ts=[t for t in base['traces'] if t['net']==n];remove=[]
        for u,v in zip(oldpts,oldpts[1:]):
            matches=[t for t in ts if t['layer']=='F.Cu' and {tuple(t['a']),tuple(t['b'])}=={tuple(u),tuple(v)} and abs(t['width']-w)<1e-9]
            if len(matches)!=1:raise ValueError('trunk mismatch')
            remove+=matches
        c['traces']=[t for t in c['traces'] if t not in remove];old.append(oldpts);ends.append((a,b))
    before=pair_metrics(old,w,gap);cu,_,_=copper(c)
    obs={n:prep(unary_union([g.buffer((.2 if k in RF else .15)+w/2+.004) for (k,l),gs in cu.items() if l=='F.Cu' and k!=n for g in gs if g.distance(crop)<1])) for n in ns}
    best=None;tested=0;feasible=0
    for x,y,L in itertools.product(cfg['center_x_mm'],cfg['start_y_mm'],cfg['lengths_mm']):
        pp=[]
        for j,(a,b) in enumerate(ends):
            sign=1 if j==0 else -1;s=(x+sign*sep/2,y);e=(s[0],y+L);o=obs[ns[j]];out=[]
            if not crop.covers(LineString([s,e])) or o.intersects(LineString([s,e])):break
            for u,v in itertools.product(options(a,s,o),options(e,b,o)):
                p=clean(list(u[1])+list(v[1]));l=LineString(p)
                if not l.is_simple or not crop.covers(l) or any(t>90.001 for t in angles(p)) or o.intersects(l):continue
                out.append((p,l))
            if not out:break
            pp.append(out)
        if len(pp)!=2:continue
        for (p,P),(q,Q) in itertools.product(*pp):
            tested+=1
            if P.distance(Q)<sep-1e-8:continue
            m=pair_metrics([p,q],w,gap,tolerance=.009)
            if m['parallel_target_gap_overlap_mm']<cfg['min_parallel_mm'] or m['skew_mm']>cfg['max_skew_mm_assumed'] or m['right_angle_bends']>cfg['max_right_angle_bends']:continue
            feasible+=1;score=(-m['parallel_target_gap_overlap_mm'],m['right_angle_bends'],m['bends'],sum(m['lengths_mm']),m['skew_mm'])
            if best is None or score<best[0]:best=(score,[p,q],m)
    if best is None:return base,dict(status='blocked_no_legal_common_trunk',tested=tested,feasible=feasible,before=before)
    _,paths,after=best
    for n,p in zip(ns,paths):
        retained=unary_union([LineString([t['a'],t['b']]) for t in c['traces'] if t['net']==n and t['layer']=='F.Cu'])
        for a,b in zip(p,p[1:]):
            line=LineString([a,b]).difference(retained)
            for q in ([line] if line.geom_type=='LineString' else getattr(line,'geoms',[])):
                if q.geom_type=='LineString' and q.length>1e-8:
                    c['traces'] += [dict(net=n,layer='F.Cu',a=list(u),b=list(v),width=w) for u,v in zip(q.coords,list(q.coords)[1:])] 
    report=dict(status='geometric_candidate',before=before,after=after,tested=tested,feasible=feasible,paths=paths,scope='Only common connector trunk changed; duplicate-pin branches retained.')
    return c,report

if __name__=='__main__':
    b=json.loads((D/'v7_candidate.json').read_text());cfg=json.loads((D/'connector_intent.json').read_text());c,r=run(b,cfg);print(json.dumps(r,indent=2),flush=True)
    if r['status']!='geometric_candidate':raise SystemExit(2)
    ns={b['nets'].index(m['net']) for m in cfg['members']}
    if [t for t in b['traces'] if t['net'] not in ns]!=[t for t in c['traces'] if t['net'] not in ns]:raise ValueError('foreign geometry changed')
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);shutil.copyfile(D/'audit.py',d/'audit.py');(d/'candidate.json').write_text(json.dumps(c,separators=(',',':')));subprocess.run([sys.executable,str(d/'audit.py')],check=True,timeout=120,stdout=subprocess.DEVNULL);a=json.loads((d/'audit.json').read_text());accept(b,c,a)
    r['status']='accepted_geometric_candidate';c['connector_pair_report']=r;(D/'candidate.json').write_text(json.dumps(c,separators=(',',':')));(D/'audit.json').write_text(json.dumps(a,indent=2));(D/'connector_report.json').write_text(json.dumps(r,indent=2));print('accepted',flush=True)
