#!/usr/bin/env python3
"""Bounded rigid SDRAM/support-cluster pose search. No routing proof.
Use actual connected pad centers, native courtyard bounds, ST anchor direction,
and crossing proxy outside both package bodies. Keep other footprints fixed.
"""
import argparse, json, math
from pathlib import Path
import numpy as np
from shapely.geometry import box,Polygon
from shapely.affinity import rotate,translate

def read(p):return json.loads(Path(p).read_text())
def plan(poses,g,ref):
    cluster=['U3',*[f'C{i}' for i in range(35,43)]]
    anchor=np.array(poses['U1']['at']);old=np.array(poses['U3']['at']);target=np.array(ref['reference_positions']['U7']);direction=(target-anchor)/np.linalg.norm(target-anchor)
    u={p['net']:p['at'] for p in g['pads'] if p['part']=='U1' and (p['net'] or '').startswith('SD_')};m={p['net']:p['at'] for p in g['pads'] if p['part']=='U3' and (p['net'] or '').startswith('SD_')};nets=sorted(u.keys()&m.keys());assert len(nets)==38
    A=np.array([u[n] for n in nets]);B=np.array([m[n] for n in nets]);i,j=np.triu_indices(len(nets),1)
    body=box(*poses['U1']['courtyard_bbox']);outline=Polygon(g['outline']['outer']).buffer(-1)
    # Same-side courtyard obstacles; reserve additional half-mm gap to other clusters.
    static=[box(*(v['courtyard_bbox'] or v['bbox'])).buffer(.5,join_style=2) for r,v in poses.items() if r not in cluster and v['layer']=='F.Cu']
    def crossing(a,b,mb):
        v=b-a;d=v[i];e=v[j];w=a[j]-a[i];cross=lambda x,y:x[...,0]*y[...,1]-x[...,1]*y[...,0];den=cross(d,e);ok=np.abs(den)>1e-8;t=np.zeros(len(i));s=t.copy();t[ok]=cross(w,e)[ok]/den[ok];s[ok]=cross(w,d)[ok]/den[ok];ix=a[i]+t[:,None]*d;valid=ok&(t>0)&(t<1)&(s>0)&(s<1)
        for x0,y0,x1,y1 in (body.bounds,mb):valid&=~((ix[:,0]>=x0)&(ix[:,0]<=x1)&(ix[:,1]>=y0)&(ix[:,1]<=y1))
        return int(valid.sum())
    rows=[]
    def score(c,d,rotboxes,legal=True):
        R=np.array([[math.cos(math.radians(d)),-math.sin(math.radians(d))],[math.sin(math.radians(d)),math.cos(math.radians(d))]])
        B2=(B-old)@R.T+c;L=np.linalg.norm(B2-A,axis=1);cr=crossing(A,B2,translate(rotboxes[0],*(c-old)).bounds);dist=np.linalg.norm(c-anchor);align=float((c-anchor)@direction/dist);gap=body.distance(translate(rotboxes[0],*(c-old)))
        # Soft ST direction prior, not a target distance. Penalize crossings as a proxy,
        # not as a claim of actual layer conflicts. Keep a minimum 3mm body corridor.
        total=float(L.sum()+2.0*cr+30*(1-align));return dict(center=c.tolist(),relative_board_rotation_deg=d,length_sum_mm=float(L.sum()),max_pad_distance_mm=float(L.max()),crossings_outside_packages=cr,reference_direction_cosine=align,mcu_body_gap_mm=gap,score=total)
    orig=[box(*(poses[r]['courtyard_bbox'] or poses[r]['bbox'])) for r in cluster];baseline=score(old,0,orig)
    for d in (0,90,180,270):
        bs=[rotate(z,d,origin=tuple(old)) for z in orig]; bounds=np.array([z.bounds for z in bs]);stat=np.array([z.bounds for z in static]);
        # Envelope clearance checked at group level with exact cardinal rectangles.
        for x in np.arange(137,189,.5):
            for y in np.arange(79,129,.5):
                c=np.array([x,y]);shift=np.tile(c-old,2);bb=bounds+shift
                if np.any(bb[:,0]<outline.bounds[0]) or np.any(bb[:,1]<outline.bounds[1]) or np.any(bb[:,2]>outline.bounds[2]) or np.any(bb[:,3]>outline.bounds[3]):continue
                if np.any((bb[:,None,0]<stat[None,:,2])&(bb[:,None,2]>stat[None,:,0])&(bb[:,None,1]<stat[None,:,3])&(bb[:,None,3]>stat[None,:,1])):continue
                if body.distance(box(*bb[0]))<3:continue
                rows.append(score(c,d,bs))
    rows.sort(key=lambda q:q['score']);best=rows[0];c=np.array(best['center']);d=best['relative_board_rotation_deg'];R=np.array([[math.cos(math.radians(d)),-math.sin(math.radians(d))],[math.sin(math.radians(d)),math.cos(math.radians(d))]])
    moves={r:{'at':np.round((np.array(poses[r]['at'])-old)@R.T+c,6).tolist(),'angle':(poses[r]['angle']-d+180)%360-180} for r in cluster}
    return {'baseline':baseline,'winner':best,'feasible_poses':len(rows),'top_candidates':rows[:20],'moves':moves,'fixed_components':len(poses)-len(moves),'method':'rigid memory cluster, 0.5 mm center grid and four cardinal rotations; native courtyard bounding boxes; 0.5 mm extra same-side spacing; minimum 3 mm MCU body gap; score=sum pad distances + 2 mm/crossing + 30 mm*(1-cosine to registered ST direction). Crossings proxy only; native verification and routing required.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('poses');p.add_argument('geometry');p.add_argument('reference');p.add_argument('output');a=p.parse_args();r=plan(read(a.poses),read(a.geometry),read(a.reference));Path(a.output).write_text(json.dumps(r,indent=2)+'\n');print(json.dumps({k:v for k,v in r.items() if k!='top_candidates'},indent=2))
