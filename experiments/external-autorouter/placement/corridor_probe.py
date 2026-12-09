#!/usr/bin/env python3
"""Optimistic transverse corridor capacity and cap proximity proxies, not route proof."""
import json,math,sys
from pathlib import Path
from shapely.geometry import Polygon,LineString,Point
from shapely.ops import unary_union
W=.102;C=.102

def read(p):return json.loads(Path(p).read_text())
def inspect(ps,g):
    m=ps['U1']['courtyard_bbox'];n=ps['U3']['courtyard_bbox'];left,right=max(m[0],n[0]),min(m[2],n[2]);lo,hi=m[3],n[1]; assert left<right and lo<hi
    results={}
    for l in ['F.Cu','In3.Cu','B.Cu']:
        obstacles=[Polygon(p['shape']['outer'],p['shape']['holes']).buffer(C+W/2) for p in g['pads'] if l in p['layers']]
        obstacles += [Point(v['at']).buffer(v['diameter_mm']/2+C+W/2) for v in g['vias'] if l in v['layers']]
        obstacles += [LineString([t['a'],t['b']]).buffer(t['width_mm']/2+C+W/2) for t in g['tracks'] if l==t['layer']]
        obstacles=[s for s in obstacles if s.bounds[0]<right and s.bounds[2]>left and s.bounds[1]<hi and s.bounds[3]>lo];u=unary_union(obstacles)
        cuts=[]
        for k in range(1,10):
            y=lo+(hi-lo)*k/10;segment=LineString([(left+W/2,y),(right-W/2,y)]).difference(u);pieces=[segment] if segment.geom_type=='LineString' else list(segment.geoms);widths=[q.length for q in pieces if q.length>0]
            cuts.append({'y_mm':round(y,3),'free_centerline_intervals_mm':[round(x,3) for x in widths],'optimistic_trace_count':sum(math.floor(x/(W+C))+1 for x in widths)})
        results[l]={'cuts':cuts,'min_cut_capacity':min(x['optimistic_trace_count'] for x in cuts)}
    mem=[p for p in g['pads'] if p['part']=='U3'];caps=[]
    for p in g['pads']:
        if p['part'] not in [f'C{i}' for i in range(35,43)]:continue
        near=[math.dist(p['at'],q['at']) for q in mem if p['net']==q['net'] and p['net']]
        if near:caps.append({'part':p['part'],'pin':p['pin'],'net':p['net'],'nearest_matching_pad_mm':min(near)})
    return {'body_gap_mm':hi-lo,'overlap_width_mm':right-left,'layers':results,'cap_pad_proximity':caps,'sum_nearest_cap_pad_distance_mm':sum(x['nearest_matching_pad_mm'] for x in caps)}
if __name__=='__main__':
    p,q,g,h,o=sys.argv[1:];r={'B':inspect(read(p),read(g)),'C':inspect(read(q),read(h)),'limitations':'Each horizontal cut uses inflated physical pads and protected copper; counts are optimistic transverse centerline slots at nominal 0.102 mm width/clearance, independent between cuts. Excludes future fanout vias, escape directions, tuning and actual connected routes. Cap pad distance is not loop inductance.'};Path(o).write_text(json.dumps(r,indent=2)+'\n');print({x:{'gap':r[x]['body_gap_mm'],'width':r[x]['overlap_width_mm'],'min_cuts':{l:v['min_cut_capacity'] for l,v in r[x]['layers'].items()},'cap_distance':r[x]['sum_nearest_cap_pad_distance_mm']} for x in ('B','C')})
