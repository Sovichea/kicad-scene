"""Measure actual routed USB sections, including duplicated connector pins.
Explicit path intent across component boundaries; no internal-device delay model.
"""
import heapq,json,math
from collections import defaultdict
from pathlib import Path
from shapely.geometry import Point,LineString
from shapely.ops import unary_union
from power_shape import padshape
D=Path(__file__).resolve().parent

def measure(c,n,start,end):
    net=c['nets'].index(n);edges=defaultdict(list);vias=[v for v in c['vias'] if v['net']==net];tracks=[t for t in c['traces'] if t['net']==net];layers=sorted({t['layer'] for t in tracks})
    def key(layer,p):return (layer,round(p[0],7),round(p[1],7))
    def link(a,b,L,v=0):edges[a].append((b,L,v));edges[b].append((a,L,v))
    for l in layers:
        lines=unary_union([LineString([t['a'],t['b']]) for t in tracks if t['layer']==l]);parts=[lines] if lines.geom_type=='LineString' else list(lines.geoms)
        for line in parts:
            for a,b in zip(line.coords,list(line.coords)[1:]):link(key(l,a),key(l,b),math.dist(a,b))
    for v in vias:
        nodes=[key(l,v['at']) for l in layers if key(l,v['at']) in edges]
        for a,b in zip(nodes,nodes[1:]):link(a,b,0,1)
    for i,(ref,pin) in enumerate((start,end)):
        pad=[p for f in c['parts'] if f['ref']==ref for p in f['world_pads'] if p['net']==net and p['pin']==pin and p['shape'] not in ('b','p','n')]
        if len(pad)!=1:raise ValueError('ambiguous terminal')
        pad=pad[0];shape=padshape(pad);matches=[k for k in edges if k[0] in (layers if pad['drill'] else ['F.Cu']) and shape.buffer(1e-6).covers(Point(*k[1:]))]
        if not matches:raise ValueError('no centerline endpoint in terminal '+ref+'.'+pin)
        for k in matches:link(('terminal',i,0),k,0)
    source=('terminal',0,0);target=('terminal',1,0);dist={source:(0.,0)};q=[(0.,0,source)]
    while q:
        L,V,a=heapq.heappop(q)
        if dist[a]!=(L,V):continue
        if a==target:return dict(planar_length_mm=L,layer_transitions=V)
        for b,d,v in edges[a]:
            score=(L+d,V+v)
            if score<dist.get(b,(float('inf'),0)):dist[b]=score;heapq.heappush(q,(*score,b))
    raise ValueError('centerline path not found')

def report(c):
    orientations={}
    for side in ('A','B'):
        lanes={}
        for name,pin,esdin,esdout,r,mcupin,conn,mid,inner in [('+','6','3','4','R25','27','USB_DP_CONN','/USB_D_P','USB_D+'),('-','7','1','6','R24','26','USB_DN_CONN','/USB_D_N','USB_D-')]:
            specs=[('/Status and Test Points/'+conn,('J3',side+pin),('U10',esdin)),(mid,('U10',esdout),(r,'1')),('/ESP32-H2 and BLE/'+inner,(r,'2'),('U9',mcupin))]
            sections=[dict(net=n,start=a,end=b,**measure(c,n,a,b)) for n,a,b in specs]
            lanes[name]=dict(sections=sections,total_planar_mm=sum(s['planar_length_mm'] for s in sections),layer_transitions=sum(s['layer_transitions'] for s in sections))
        orientations[side]=dict(lanes=lanes,signed_planar_mismatch_mm=lanes['+']['total_planar_mm']-lanes['-']['total_planar_mm'])
    return orientations
if __name__=='__main__':
    b=json.loads((D/'v7_candidate.json').read_text());c=json.loads((D/'candidate.json').read_text());r=dict(scope='Sum of routed centerline lengths across three explicitly declared copper sections per lane; excludes internal package, resistor, pad spreading and via barrel length. No timing or impedance inference.',before=report(b),after=report(c));(D/'usb_chain_report.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r,indent=2))
