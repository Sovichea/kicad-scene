"""Bounded paired via-bank and common B.Cu corridor search. Geometry only."""
import copy,itertools,json,math,shutil,subprocess,sys,tempfile
from pathlib import Path
from shapely.geometry import Point,LineString,box
from shapely.ops import unary_union
from shapely.prepared import prep
from pair_route import clean,angles,terminal,pair_metrics
from power_shape import copper,RF,BOARD,KEEP
from fill_planes import fill
D=Path(__file__).resolve().parent

def options(a,b,obs):
    dx,dy=b[0]-a[0],b[1]-a[1];sx=1 if dx>=0 else -1;sy=1 if dy>=0 else -1;d=min(abs(dx),abs(dy));out={}
    for f in (1,.5,0):
        t=d*f
        for steps in itertools.permutations(((dx-sx*t,0),(sx*t,sy*t),(0,dy-sy*t))):
            p=[a]
            for x,y in steps:p.append((p[-1][0]+x,p[-1][1]+y))
            p[-1]=b;p=tuple(clean(p))
            if len(p)<2 or p in out or any(v>90.001 for v in angles(p)) or min(math.dist(x,y) for x,y in zip(p,p[1:]))<.075:continue
            line=LineString(p)
            if not obs.intersects(line):out[p]=(line.length+.12*len(angles(p)),p,line)
    return sorted(out.values(),key=lambda x:x[0])[:3]

def search(base,cfg):
    w=cfg['width_mm'];gap=cfg['gap_mm'];margin=.004;sep=w+gap+margin;vd=cfg['via_diameter_mm'];dr=cfg['via_drill_mm'];vg=cfg['via_gap_mm_assumed'];ns=[base['nets'].index(m['net']) for m in cfg['members']]
    if len(ns)!=2 or len(set(ns))!=2 or not all(math.isfinite(x) and x>0 for x in (w,gap,vd,dr,vg)) or vd<=dr:raise ValueError('invalid intent')
    for n,m in zip(ns,cfg['members']):
        terms={(f['ref'],p['pin']) for f in base['parts'] for p in f['world_pads'] if p['net']==n and p['shape'] not in ('n','p','b')}
        if terms!={tuple(m['start']),tuple(m['end'])}:raise ValueError('exactly two declared terminals required')
    if any(p['net'] in ns for p in base.get('power_polygons',[])):raise ValueError('pair polygon unsupported')
    pts=[(terminal(base,*m['start'],n),terminal(base,*m['end'],n)) for n,m in zip(ns,cfg['members'])]
    if cfg.get('lane_signs') not in ([1,-1],[-1,1]):raise ValueError('invalid lane order')
    c=copy.deepcopy(base);c['traces']=[t for t in c['traces'] if t['net'] not in ns];c['vias']=[v for v in c['vias'] if v['net'] not in ns];cu,_,_=copper(c);crop=box(*cfg['search_box_mm']);obs={};vobs={};holes=[]
    if not BOARD.covers(crop.buffer(vd/2)) or KEEP.intersects(crop.buffer(vd/2)):raise ValueError('invalid crop')
    for f in c['parts']:
        for p in f['world_pads']:
            if p['drill']:holes.append(Point(p['x'],p['y']).buffer(p['drill']/2+dr/2+.25+margin))
    for v in c['vias']:holes.append(Point(*v['at']).buffer(v['drill']/2+dr/2+.25+margin))
    h=prep(unary_union(holes))
    for n in ns:
        for l in ('F.Cu','B.Cu'):
            obs[n,l]=prep(unary_union([g.buffer((.2 if k in RF else .15)+w/2+margin) for (k,ll),gs in cu.items() if ll==l and k!=n for g in gs if g.distance(crop)<1]))
        vobs[n]=prep(unary_union([g.buffer((.2 if k in RF else .15)+vd/2+margin) for (k,ll),gs in cu.items() if k!=n for g in gs if g.distance(crop)<1]))
    def bank(i):
        xmin,ymin,xmax,ymax=cfg['via_bank_boxes_mm'][i];step=cfg['via_step_mm'];out=[];cache={}
        def get(j,p):
            k=(j,p)
            if k not in cache:
                q=Point(*p);a=pts[j][i];cache[k]=[] if not crop.covers(q) or math.dist(a,p)>cfg['max_fanout_distance_mm'] or vobs[ns[j]].intersects(q) or h.intersects(q) else options(a,p,obs[ns[j],'F.Cu'])
            return cache[k]
        for xi in range(round((xmax-xmin)/step)+1):
            x=round(xmin+xi*step,5)
            for yi in range(round((ymax-ymin)/step)+1):
                y=round(ymin+yi*step,5)
                for dist,stagger in itertools.product(cfg['via_center_spacings_mm'],cfg['bank_x_staggers_mm'][i]):
                    p=(round(x+stagger,5),round(y+dist/2,5));q=(x,round(y-dist/2,5))
                    if not(ymin<=q[1]<=ymax and ymin<=p[1]<=ymax and xmin<=p[0]<=xmax) or math.dist(p,q)<vd+vg-1e-8:continue
                    for A,B in itertools.product(get(0,p),get(1,q)):
                        if A[2].distance(B[2])<sep or A[2].distance(Point(*q))<w/2+vd/2+gap+margin or B[2].distance(Point(*p))<w/2+vd/2+gap+margin:continue
                        out.append((A[0]+B[0],(p,q),(A[1],B[1]),(A[2],B[2])))
        print("bank",i,"valid sites", [sum(j==k and bool(opts) for (j,p),opts in cache.items()) for k in (0,1)],flush=True)
        unique={}
        for r in sorted(out,key=lambda r:r[0]):unique.setdefault(r[1],r)
        return list(unique.values())[:cfg['bank_candidate_limit']]
    banks=[bank(i) for i in (0,1)];print('via banks',list(map(len,banks)),flush=True)
    if not all(banks):return base,dict(status='blocked_via_bank',bank_counts=list(map(len,banks)))
    best=None;tested=0;feasible=0;iterations=0
    for left,right in itertools.product(*banks):
        a,b=left[1],right[1];x0=max(p[0] for p in a);x1=min(p[0] for p in b)
        if x1-x0<1. or any(math.dist(x,y)<vd+gap+margin for x in a for y in b):continue
        if any(not crop.covers(line) for line in (*left[3],*right[3])):continue
        if any(left[3][i].distance(right[3][1-i])<sep or left[3][i].distance(Point(*b[1-i]))<w/2+vd/2+gap+margin or right[3][i].distance(Point(*a[1-i]))<w/2+vd/2+gap+margin for i in (0,1)):continue
        for y in sorted({round((a[0][1]+a[1][1])/2+d,5) for d in (-.6,-.3,0,.3,.6)}|{round((b[0][1]+b[1][1])/2+d,5) for d in (-.3,0,.3)}):
            for dx0,dx1 in itertools.product((.3,.6,.9),repeat=2):
                iterations+=1
                if x1-x0-dx0-dx1<cfg['min_parallel_mm']:continue
                choices=[]
                for j,sign in enumerate(cfg['lane_signs']):
                    s=(x0+dx0,y+sign*sep/2);e=(x1-dx1,y+sign*sep/2);n=ns[j];out=[]
                    if obs[n,'B.Cu'].intersects(LineString([s,e])):break
                    for u,v in itertools.product(options(a[j],s,obs[n,'B.Cu']),options(e,b[j],obs[n,'B.Cu'])):
                        p=clean(list(u[1])+list(v[1]));l=LineString(p)
                        if not crop.covers(l) or not l.is_simple or any(t>90.001 for t in angles(p)) or obs[n,'B.Cu'].intersects(l):continue
                        if any(l.distance(Point(*z))<w/2+vd/2+gap+margin for z in (a[1-j],b[1-j])):continue
                        out.append((p,l))
                    if not out:break
                    choices.append(out)
                if len(choices)!=2:continue
                for (p,P),(q,Q) in itertools.product(*choices):
                    tested+=1
                    if P.distance(Q)<sep-1e-7:continue
                    lengths=[left[3][j].length+right[3][j].length+v.length for j,v in enumerate((P,Q))];skew=abs(lengths[0]-lengths[1])
                    if skew>cfg['max_skew_mm_assumed']:continue
                    m=pair_metrics([p,q],w,gap,tolerance=.009)
                    if m['parallel_target_gap_overlap_mm']<cfg['min_parallel_mm']-1e-8:continue
                    feasible+=1;score=(sum(lengths)+.18*sum(len(angles(z)) for z in [*left[2],*right[2],p,q])-.35*m['parallel_target_gap_overlap_mm'],skew)
                    if best is None or score<best[0]:best=(score,left,right,[p,q],lengths,m)
        if best is not None and tested>=cfg['max_pair_trials']:break
        if iterations>=cfg['max_corridors']:break
    if best is None:return base,dict(status='blocked_no_legal_transition',bank_counts=list(map(len,banks)),tested=tested,feasible=feasible,iterations=iterations)
    _,left,right,paths,lengths,m=best
    def emit(n,l,p):c['traces'].extend(dict(net=n,layer=l,a=list(a),b=list(b),width=w) for a,b in zip(p,p[1:]))
    for j,n in enumerate(ns):
        emit(n,'F.Cu',left[2][j]);emit(n,'B.Cu',paths[j]);emit(n,'F.Cu',right[2][j])
        for bank in (left,right):c['vias'].append(dict(net=n,at=list(bank[1][j]),diameter=vd,drill=dr))
    f,pr=fill(c);c['plane_fills']=f;c['plane_report']=pr
    r=dict(status='geometric_candidate',members=cfg['members'],bank_counts=list(map(len,banks)),tested=tested,feasible=feasible,iterations=iterations,lengths_mm=lengths,skew_mm=abs(lengths[0]-lengths[1]),bottom_metrics=m,via_pairs=[[list(p) for p in bank[1]] for bank in (left,right)],via_edge_gaps_mm=[math.dist(*bank[1])-vd for bank in (left,right)],scope='Same-layer common corridor between paired through-via banks; no impedance, delay or EMC assessment.')
    return c,r

def accept(base,c,r):
    ns={base['nets'].index(m['net']) for m in r['members']}
    for k in ('parts','power_polygons'):
        if base[k]!=c[k]:raise ValueError('protected '+k)
    for k in ('traces','vias'):
        if [x for x in base[k] if x['net'] not in ns]!=[x for x in c[k] if x['net'] not in ns]:raise ValueError('protected '+k)
    if any(x['components']!=1 for x in c['plane_report']['layers'].values()):raise ValueError('plane connectivity regression')
    with tempfile.TemporaryDirectory() as d:
        d=Path(d);shutil.copyfile(D/'audit.py',d/'audit.py');(d/'candidate.json').write_text(json.dumps(c,separators=(',',':')));subprocess.run([sys.executable,str(d/'audit.py')],check=True,timeout=120,stdout=subprocess.DEVNULL);a=json.loads((d/'audit.json').read_text())
    s=a['summary'];g=s['ground']
    if s['non_ground_geometric_links_connected']!=s['non_ground_geometric_links_required'] or g['attached']!=g['terminals'] or g['model_connected_groups']!=1:raise ValueError('connectivity regression')
    for k in ('new_copper_clearance_pairs','new_copper_overlap_pairs','hole_clearance_pairs','edge_or_keepout_pairs','movable_courtyard_overlaps'):
        if s[k]:raise ValueError(k+' '+str(s[k]))
    return a
if __name__=='__main__':
    base=json.loads((D/'v7_candidate.json').read_text());cfg=json.loads((D/'transition_intent.json').read_text());c,r=search(base,cfg);print(json.dumps(r,indent=2),flush=True)
    if r['status']!='geometric_candidate':raise SystemExit(2)
    a=accept(base,c,r);r['status']='accepted_geometric_candidate';c['transition_report']=r;(D/'candidate.json').write_text(json.dumps(c,separators=(',',':')));(D/'audit.json').write_text(json.dumps(a,indent=2));(D/'transition_report.json').write_text(json.dumps(r,indent=2));print('accepted',flush=True)
