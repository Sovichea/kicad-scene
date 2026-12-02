"""Restore the compact, exact extracted V3 geometry fixture without KiCad."""
import json
from pathlib import Path
from escape_placement import pose
D=Path(__file__).resolve().parent

def restore(directory=D):
    poses=json.loads((directory/'baseline_poses.json').read_text());parts=[]
    for row in (directory/'pads.txt').read_text().splitlines():
        ref,fixed,bb,records=row.split('|');origin,turn=poses.pop(ref);pads=[]
        for entry in records.split(';'):
            pin,x,y,w,h,net,dr,shape=entry.split(',')
            pads.append(dict(pin=pin,x=float(x),y=float(y),w=float(w),h=float(h),net=int(net),drill=float(dr),shape=shape))
        p=pose(dict(ref=ref,fixed=False,origin=origin,box=list(map(float,bb.split(','))),pads=pads),*origin,turn)
        p['fixed']=fixed!='-';parts.append(p)
    if poses:raise ValueError('unmatched baseline pose')
    return parts

if __name__=='__main__':
    (D/'layer_baseline_placement.json').write_text(json.dumps(restore(),indent=2))
