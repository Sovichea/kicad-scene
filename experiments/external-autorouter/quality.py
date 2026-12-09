#!/usr/bin/env python3
"""Comparable geometric proxies on the same native-verified closed two-pad nets.
Input pcb-geometry/1 JSON (straight centerlines only) and KiCad DRC JSON.
Not a timing, signal-integrity, or complete routing-quality score.
"""
import argparse, collections, json, math, re, statistics
from pathlib import Path

def read(path): return json.loads(Path(path).read_text())
def load(geometry,drc):
    d=read(geometry); r=read(drc); pads=collections.defaultdict(list)
    for p in d['pads']:
        if p['net']: pads[p['net']].append(p)
    opens=set();
    for v in r['unconnected_items']:
        for i in v['items']:
            m=re.search(r'\[([^\]]+)\]',i['description'])
            if m: opens.add(m[1])
    tracks=collections.defaultdict(list); vias=collections.Counter(v['net'] for v in d['vias'])
    for t in d['tracks']: tracks[t['net']].append(t)
    report={}
    for net,ps in pads.items():
        if len(ps)!=2 or net in opens or not tracks[net]: continue
        if math.dist(ps[0]['at'],ps[1]['at'])<0.1: continue
        ts=tracks[net]; L=sum(math.dist(t['a'],t['b']) for t in ts)
        nodes=collections.defaultdict(list)
        for t in ts:
            a,b=tuple(t['a']),tuple(t['b']); layer=t['layer']
            if a!=b: nodes[(layer,a)].append(b); nodes[(layer,b)].append(a)
        n=0; straight=0
        for (_,p),xs in nodes.items():
            if len(xs)!=2: continue
            u,w=[[q[i]-p[i] for i in range(2)] for q in xs]
            ang=math.degrees(math.acos(max(-1,min(1,sum(a*b for a,b in zip(u,w))/(math.hypot(*u)*math.hypot(*w))))))
            if 180-ang>1:n+=1
            else: straight+=1
        report[net]={'length_mm':L,'pad_separation_mm':math.dist(ps[0]['at'],ps[1]['at']),'copper_stretch':L/math.dist(ps[0]['at'],ps[1]['at']),'vias':vias[net],'segments':len(ts),'bends_degree2':n,'collinear_degree2':straight}
    return report

def summarize(rows):
    L=sum(x['length_mm'] for x in rows)
    if not rows:return {}
    return {'nets':len(rows),'length_mm':round(L,3),'median_copper_stretch':round(statistics.median(x['copper_stretch'] for x in rows),3),'vias':sum(x['vias'] for x in rows),'segments':sum(x['segments'] for x in rows),'bends_degree2':sum(x['bends_degree2'] for x in rows),'bends_per_10mm':round(10*sum(x['bends_degree2'] for x in rows)/L,3),'collinear_degree2':sum(x['collinear_degree2'] for x in rows)}

def group(net):
    for k in ('SD','LCD','ETH','QSPI','USB','CAN'):
        if net.startswith(k+'_'):return k
    return 'other'

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('base_geometry');p.add_argument('base_drc');p.add_argument('candidate_geometry');p.add_argument('candidate_drc');p.add_argument('output');a=p.parse_args()
    b=load(a.base_geometry,a.base_drc); c=load(a.candidate_geometry,a.candidate_drc)
    nets=sorted(b.keys()&c.keys()); out={'definition':'same two-pad nets without native unconnected report in either board; planar copper length / pad-center separation, includes any stubs; bend counts only at exact degree-2 same-layer endpoints; no arc or via vertical length; excludes incomplete nets', 'matched_nets':nets,'base':summarize([b[n] for n in nets]),'candidate':summarize([c[n] for n in nets]),'groups':{g:{'base':summarize([b[n] for n in nets if group(n)==g]),'candidate':summarize([c[n] for n in nets if group(n)==g])} for g in sorted({group(n) for n in nets})},'per_net':{n:{'base':b[n],'candidate':c[n]} for n in nets}}
    Path(a.output).write_text(json.dumps(out,indent=2)+'\n');print(json.dumps({k:v for k,v in out.items() if k not in ('matched_nets','per_net')},indent=2))
if __name__=='__main__': main()
