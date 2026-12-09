#!/usr/bin/env python3
"""A straight-track series resistance proxy, not a DC PDN solution.
Same copper thickness and resistivity assumed for each layer, pad and via resistance omitted.
The 5V graph is sufficient for the measured two candidates; fails if a centerline path is missing.
"""
import sys,json,math,collections,heapq
from pathlib import Path
from shapely.geometry import LineString,Point
COPPER=1.724e-8; THICKNESS=35e-6; TOL=.0011

def metrics(g):
    net='+5V';ts=[t for t in g['tracks'] if t['net']==net];ps=[p for p in g['pads'] if p['net']==net];vs=[v for v in g['vias'] if v['net']==net];layers=g['layers'];adj=collections.defaultdict(list)
    # Snap only for graph lookup, not for geometry edits. Pads and vias form
    # zero-resistance layer links in this model, excluding their spreading resistance.
    def node(layer,xy):return (layer,round(xy[0]*1000),round(xy[1]*1000))
    def add(a,b,r,L,via):
        if a!=b:adj[a].append((b,r,L,via));adj[b].append((a,r,L,via))
    points=collections.defaultdict(list)
    for t in ts:points[t['layer']].extend((t['a'],t['b']))
    for p in ps+vs:
        for l in p['layers']:points[l].append(p['at'])
        if len(p['layers'])>1:
            a=p['layers'][0]
            for b in p['layers'][1:]:add(node(a,p['at']),node(b,p['at']),0,0,1 if p in vs else 0)
    for t in ts:
        line=LineString([t['a'],t['b']]);l=t['layer'];vertices=[]
        for p in points[l]:
            pt=Point(p)
            if line.distance(pt)<TOL:
                s=line.project(pt);vertices.append((s,node(l,p)))
        for (s,a),(r,b) in zip(sorted(set(vertices)),sorted(set(vertices))[1:]):
            L=r-s;add(a,b,COPPER*(L/1000)/(t['width_mm']/1000*THICKNESS),L,0)
    lookup={(p['part'],p['pin']):node(p['layers'][0],p['at']) for p in ps}
    source=lookup['J1','1'];best={source:(0.,0.,0)};queue=[(0.,0.,0,source)]
    while queue:
        R,L,V,a=heapq.heappop(queue)
        if (R,L,V)!=best[a]:continue
        for b,r,l,v in adj[a]:
            x=R+r,L+l,V+v
            if x<best.get(b,(float('inf'),)*3):best[b]=x;heapq.heappush(queue,(*x,b))
    paths={}
    for ref,pin in [('C1','1'),('U2','3'),('C58','1'),('L2','1'),('U8','1')]:
        a=lookup[ref,pin];assert a in best,(ref,pin,'missing graph path');R,L,V=best[a];paths[f'J1.1->{ref}.{pin}']={'series_proxy_mohm':round(R*1000,4),'planar_length_mm':round(L,4),'via_transitions':V}
    return {'paths':paths,'width_counts':dict(collections.Counter(t['width_mm'] for t in ts)),'via_count':len(vs)}
if __name__=='__main__':
    a,b,out=map(Path,sys.argv[1:4]);d={'assumed_copper_thickness_um':35,'resistivity_ohm_m':COPPER,'model':'minimum series-resistance graph of centerline tracks, zero pad and via resistance, no current distribution or thermal qualification','A':metrics(json.loads(a.read_text())),'B':metrics(json.loads(b.read_text()))};out.write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d,indent=2))
