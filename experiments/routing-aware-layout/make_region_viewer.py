"""Build the standalone region viewer from the audited candidate."""
from pathlib import Path
import subprocess,sys
D=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(D/'make_v6_viewer.py')],check=True)
s=(D/'ct200h_v6_viewer.html').read_text().replace('Power shaping V6','Polygon regions V6.1').replace('Power copper V6','Power copper V6.1').replace('V6 mV','V6.1 mV').replace('Additive tapered copper','Additive straight-sided copper region')
(D/'ct200h_polygon_viewer.html').write_text(s)
