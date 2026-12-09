"""Deterministic local legalization of an agent-authored placement plan.
No target geometry is embedded; use explicit front-side positions and orientations.
"""
import json,sys,math
from pathlib import Path
from plan_placement import boxes,audit

def resolve(g,ideal,outline,gap=.25,step=.25,radius=7):
 initial=boxes(g,ideal); placed={r:b for r,b in initial.items() if g[r]['locked']}; out={}
 # Mechanical envelopes then active devices, then larger footprints. Preserve orientations.
 order=sorted(ideal,key=lambda r:(not r.startswith('U'),-((initial[r][2]-initial[r][0])*(initial[r][3]-initial[r][1])),r))
 grid=sorted([(i,j) for i in range(-round(radius/step),round(radius/step)+1) for j in range(-round(radius/step),round(radius/step)+1)],key=lambda p:(p[0]**2+p[1]**2,abs(p[0]),p[0],p[1]))
 for r in order:
  x,y,a=ideal[r];l,t,h,k=initial[r]
  for i,j in grid:
   dx,dy=i*step,j*step; box=l+dx,t+dy,h+dx,k+dy
   if box[0]<outline[0]+gap or box[1]<outline[1]+gap or box[2]>outline[2]-gap or box[3]>outline[3]-gap:continue
   if any(min(box[2],z)-max(box[0],u)>-gap+1e-9 and min(box[3],w)-max(box[1],v)>-gap+1e-9 for u,v,z,w in placed.values()):continue
   placed[r]=box;out[r]=[round(x+dx,6),round(y+dy,6),a];break
  else:raise ValueError('no feasible local pose for '+r)
 return out
if __name__=='__main__':
 g,ideal=[json.loads(Path(p).read_text()) for p in sys.argv[1:3]];outline=json.loads(sys.argv[4]);out=resolve(g,ideal,outline);Path(sys.argv[3]).write_text(json.dumps(out,indent=2,sort_keys=True)+'\n');print(json.dumps(audit(g,out,outline,.24999)));print('max shift',max((math.dist(ideal[r][:2],out[r][:2]),r) for r in out))
