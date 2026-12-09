import pcbnew as p,sys,json
b=p.LoadBoard(sys.argv[1]); mm=p.ToMM
out={}
for f in b.GetFootprints():
 o=f.GetPosition();bb=f.GetBoundingBox(False,False)
 out[f.GetReference()]={'value':f.GetValue(),'sheet':f.GetSheetname(),'locked':f.IsLocked(),'side':'B' if f.IsFlipped() else 'F','at':[mm(o.x),mm(o.y),f.GetOrientationDegrees()],'bbox':[mm(q) for q in (bb.GetLeft()-o.x,bb.GetTop()-o.y,bb.GetRight()-o.x,bb.GetBottom()-o.y)],'pads':[{'n':a.GetNumber(),'net':a.GetNetname(),'xy':[mm(a.GetPosition().x-o.x),mm(a.GetPosition().y-o.y)]} for a in f.Pads() if a.GetNumber()]}
json.dump(out,open(sys.argv[2],'w'),indent=2,sort_keys=True)
