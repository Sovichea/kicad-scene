"""Apply explicit unlocked-footprint poses; do not change any locked anchors."""
import sys,json,shutil
from pathlib import Path
import pcbnew as p
src,poses,dst=map(Path,sys.argv[1:]);shutil.copytree(src.parent,dst);target=dst/src.name;b=p.LoadBoard(str(target));plan=json.loads(poses.read_text());fps={f.GetReference():f for f in b.GetFootprints()}
if set(plan)!={r for r,f in fps.items() if not f.IsLocked()}:raise ValueError('plan inventory mismatch')
for r,(x,y,a) in plan.items():
 f=fps[r];f.SetOrientationDegrees(a);f.SetPosition(p.VECTOR2I(p.FromMM(x),p.FromMM(y)))
 # Place reference labels later in final silkscreen review; hide only new footprint fields.
 f.Reference().SetVisible(False);f.Value().SetVisible(False)
p.SaveBoard(str(target),b)
