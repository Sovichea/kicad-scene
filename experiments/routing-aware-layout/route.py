import json,math,time
from pathlib import Path
import numpy as np
from scipy.ndimage import distance_transform_edt
from layer_policy import LayerPolicy, bind_router, endpoint_layers
D=Path(__file__).parent
parts=json.loads((D/'placement.json').read_text());nets=json.loads((D/'nets.json').read_text())
S=.05; X0=54;Y0=50;W=1061;H=901;N=W*H; CLEAR=.15; VR=.225; DR=.2
obstacles=[];drills=[];pad_records=[];traces=[];vias=[];failures=[];attempts=[];start=time.time();mask={};holes=np.zeros((H,W),bool);allpads=np.zeros((3,H,W),bool)
def idx(x,y):return round((x-X0)/S),round((y-Y0)/S)
def mm(x,y):return [round(X0+x*S,4),round(Y0+y*S,4)]
def m(net):return mask.setdefault(net,np.zeros((3,H,W),bool))
def raster(a,kind,params,extra=0):
    if kind=='rect':
        x,y,w,h=params;minx=x-w/2-extra;maxx=x+w/2+extra;miny=y-h/2-extra;maxy=y+h/2+extra
    elif kind=='circle':
        x,y,r=params;r+=extra;minx=x-r;maxx=x+r;miny=y-r;maxy=y+r
    else:
        x,y,u,v,r=params;r+=extra;minx=min(x,u)-r;maxx=max(x,u)+r;miny=min(y,v)-r;maxy=max(y,v)+r
    i0=max(0,math.floor((minx-X0)/S));i1=min(W-1,math.ceil((maxx-X0)/S));j0=max(0,math.floor((miny-Y0)/S));j1=min(H-1,math.ceil((maxy-Y0)/S))
    if i0>i1 or j0>j1:return
    xx=X0+S*np.arange(i0,i1+1)[None,:];yy=Y0+S*np.arange(j0,j1+1)[:,None]
    if kind=='rect':inside=np.maximum(abs(xx-x)-w/2,0)**2+np.maximum(abs(yy-y)-h/2,0)**2<=(extra+1e-8)**2
    elif kind=='circle':inside=(xx-x)**2+(yy-y)**2<=(r+1e-8)**2
    else:
        t=np.clip(((xx-x)*(u-x)+(yy-y)*(v-y))/max((u-x)**2+(v-y)**2,1e-12),0,1);inside=(xx-x-t*(u-x))**2+(yy-y-t*(v-y))**2<=(r+1e-8)**2
    a[j0:j1+1,i0:i1+1]|=inside
for part in parts:
    for p in part['world_pads']:
        p={**p,'ref':part['ref']};pad_records.append(p)
        if p['shape']=='p':continue
        x,y,w,h,n,dr=p['x'],p['y'],p['w'],p['h'],p['net'],p['drill'];ls=[0,1,2] if dr else [1] if p['shape']=='b' else [0];kind='circle' if p['shape'] in ('c','n') else 'rect';params=(x,y,w/2) if kind=='circle' else (x,y,w,h)
        if dr:raster(holes,'circle',(x,y,dr/2),.025);drills.append((x,y,dr/2))
        for l in ls:raster(m(n)[l],kind,params,.012);raster(allpads[l],kind,params,.012);obstacles.append((n,l,kind,params,True))
base=np.zeros((H,W),bool);base[:3,:]=True;base[-3:,:]=True;base[:,:3]=True;base[:,-3:]=True
for part in parts:
    if part['ref'] in ('H1','H2'):
        x,y=part['origin'];raster(base,'circle',(x,y,3.2))
raster(base,'rect',(90.05,97.65,13.2,5.4))
policy=LayerPolicy.load(D/'layer_policy.json');fun=bind_router(D/'router.so',policy)
buf=np.zeros(20000,np.int32);RF={4,5,6,15,16,40,41,42,43,54,55}; HOT={7,37,45,50,51,52,53}; USB={13,14,27,28,35,36}; CRITICAL=RF|USB|{21,22,51,52,53}; INNER_ALLOWED={1,8,9,10,11,12,17,18,19,20,24,25,26,30,31,32,33,34,38,48,49}
def stamp_segment(n,l,a,b,w):
    if a==b:return
    traces.append(dict(net=n,layer=['F.Cu','B.Cu','In2.Cu'][l],a=a,b=b,width=w));raster(m(n)[l],'seg',(*a,*b,w/2),.02);obstacles.append((n,l,'seg',(*a,*b,w/2),False))
def stamp_via(n,p):
    if any(v['net']==n and v['at']==p for v in vias):return
    vias.append(dict(net=n,at=p,diameter=2*VR,drill=DR));raster(holes,'circle',(*p,DR/2),.02);drills.append((*p,DR/2))
    for l in (0,1,2):raster(m(n)[l],'circle',(*p,VR),.02);obstacles.append((n,l,'circle',(*p,VR),False))
pd=distance_transform_edt(~allpads.any(axis=0))*S
def masks(n,w):
    blocked=np.stack([base.copy(),base.copy(),base.copy()]);v=base.copy()
    # Exact geometric expansions on the sample grid, symmetric RF clearance.
    for k,l,kind,params,is_pad in obstacles:
        clear=.2 if n in RF or k in RF else CLEAR
        if k!=n:
            raster(blocked[l],kind,params,clear+w/2+.012)
            raster(v,kind,params,clear+VR+.008)
        elif is_pad:raster(v,kind,params,VR+.045)
    for x,y,r in drills:raster(v,'circle',(x,y,r),DR/2+.25+.006)
    # Keep In2 reference copper beneath critical B.Cu tracks. This is a geometric
    # corridor reservation, not a verified electromagnetic return-path model.
    for k,l,kind,params,is_pad in obstacles:
        if l==1 and k in CRITICAL and kind=='seg':raster(blocked[2],kind,params,.50+w/2)
        if n in CRITICAL and l==2 and k!=39 and kind=='seg':raster(blocked[1],kind,params,.50+w/2)
    # Edge clearance includes physical width and annulus.
    e=math.ceil((.25+w/2)/S);blocked[:,:e,:]=True;blocked[:,-e:,:]=True;blocked[:,:,:e]=True;blocked[:,:,-e:]=True
    ev=math.ceil((.25+VR)/S);v[:ev,:]=True;v[-ev:,:]=True;v[:,:ev]=True;v[:,-ev:]=True
    return np.ascontiguousarray(blocked,dtype=np.uint8),np.ascontiguousarray(~v,dtype=np.uint8)
def run(b,v,a,z,canvia):
    v=v.copy()
    for _ in range(8):
        k=fun(b,v,W,H,*a,*z,int(canvia),buf,len(buf))
        if not k:return None
        path=[(int(t%N%W),int(t%N//W),int(t//N)) for t in buf[:k]]
        vv=[p[:2] for p,q in zip(path,path[1:]) if p[2]!=q[2]]
        bad=next((q for i,p in enumerate(vv) for q in vv[i+1:] if math.dist(p,q)*S<.45-1e-8),None)
        if bad is None:return path
        v[bad[1],bad[0]]=0
    return None
def commit(n,path,w):
    prev=path[0];start=prev;direction=None
    for p in path[1:]:
        if p[2]!=prev[2]:
            stamp_segment(n,start[2],mm(*start[:2]),mm(*prev[:2]),w);stamp_via(n,mm(*prev[:2]));start=p;direction=None
        else:
            d=(p[0]-prev[0],p[1]-prev[1]);
            if direction is not None and d!=direction:stamp_segment(n,start[2],mm(*start[:2]),mm(*prev[:2]),w);start=prev
            direction=d
        prev=p
    stamp_segment(n,start[2],mm(*start[:2]),mm(*prev[:2]),w)
def node(p,l=0):return (*idx(p['x'],p['y']),l)
def label(p):return p['ref']+'.'+p['pin']+f"@{p['x']:.3f},{p['y']:.3f}"
def routepair(n,p,q):
    w=.13 if n in USB else .2
    if n in HOT and n not in (51,53):w=.3
    if n==1:w=.25
    allow=0 if n in RF or n in (51,52,53) else 2 if n in INNER_ALLOWED else 1
    opts=[(w,allow),(.13,allow)] if n not in RF else [(w,0)]
    for width,allow in dict.fromkeys(opts):
        b,v=masks(n,width);best=None
        for sl in endpoint_layers(p,allow):
            for tl in endpoint_layers(q,allow):
                path=run(b,v,node(p,sl),node(q,tl),allow)
                if path:
                    cost=policy.score(path)
                    if best is None or cost<best[0]:best=(cost,path)
        if best:
            commit(n,best[1],width);attempts.append(dict(net=n,a=label(p),b=label(q),status='routed',width=width));return True
    failures.append(dict(net=n,a=label(p),b=label(q),reason='no legal grid path at attempted widths/layers'));attempts.append(dict(net=n,a=label(p),b=label(q),status='unrouted'));return False
npads={}
for p in pad_records:
    if p['net']==0 or p['shape'] in ('p','n','b'):continue
    key=(p['ref'],p['net'],p['x'],p['y']);npads.setdefault(p['net'],{})[key]=p
npads={n:list(p.values()) for n,p in npads.items()}
def netroute(n):
    ps=npads[n]
    if len(ps)<2:return
    used=[ps[0]];rest=ps[1:]
    while rest:
        _,i,j=min((math.hypot(a['x']-b['x'],a['y']-b['y']),i,j) for i,a in enumerate(used) for j,b in enumerate(rest));q=rest.pop(j);routepair(n,used[i],q);used.append(q)
    print('net',n,nets[n], 'terminals',len(ps),'failures',sum(f['net']==n for f in failures),flush=True)
order=[5,6,52,51,53,43,4,54,55,40,41,42,16,15,3,2,7,45,50,37,21,22,27,28,13,14,35,36,29,8,9,10,31,34,32,33,30,1,24,19,20,23,46]
order+= [n for n in sorted(npads,key=lambda n:(len(npads[n]),n)) if n not in order and n not in (1,39) and n<56]
gps=npads[39];gp=[p for p in gps if p['drill']];smd=[p for p in gps if not p['drill']];gpass=[]
def attach_ground(selected):
    for p in selected:
        if any(q['ref']==p['ref'] and abs(q['x']-p['x'])<=p['w']/2 and abs(q['y']-p['y'])<=p['h']/2 for q in gp):gpass.append(dict(pad=label(p),status='existing plated contact'));continue
        b,v=masks(39,.13);sx,sy,_=node(p);rr=round(3/S);x0=max(0,sx-rr);x1=min(W,sx+rr+1);y0=max(0,sy-rr);y1=min(H,sy+rr+1);ys,xs=np.where(v[y0:y1,x0:x1]);cand=sorted([(math.hypot(x+x0-sx,y+y0-sy),int(x+x0),int(y+y0)) for y,x in zip(ys,xs)])[:35];done=False
        if b[0,sy,sx]:cand=[]
        for dist,x,y in cand:
            path=run(b,v,(sx,sy,0),(x,y,0),False)
            if path:
                commit(39,path,.13);stamp_via(39,mm(x,y));gpass.append(dict(pad=label(p),status='new via',via=mm(x,y)));done=True;break
        if not done:
            qs=[{'x':v0['at'][0],'y':v0['at'][1]} for v0 in vias if v0['net']==39]+gp;qs=sorted(qs,key=lambda q:math.hypot(q['x']-p['x'],q['y']-p['y']))[:8]
            for q in qs:
                if math.hypot(q['x']-p['x'],q['y']-p['y'])>4:continue
                path=run(b,v,(sx,sy,0),node(q),False)
                if path:commit(39,path,.13);gpass.append(dict(pad=label(p),status='shared plane attachment'));done=True;break
        if not done:gpass.append(dict(pad=label(p),status='unrouted'));failures.append(dict(net=39,a=label(p),b='GND plane',reason='no near legal via path'))
early=[p for p in smd if p['ref'] in ('U1','U10','U11','U8','C1','C2','C20','C21','C22','C23','C24','C25','C26','C28','C29','C30','C31','C33','C34','C35','C42','C43','C44','C45','C46','Y1','R13','U9','C40')]
def main():
    for n in order:
        if n in npads:netroute(n)
        if n==29:attach_ground([p for p in early if p['ref'] in ('C1','C2','C20','C21','C22','C28','C29','C30','C31','C42','C43','C44','C45','C46','R13','Y1')])
        if n==1:attach_ground([p for p in early if p['ref'] not in ('C1','C2','C20','C21','C22','C28','C29','C30','C31','C42','C43','C44','C45','C46','R13','Y1')])
    attach_ground([p for p in smd if p not in early])
    print('ground',len(smd),'failed',sum(q['status']=='unrouted' for q in gpass),flush=True)
    result=dict(layer_policy=json.loads((D/'layer_policy.json').read_text()),schema='ct200h-layout-experiment/1',source_revision='ff67019d3ece50f9f83f6afc1f8d4b627c92ecb7',outline=[54,50,107,95],units='mm',layers=['F.Cu','In1.Cu','In2.Cu','B.Cu'],nets=nets,parts=parts,traces=traces,vias=vias,attempts=attempts,ground_attachments=gpass,unrouted=failures,plane_intent=['In1.Cu:GND primary reference, no signal tracks','In2.Cu:GND with selective signal routing, unfilled'],limitations=['rectangular conservative pad envelopes (not original pad polygons)','routing is independent single-net A*; differential pairs not coupled or matched','no actual copper fills, thermal reliefs, impedance, simulation, native KiCad verification','no native board file generated','RF routing front only; no RF impedance validation','heading-sensitive A* with bend penalties; limited inner 2 routing for selected low-speed/control nets; no inner 1 signal routing; reference corridor heuristic only'])
    (D/'candidate.json').write_text(json.dumps(result,indent=2));print('RESULT',len(traces),'segments',len(vias),'vias',len(attempts),'non-ground links',len(failures),'failed total',round(time.time()-start,1),'s',flush=True)

if __name__=="__main__":main()
