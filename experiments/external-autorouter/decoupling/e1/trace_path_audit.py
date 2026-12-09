#!/usr/bin/env python3
"""Trace-only path audit, not a connectivity/PI qualification.
Reuses B power_metrics graph convention: centerline vertices and same-net
layer links; records via IDs and actual traversed segments, omits zone fills.
A missing explicit path is not an electrical open.
"""
import argparse, collections, heapq, json, math
from pathlib import Path
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

TOL=.0011
NETS=('+3V3','GND')
CAPS=('C9','C16','C19','C24','C25')

def node(layer, xy): return (layer, round(xy[0],6), round(xy[1],6))

def graph(g, net):
    adj=collections.defaultdict(list)
    pts=collections.defaultdict(set)
    pads=[p for p in g['pads'] if p['net']==net]
    vias=[v for v in g['vias'] if v['net']==net]
    tracks=[t for t in g['tracks'] if t['net']==net]
    for t in tracks:
        pts[t['layer']].update((tuple(t['a']),tuple(t['b'])))
    for p in pads+vias:
        for layer in p['layers']:pts[layer].add(tuple(p['at']))
    # Whole barrel as one geometry link; cost of 1.6 mm per outer-to-outer
    # transition, equally spaced layer centers only for route ranking.
    layers=g['layers']; z={l:1.6*i/(len(layers)-1) for i,l in enumerate(layers)}
    def link(a,b,kind,id,length,width=None):
        if a==b:return
        e=(kind,id,length,width)
        adj[a].append((b,e));adj[b].append((a,e))
    for v in vias:
        participating=sorted(v['layers'],key=z.__getitem__)
        for a,b in zip(participating,participating[1:]):
            link(node(a,v['at']),node(b,v['at']),'via',v['id'],z[b]-z[a])
    # Track vertices include endpoint and via/pad centers touching centerline.
    # No bridges through pad bodies, crossings, planes, or unspecified spans.
    trees={l:(sorted(xy),STRtree([Point(x) for x in sorted(xy)])) for l,xy in pts.items() if xy}
    for t in tracks:
        l=t['layer']; line=LineString([t['a'],t['b']]); xy,tree=trees[l]
        rows=sorted(set((line.project(Point(xy[i])),node(l,xy[i])) for i in tree.query(line.buffer(TOL)) if line.distance(Point(xy[i]))<=TOL))
        for (s,a),(r,b) in zip(rows,rows[1:]):link(a,b,'track',t['id'],r-s,t['width_mm'])
    return adj,pads

def search(adj,start,targets):
    best={start:0.};previous={};queue=[(0.,start)];end=None
    while queue:
        d,a=heapq.heappop(queue)
        if d!=best.get(a):continue
        if a in targets:end=a;break
        for b,e in sorted(adj.get(a,[]),key=lambda row:(row[0],row[1])):
            nd=d+e[2]
            if nd<best.get(b,math.inf)-1e-12:
                best[b]=nd;previous[b]=(a,e);heapq.heappush(queue,(nd,b))
    if end is None:return None
    a=end;edges=[]
    while a!=start:
        b,e=previous[a];edges.append({'from':b,'to':a,'kind':e[0],'id':e[1],'length_mm':e[2],'width_mm':e[3]});a=b
    edges.reverse();return {'u1_ball':targets[end], 'track_length_mm':sum(e['length_mm'] for e in edges if e['kind']=='track'), 'via_ids':sorted({e['id'] for e in edges if e['kind']=='via'}),'track_ids':sorted({e['id'] for e in edges if e['kind']=='track'}),'edges':edges}

def audit(g,refs=CAPS):
    rows={r:{} for r in refs}
    for net in NETS:
        adj,pads=graph(g,net)
        targets={node('F.Cu',p['at']):p['pin'] for p in pads if p['part']=='U1' and 'F.Cu' in p['layers']}
        for r in refs:
            pp=[p for p in pads if p['part']==r];assert len(pp)==1,(r,net)
            p=pp[0];assert len(p['layers'])==1
            path=search(adj,node(p['layers'][0],p['at']),targets)
            rows[r][net]=path if path else {'status':'no explicit centerline path; planes excluded'}
    shares=[]
    for i,r in enumerate(refs):
        for s in refs[i+1:]:
            for n in NETS:
                a,b=rows[r][n],rows[s][n];v=sorted(set(a.get('via_ids',[]))&set(b.get('via_ids',[])));t=sorted(set(a.get('track_ids',[]))&set(b.get('track_ids',[])))
                if v or t:shares.append({'refs':[r,s],'net':n,'via_ids':v,'track_ids':t})
    return {'paths':rows,'shared_objects':shares,'limitations':['trace centerlines only; no plane spreading, pad-body connectivity or current distribution','1.6 mm uniformly spaced layer centers for route ranking only','not an independent open/short checker or inductance model']}

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('geometry');ap.add_argument('output');args=ap.parse_args();Path(args.output).write_text(json.dumps(audit(json.loads(Path(args.geometry).read_text())),indent=2,sort_keys=True)+'\n')
