"""Bounded, deterministic C->D two-capacitor placement probe; not a general router."""
import json, math, sys, collections
from pathlib import Path
from shapely.geometry import Polygon, Point, LineString, box
from shapely.affinity import rotate, translate
from shapely.strtree import STRtree

def read(path):return json.loads(Path(path).read_text())
def write(path,d):Path(path).write_text(json.dumps(d,indent=2,sort_keys=True)+'\n')
def shape(p):return Polygon(p['outer'],p['holes'])
def plan(geometry,poses,probe,protected,refs=('C19','C16','C25'), arm='reference'):
    # Explicit agent-selected capacitors: identical 100 nF 0603 +3V3/GND,
    # isolated ground leaf track and separate power via-in-pad in C.
    anchors={p['pin']:p for p in geometry['pads'] if p['part']=='U1'}
    hints=[h for h in probe['inspection_hints'] if h['inspect_side']=='B' and '100n' in h['source_value']]
    assert len(anchors)==265 and hints and probe['compatibility']['physical_pins_matched']==265
    protected_ids={x['id'] for k in ('tracks','vias') for x in protected[k]}
    removals={};pads_by_ref={r:[p for p in geometry['pads'] if p['part']==r] for r in refs}
    for r,pads in pads_by_ref.items():
        assert poses[r]['value']=='100nF' and poses[r]['layer']=='B.Cu' and {p['net'] for p in pads}=={'+3V3','GND'}
        power=next(p for p in pads if p['net']=='+3V3');gnd=next(p for p in pads if p['net']=='GND')
        vv=[v for v in geometry['vias'] if v['net']==power['net'] and math.dist(v['at'],power['at'])<1e-6]
        tt=[t for t in geometry['tracks'] if t['net']=='GND' and t['layer']=='B.Cu' and min(math.dist(t[k],gnd['at']) for k in ('a','b'))<1e-6]
        assert len(vv)==len(tt)==1
        # Reject any power via that also contacts a track or another pad.
        v=vv[0];t=tt[0]; assert not any(q['net']==v['net'] and LineString([q['a'],q['b']]).distance(Point(v['at']))<v['diameter_mm']/2+q['width_mm']/2 for q in geometry['tracks'])
        assert not any(p['part']!=r and p['net']==v['net'] and shape(p['shape']).distance(Point(v['at']))<v['diameter_mm']/2 for p in geometry['pads'])
        assert not {v['id'],t['id']}&protected_ids
        removals[r]=[v['id'],t['id']]
    deleted={i for ids in removals.values() for i in ids}
    # Treat all existing bottom copper as obstacles, including same-net items. This is
    # conservative and prevents attaching a candidate pad to an accidental via-in-pad.
    obstacles=[shape(p['shape']) for p in geometry['pads'] if p['part'] not in refs and 'B.Cu' in p['layers']]
    obstacles += [LineString([t['a'],t['b']]).buffer(t['width_mm']/2) for t in geometry['tracks'] if t['id'] not in deleted and t['layer']=='B.Cu']
    obstacles += [Point(v['at']).buffer(v['diameter_mm']/2) for v in geometry['vias'] if v['id'] not in deleted and 'B.Cu' in v['layers']]
    # Enforce conservative actual courtyard containment inside the BGA projection.
    # The front BGA body itself is not a back-side courtyard obstacle.
    region=box(*poses['U1']['courtyard_bbox']); ct=[box(*p['courtyard_bbox']) for r,p in poses.items() if r not in refs and p['layer']=='B.Cu' and p['courtyard_bbox']]
    tree=STRtree(obstacles); ctree=STRtree(ct)
    anchors_by_net={n:[p for p in anchors.values() if p['net']==n] for n in ('+3V3','GND')}
    def nearest(p,n):return min((math.dist(p,a['at']),a['pin']) for a in anchors_by_net[n])
    def evaluate(r,at,ang):
        pose=poses[r];deg=pose['angle']-ang
        f=lambda s: translate(rotate(s,deg,origin=pose['at']),at[0]-pose['at'][0],at[1]-pose['at'][1])
        courtyard=f(box(*pose['courtyard_bbox']))
        if not region.covers(courtyard) or any(courtyard.distance(ct[i])<.01 for i in ctree.query(courtyard.buffer(.01))):return
        pads={p['net']:f(shape(p['shape'])) for p in pads_by_ref[r]}
        for pad in pads.values():
            if any(pad.distance(obstacles[i])<.102001 for i in tree.query(pad.buffer(.103))):return
        centers={n:list(poly.centroid.coords)[0] for n,poly in pads.items()}
        d,pin=nearest(centers['+3V3'],'+3V3');g,gpin=nearest(centers['GND'],'GND')
        # Agent weights: short actual pad distances and a soft catalog hint.
        # Use each hint's physical power ball; do not copy reference coordinates.
        hint_cost,hint=min((math.dist(centers['+3V3'],anchors[h['target_power_pin']]['at'])+math.dist(at,h['inspect_at_mm']),h['source_capacitor']) for h in hints)
        return {'at':list(at),'angle':ang,'power_distance_mm':d,'ground_distance_mm':g,'power_pin':pin,'ground_pin':gpin,'distance_sum_mm':d+g,'reference_cost':hint_cost,'hint':hint,'courtyard':list(courtyard.bounds),'centers':{n:list(p) for n,p in centers.items()}}
    result={};ablations={};base={}
    for r in refs:
        base[r]={n:nearest(p['at'],n) for p in pads_by_ref[r] for n in [p['net']]}
        candidates=[]
        for xi in range(548,613): # 137..153 mm; bounded BGA projection
            for yi in range(344,409): # 86..102 mm
                for angle in (0,90,180,270):
                    c=evaluate(r,(xi/4,yi/4),angle)
                    if c:candidates.append(c)
        if not candidates:raise RuntimeError(f'No feasible candidate for {r}')
        order=lambda c:(c['distance_sum_mm']+.35*c['reference_cost'],c['at'],c['angle'])
        reference=min(candidates,key=order); control=min(candidates,key=lambda c:(c['distance_sum_mm'],c['at'],c['angle'])); best=reference if arm=='reference' else control
        result[r]=best;ablations[r]={'feasible':len(candidates),'reference':reference,'distance_only':control}
        # Respect selected first capacitor when searching second.
        ct.append(box(*best['courtyard']));ctree=STRtree(ct)
        pose=poses[r];deg=pose['angle']-best['angle']; at=best['at']
        for p in pads_by_ref[r]:obstacles.append(translate(rotate(shape(p['shape']),deg,origin=pose['at']),at[0]-pose['at'][0],at[1]-pose['at'][1]))
        tree=STRtree(obstacles)
    return {'schema':'experiment-d3-plan/1','arm':arm,'refs':list(refs),'baseline':base,'selected':result,'ablation':ablations,'removed_copper':removals,'policy':'0.25 mm grid, cardinal rotations, actual 0603 pad shapes, conservative clearance to every fixed bottom copper object, same-side courtyards, BGA-projection bounds; geometric proxy only'}
if __name__=='__main__':
    g,p,h,f,o,arm=sys.argv[1:];assert arm in ('reference','distance');write(o,plan(read(g),read(p),read(h),read(f),arm=arm))
