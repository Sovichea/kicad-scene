"""Local routing-aware placement on conservative extracted pad geometry.
Experimental, not a native PCB writer or EMC verification tool.
"""
import argparse, copy, ctypes, itertools, json, math, random
import numpy as np
from shapely import intersects_xy
from pathlib import Path
from shapely.geometry import Point, box, LineString

D = Path(__file__).resolve().parent
RF = {4,5,6,15,16,40,41,42,43,54,55}

def pose(p,x,y,k):
    if p['fixed']: raise ValueError('fixed footprint')
    def rot(a,b): return [(a,b),(b,-a),(-a,-b),(-b,a)][k%4]
    q=copy.deepcopy(p);q['origin']=[x,y];q['turn']=k
    b=p['box'];c=[rot(a,d) for a in (b[0],b[2]) for d in (b[1],b[3])]
    q['world_box']=[x+min(a for a,b in c),y+min(b for a,b in c),x+max(a for a,b in c),y+max(b for a,b in c)]
    q['world_pads']=[]
    for a in p['pads']:
        u,v=rot(a['x'],a['y']);w,h=a['w'],a['h']
        if k%2:w,h=h,w
        q['world_pads'].append({**a,'x':round(x+u,4),'y':round(y+v,4),'w':w,'h':h})
    return q

def pin(p,n):return next(a for a in p['world_pads'] if a['pin']==str(n) and a['shape'] not in ('p','n','b'))
def xy(p):return (p['x'],p['y'])
def aligned(p,n,target,x,y,k,axis=0):
    a=pin(pose(p,x,y,k),n);c=[x,y];c[axis]+=xy(target)[axis]-xy(a)[axis]
    return pose(p,round(c[0],4),round(c[1],4),k)
def shape(p):
    x,y=xy(p);w,h=p['w'],p['h']
    return Point(x,y).buffer(w/2) if p['shape'] in ('c','n') else box(x-w/2,y-h/2,x+w/2,y+h/2)
def clearance(a,b):return .2 if a in RF or b in RF else .15

def paths(a,b):
    """Enumerate straight, octilinear and two orthogonal bend paths."""
    x,y=a;u,v=b;dx=u-x;dy=v-y;sx=1 if dx>=0 else -1;sy=1 if dy>=0 else -1;d=min(abs(dx),abs(dy))
    if abs(dx)<1e-9 or abs(dy)<1e-9 or abs(abs(dx)-abs(dy))<1e-9:yield [a,b]
    for m in ((x+sx*d,y+sy*d),(u-sx*d,v-sy*d),(u,y),(x,v)):
        if m!=a and m!=b:yield [a,m,b]
    for frac in (.25,.5,.75):
        yield [a,(x,y+dy*frac),(u,y+dy*frac),b]
        yield [a,(x+dx*frac,y),(x+dx*frac,v),b]

def grid_path(a,b,obstacles):
    # Bounded local A* fallback, identical heading-aware kernel to full-board routing.
    x0,y0=56.,74.;step=.05;W,H=301,341;N=W*H
    blocked=np.zeros((3,H,W),np.uint8);via=np.zeros((H,W),np.uint8)
    for g in obstacles:
        l,t,r,bottom=g.bounds;i=max(0,math.floor((l-x0)/step));j=max(0,math.floor((t-y0)/step));k=min(W-1,math.ceil((r-x0)/step));m=min(H-1,math.ceil((bottom-y0)/step))
        if k>=i and m>=j:blocked[0,j:m+1,i:k+1]|=intersects_xy(g,x0+step*np.arange(i,k+1)[None,:],y0+step*np.arange(j,m+1)[:,None])
    def idx(p):return round((p[0]-x0)/step),round((p[1]-y0)/step)
    sx,sy=idx(a);tx,ty=idx(b)
    if not (0<=sx<W and 0<=tx<W and 0<=sy<H and 0<=ty<H):return None
    f=ctypes.CDLL(str(D/'router.so')).route;u=np.ctypeslib.ndpointer(dtype=np.uint8,flags='C_CONTIGUOUS');v=np.ctypeslib.ndpointer(dtype=np.int32,flags='C_CONTIGUOUS');f.argtypes=[u,u]+[ctypes.c_int]*9+[v,ctypes.c_int];f.restype=ctypes.c_int
    buf=np.zeros(16000,np.int32);count=f(blocked,via,W,H,sx,sy,0,tx,ty,0,0,buf,len(buf))
    if count<2:return None
    return [(round(x0+int(q)%N%W*step,4),round(y0+int(q)%N//W*step,4)) for q in buf[:count]]

def trial(parts):
    obs=[(a['net'],shape(a),a['drill']) for p in parts.values() for a in p['world_pads'] if a['shape'] not in ('p','b') and 55<a['x']<72 and 73<a['y']<92]
    wires=[];vias=[];fail=[];length=0.;alignment=0.;routes=[]
    def route(n,a,b,w):
        if a==b:return 0.
        candidates=[]
        for path in paths(a,b):
            line=LineString(path);g=line.buffer(w/2)
            if any(g.distance(o)<clearance(n,k)+.008 for k,o,_ in obs if n!=k):continue
            if any(g.distance(o)<clearance(n,k)+.008 for k,o in wires if n!=k):continue
            candidates.append((line.length+.1*(len(path)-2),line.length,g,path))
        if not candidates:
            forbidden=[o.buffer(clearance(n,k)+w/2+.02) for k,o,_ in obs if k!=n]+[o.buffer(clearance(n,k)+w/2+.02) for k,o in wires if k!=n]
            p=grid_path(a,b,forbidden)
            if p is None:return None
            line=LineString(p);g=line.buffer(w/2)
            if any(g.distance(o)<clearance(n,k)+.008 for k,o,_ in obs if n!=k) or any(g.distance(o)<clearance(n,k)+.008 for k,o in wires if n!=k):return None
            candidates.append((line.length,line.length,g,p))
        _,l,g,path=min(candidates,key=lambda c:c[0]);wires.append((n,g));routes.append(dict(net=n,points=path,width=w));return l
    req=[(5,'U8',8,'C21',1),(5,'C21',1,'Y1',1),(6,'U8',10,'C22',1),(6,'C22',1,'Y1',3),(1,'U8',9,'C26',1),(3,'U8',17,'R13',1)]
    for n,r,p,s,q in req:
        a,b=pin(parts[r],p),pin(parts[s],q)
        if a['net']!=n or b['net']!=n:raise ValueError('unexpected net')
        alignment+=min(abs(a['x']-b['x']),abs(a['y']-b['y']))
        l=route(n,xy(a),xy(b),.2 if n in RF else .13)
        if l is None:fail.append(f'{r}.{p}-{s}.{q}')
        else:
            length+=l;routes[-1]['terminals']=[[r,str(p)],[s,str(q)]]
    for r,p in [('U8',6),('U8',7),('C26',2),('C21',2),('C22',2)]:
        a=pin(parts[r],p);n=a['net'];x,y=xy(a);opts=[]
        for i,j in itertools.product(range(-7,8),range(-9,10)):
            v=(round(x+i*.2,4),round(y+j*.2,4));d=math.dist(v,(x,y))
            if not .45<=d<=1.8:continue
            opts.append((d,v))
        for _,v in sorted(opts):
            g=Point(*v).buffer(.225)
            if any(g.distance(o)<(.045 if n==k else clearance(n,k))+.009 for k,o,_ in obs):continue
            if any(dr and Point(*v).distance(o.centroid)<dr/2+.36 for _,o,dr in obs):continue
            if any(g.distance(o)<clearance(n,k)+.009 for k,o in wires if k!=n):continue
            if any(math.dist(v,e['at'])<.45+(clearance(n,e['net']) if n!=e['net'] else 0)+.009 for e in vias):continue
            l=route(n,(x,y),v,.13)
            if l is not None:
                vias.append(dict(ref=r,pin=str(p),net=n,at=list(v),length_mm=round(l,4)));wires.append((n,g));routes[-1]['escape']=[r,str(p)];break
        else:fail.append(f'{r}.{p}-escape')
    return dict(failures=fail,escape_sites=vias,routes=routes,local_route_length_mm=round(length,4),alignment_error_mm=round(alignment,4),score=[len(fail),round(length+sum(e['length_mm'] for e in vias)+2*alignment,4)])

def simplify(points):
    out=[]
    for pt in points:
        p=list(pt)
        if out and p==out[-1]:continue
        while len(out)>=2:
            a,b=out[-2:];u=(b[0]-a[0],b[1]-a[1]);v=(p[0]-b[0],p[1]-b[1])
            if abs(u[0]*v[1]-u[1]*v[0])>1e-8 or u[0]*v[0]+u[1]*v[1]<0:break
            out.pop()
        out.append(p)
    return out

def load_fixture(path):
    def nums(s):return [float(x) for x in s.split(',')] if s else []
    def pads(s):
        out=[]
        for row in s.split(';') if s else []:
            pin,x,y,w,h,n,dr,sh=row.split(',');out.append(dict(pin=pin,x=float(x),y=float(y),w=float(w),h=float(h),net=int(n),drill=float(dr),shape=sh))
        return out
    parts=[]
    for row in path.read_text().splitlines():
        ref,b,c,k,lb,lp,wp=row.split('|');parts.append(dict(ref=ref,fixed=not bool(c),world_box=nums(b),origin=nums(c),turn=int(k or 0),box=nums(lb),pads=pads(lp),world_pads=pads(wp)))
    return dict(parts=parts,scope='local crop only; not full-board input')

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--fixture',type=Path);args=ap.parse_args()
    base=load_fixture(args.fixture) if args.fixture else json.loads((D/'baseline_candidate.json').read_text());parts={p['ref']:p for p in base['parts']};initial=trial(parts);print('baseline',initial,flush=True)
    moves={'Y1':[(63,75,0),(63,75.5,0),(62.6,75.5,0),(62.6,77.1,0),(62,78.1,0)],'C21':[(63.98,79.2,1),(63.98,79.7,1),(63.98,80.2,1),(64.3,79.5,1),(65.1,79.5,0)],'C22':[(61.4,79.6,1),(61.4,80.3,1),(61.6,81.4,1)],'C26':[(62.5,78.4,2),(62.6,78.8,2),(62.8,79.1,2),(63,78.3,2),(63,80.6,2),(63.3,80.95,0)]}
    other=[box(*p['world_box']) for r,p in parts.items() if r not in moves];choices={r:[pose(parts[r],*v) for v in seq] for r,seq in moves.items()};best=(initial['score'],parts,initial);count=0
    choices['C21'] += [aligned(parts['C21'],1,pin(parts['U8'],8),64,yy,1) for yy in (79.2,79.7,80.2)]
    choices['C21'] = list({(tuple(p['origin']),p['turn']):p for p in choices['C21']}.values())
    combos=list(itertools.product(*choices.values()));random.Random(2).shuffle(combos)
    for combo in combos:
        b=[box(*p['world_box']) for p in combo]
        if any(not box(54.25,50.25,106.75,94.75).covers(g) or any(g.distance(h)<.08-1e-8 for h in other) for g in b) or any(g.distance(h)<.08-1e-8 for g,h in itertools.combinations(b,2)):continue
        cand={**parts,**{p['ref']:p for p in combo}};result=trial(cand);count+=1
        if result['score']<best[0]:best=(result['score'],cand,result);print('improved',count,result['score'],result['failures'],flush=True)
        if count>=30:break
    _,chosen,after=best
    for result in (initial,after):
        for route in result['routes']:route['points']=simplify(route['points'])
    report=dict(baseline=initial,selected=after,tested=count,changed={r:dict(old=parts[r]['origin'],new=chosen[r]['origin'],turn=chosen[r]['turn']) for r in moves if parts[r]['origin']!=chosen[r]['origin'] or parts[r]['turn']!=chosen[r]['turn']},limits='Local conservative trial only; full-board routing and audit required.')
    (D/('fixture_placement.json' if args.fixture else 'placement.json')).write_text(json.dumps(list(chosen.values()),indent=2));(D/('fixture_report.json' if args.fixture else 'escape_report.json')).write_text(json.dumps(report,indent=2));print(json.dumps(report,indent=2),flush=True)
if __name__=='__main__':main()
