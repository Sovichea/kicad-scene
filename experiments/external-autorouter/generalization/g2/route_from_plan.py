"""Apply an explicit agent-authored track/via/zone plan to an immutable native parent.
Input defines nets, layers, points in mm, and nominal widths; no target geometry is embedded.
"""
import json,sys,uuid,shutil
from pathlib import Path
import pcbnew as p

def apply(src,plan,dst):
 src,plan,dst=map(Path,(src,plan,dst));shutil.copytree(src.parent,dst,ignore=shutil.ignore_patterns('*.lck','~*'));target=dst/src.name;b=p.LoadBoard(str(target));d=json.loads(plan.read_text());nets={str(k):v for k,v in b.GetNetsByName().items()};ns=uuid.UUID('a76f8109-070d-468c-9df7-c4df2cf18e7c')
 def vec(xy):return p.VECTOR2I(*[p.FromMM(x) for x in xy])
 def stable(obj,kind,index):obj.SetUuidDirect(p.KIID(str(uuid.uuid5(ns,kind+':'+str(index)+':'+json.dumps(d[kind][index],sort_keys=True)))))
 idx=0
 for row in d.get('tracks',[]):
  for a,c in zip(row['points'],row['points'][1:]):
   if a==c:raise ValueError('zero-length segment')
   t=p.PCB_TRACK(b);t.SetStart(vec(a));t.SetEnd(vec(c));t.SetWidth(p.FromMM(row['width']));t.SetLayer(b.GetLayerID(row['layer']));t.SetNet(nets[row['net']]);b.Add(t);t.SetUuidDirect(p.KIID(str(uuid.uuid5(ns,'track:'+str(idx)+':'+json.dumps([row['net'],row['layer'],row['width'],a,c])))));idx+=1
 for i,row in enumerate(d.get('vias',[])):
  t=p.PCB_VIA(b);t.SetPosition(vec(row['at']));t.SetViaType(p.VIATYPE_THROUGH);t.SetWidth(p.FromMM(row['diameter']));t.SetDrill(p.FromMM(row['drill']));t.SetLayerPair(p.F_Cu,p.B_Cu);t.SetNet(nets[row['net']]);b.Add(t);stable(t,'vias',i)
 for i,row in enumerate(d.get('zones',[])):
  z=p.ZONE(b);z.SetLayer(b.GetLayerID(row['layer']));z.SetNet(nets[row['net']]);z.SetLocalClearance(p.FromMM(row['clearance']));z.SetMinThickness(p.FromMM(row['min_thickness']));z.SetThermalReliefGap(p.FromMM(row['thermal_gap']));z.SetThermalReliefSpokeWidth(p.FromMM(row['thermal_width']));z.SetPadConnection(p.ZONE_CONNECTION_THERMAL);z.SetZoneName(row['name']);poly=z.Outline();poly.NewOutline();
  for xy in row['outline']:poly.Append(vec(xy))
  b.Add(z);stable(z,'zones',i)
 p.SaveBoard(str(target),b)
if __name__=='__main__':apply(*sys.argv[1:])
