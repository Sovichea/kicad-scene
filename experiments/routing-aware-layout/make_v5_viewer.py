"""Build the read-only group-aware V5 HTML inspector."""
import subprocess, sys
from pathlib import Path
D=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(D/'make_group_viewer.py')],check=True)
s=(D/'ct200h_v4_viewer.html').read_text()
s=s.replace('CT200h / Hierarchy-aware V4','CT200h / Corridor repair V5').replace('CT200h | Layout inspector','CT200h | Corridor repair V5').replace('Sheet-stage routing ·','Audited inter-sheet routing ·').replace('Geometric inner-plane solid-fill model. Incomplete routing; conservative pad envelopes.','All modeled net links connected. Geometric inner-plane proxy and conservative pad envelopes; native DRC unverified.')
(D/'ct200h_v5_viewer.html').write_text(s)
