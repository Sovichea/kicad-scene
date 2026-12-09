import pcbnew as p,sys,json
b=p.LoadBoard(sys.argv[1]); mm=p.ToMM
print('edge',[(mm(d.GetStart().x),mm(d.GetStart().y),mm(d.GetEnd().x),mm(d.GetEnd().y)) for d in b.GetDrawings() if d.GetLayer()==p.Edge_Cuts])
for f in sorted(b.GetFootprints(),key=lambda f:(f.GetSheetname(),f.GetReference())):
 o=f.GetPosition();bb=f.GetBoundingBox(False,False); print(f.GetSheetname(),f.GetReference(),f.GetValue(),f.GetFPIDAsString(), 'LOCK' if f.IsLocked() else '', 'pos', (mm(o.x),mm(o.y)), 'bbox',tuple(round(mm(q),3) for q in (bb.GetLeft()-o.x,bb.GetTop()-o.y,bb.GetRight()-o.x,bb.GetBottom()-o.y)), 'pads',[(a.GetNumber(),a.GetNetname(),round(mm(a.GetPosition().x-o.x),3),round(mm(a.GetPosition().y-o.y),3)) for a in f.Pads() if a.GetNumber()])
print('zones',[(z.GetNetname(),z.GetLayer(),z.GetIsRuleArea()) for z in b.Zones()])
