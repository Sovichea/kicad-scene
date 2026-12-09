"""Native side transition with explicit side policy; source UUIDs preserved."""
import pcbnew as p, json,sys
from pathlib import Path
board=p.LoadBoard(sys.argv[1]); moves=json.loads(Path(sys.argv[2]).read_text())
for f in board.GetFootprints():
 r=f.GetReference()
 if r not in moves:continue
 q=moves[r];target={'F.Cu':p.F_Cu,'B.Cu':p.B_Cu}[q['layer']]
 if f.GetLayer()!=target:f.Flip(f.GetPosition(),p.FLIP_DIRECTION_LEFT_RIGHT)
 assert f.GetLayer()==target
 f.SetOrientationDegrees(q['angle']);f.SetPosition(p.VECTOR2I(*(round(x*1e6) for x in q['at'])))
p.SaveBoard(sys.argv[3],board)
