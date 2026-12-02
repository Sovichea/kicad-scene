"""Generate conservative solid-connect inner-layer copper proxies.
No KiCad/pcbnew, thermal relief or manufacturing fill engine. Uses the same
pad envelope projection as the routing/audit model. Not production Gerbers.
"""
import json, math, collections, sys
from pathlib import Path
from shapely.geometry import Point, box, LineString, Polygon
from shapely.ops import unary_union
D=Path(__file__).parent
RF={4,5,6,15,16,40,41,42,43,54,55}; CRITICAL=RF|{13,14,27,28,35,36,21,22,51,52,53}
B=box(54.25,50.25,106.75,94.75)
KEEP=box(83.45,94.95,96.65,100.35)
def disk(x,y,r):return Point(x,y).buffer(r,quad_segs=24)
def pad_geom(p):
    x,y,w,h=[p[k] for k in ('x','y','w','h')]
    return disk(x,y,w/2) if p['shape'] in ('c','n') else box(x-w/2,y-h/2,x+w/2,y+h/2)
def parts(g):return [g] if g.geom_type=='Polygon' else [x for x in getattr(g,'geoms',[]) if x.geom_type=='Polygon']
def clearance(n):return (.2 if n in RF else .15)+.006
def fill(r):
    cuts=[KEEP];ground=[]
    for p in r['parts']:
        if p['ref'] in ('H1','H2'):cuts.append(disk(*p['origin'],3.2))
        for pad in p['world_pads']:
            if pad['shape']=='p' or not pad['drill']:continue
            g=pad_geom(pad);n=pad['net'];x,y=pad['x'],pad['y']
            # The extracted drill model is circular, including any approximated slots.
            cuts.append(disk(x,y,pad['drill']/2))
            if n!=39 or pad['shape']=='n':cuts.append(g.buffer(clearance(n)))
            else:ground.append(g)
    for v in r['vias']:
        g=disk(*v['at'],v['diameter']/2);cuts.append(disk(*v['at'],v['drill']/2))
        if v['net']==39:ground.append(g)
        else:cuts.append(g.buffer(clearance(v['net'])))
    ground_copper=unary_union(ground);base_cuts=unary_union(cuts)
    result={};metrics={};planes={}
    for l in ['In1.Cu','In2.Cu']:
        traces=[t for t in r['traces'] if t['layer']==l and t['net']!=39]
        trackcuts=unary_union([LineString([t['a'],t['b']]).buffer(t['width']/2+clearance(t['net']),quad_segs=16) for t in traces])
        c=unary_union([base_cuts,trackcuts]);raw=B.difference(c)
        keep=[];removed=[]
        for a in parts(raw):
            if a.intersects(ground_copper):keep.append(a)
            else:removed.append(a)
        plane=unary_union(keep);planes[l]=plane
        polys=[dict(outer=[[round(x,6),round(y,6)] for x,y in a.exterior.coords],holes=[[[round(x,6),round(y,6)] for x,y in h.coords] for h in a.interiors]) for a in keep]
        result[l]=polys
        metrics[l]=dict(area_mm2=round(plane.area,3),area_fraction=round(plane.area/B.area,6),components=len(keep),removed_floating_islands=len(removed),removed_area_mm2=round(sum(a.area for a in removed),4),signal_track_count=len(traces),signal_length_mm=round(sum(math.dist(t['a'],t['b']) for t in traces),3),incremental_track_void_area_mm2=round(B.intersection(trackcuts.difference(base_cuts)).area,3))
    coverage=[]
    for l,ref in [('F.Cu','In1.Cu'),('B.Cu','In2.Cu')]:
        q=[t for t in r['traces'] if t['layer']==l and t['net'] in CRITICAL]
        length=sum(math.dist(t['a'],t['b']) for t in q);uncovered=sum(LineString([t['a'],t['b']]).difference(planes[ref]).length for t in q)
        coverage.append(dict(layer=l,reference=ref,critical_centerline_mm=round(length,3),projected_void_mm=round(uncovered,3),coverage_fraction=round(1-uncovered/length,6) if length else None))
    return result,dict(layers=metrics,critical_reference_projection=coverage,limitations=['Solid-connect 2D ground fill proxy using rounded envelope geometry; no thermal reliefs, minimum-neck or fabrication fill validation.','Ground-plane connectivity and projected centerline coverage are geometric indicators, not return-current or EMC validation.','Source drilled slots are approximated as circular holes.'])
if __name__=='__main__':
    r=json.loads((D/'candidate.json').read_text());f,m=fill(r);r['plane_fills']=f;r['plane_intent']=['In1.Cu:GND primary reference; geometric solid fill','In2.Cu:GND with selective routes; geometric solid fill'];r['limitations']=[x for x in r['limitations'] if not x.startswith('no actual copper fills')]+m['limitations'];(D/'candidate.json').write_text(json.dumps(r,separators=(',',':')))
    (D/'plane_report.json').write_text(json.dumps(m,indent=2));print(json.dumps(m,indent=2))
