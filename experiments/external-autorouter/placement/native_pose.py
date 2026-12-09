import pcbnew as p, json,sys
from pathlib import Path
b=p.LoadBoard(sys.argv[2]); mm=p.ToMM
if sys.argv[1]=='read':
 out={}
 for f in b.GetFootprints():
  layer=b.GetLayerName(f.GetLayer()); pos=f.GetPosition(); r=f.GetReference(); box=f.GetBoundingBox(False,False)
  bb=[mm(box.GetX()),mm(box.GetY()),mm(box.GetRight()),mm(box.GetBottom())]
  ct=f.GetCourtyard(f.GetLayer()); cb=ct.BBox(); cbb=[mm(cb.GetX()),mm(cb.GetY()),mm(cb.GetRight()),mm(cb.GetBottom())] if ct.OutlineCount() else None
  out[r]={'at':[mm(pos.x),mm(pos.y)],'angle':f.GetOrientationDegrees(),'layer':layer,'bbox':bb,'courtyard_bbox':cbb,'value':f.GetValue()}
 Path(sys.argv[3]).write_text(json.dumps(out,indent=2))
else:
 poses=json.loads(Path(sys.argv[3]).read_text());fs={f.GetReference():f for f in b.GetFootprints()}
 for r,q in poses.items():
  f=fs[r];f.SetOrientationDegrees(q['angle']); f.SetPosition(p.VECTOR2I(*(round(x*1e6) for x in q['at'])))
 p.SaveBoard(sys.argv[4],b)
