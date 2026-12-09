"""Validate explicit agent-authored front-side placement against footprint bounding boxes.
The plan is a private input; no target geometry is hard-coded in this reusable validator.
"""
import json,sys,math
from pathlib import Path

def boxes(g,plan):
 out={}
 for r,f in g.items():
  x,y,a=f['at'] if f['locked'] else plan[r]
  angle=math.radians(0 if f['locked'] else a-f['at'][2]);c,s=math.cos(angle),math.sin(angle)
  l,t,h,b=f['bbox'];pts=[(x+u*c+v*s,y-u*s+v*c) for u in (l,h) for v in (t,b)]
  out[r]=(min(p[0] for p in pts),min(p[1] for p in pts),max(p[0] for p in pts),max(p[1] for p in pts))
 return out

def audit(g,plan,outline,gap=.15):
 if set(plan)!={r for r,f in g.items() if not f['locked']}:raise ValueError('plan inventory mismatch')
 b=boxes(g,plan); findings=[]
 for r,(l,t,h,k) in b.items():
  if not g[r]['locked'] and (l<outline[0]+gap or t<outline[1]+gap or h>outline[2]-gap or k>outline[3]-gap):findings.append(['edge',r])
  for q,(x,y,z,w) in b.items():
   if q>=r or (g[r]['locked'] and g[q]['locked']):continue
   if min(h,z)-max(l,x)>-gap and min(k,w)-max(t,y)>-gap:findings.append(['overlap',q,r])
 return findings
if __name__=='__main__':
 g=json.loads(Path(sys.argv[1]).read_text());plan=json.loads(Path(sys.argv[2]).read_text());print(json.dumps(audit(g,plan,json.loads(sys.argv[3])),indent=2))
