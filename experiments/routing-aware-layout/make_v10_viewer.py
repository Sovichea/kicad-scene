"""Render accepted V10 geometry using the existing offline viewer pipeline."""
import json,subprocess,sys,tempfile,shutil
from pathlib import Path
D=Path(__file__).resolve().parent
r=json.loads((D/'refinement_report.json').read_text())
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    for p in D.glob('make*viewer.py'):
        if p.name!='make_v10_viewer.py':shutil.copyfile(p,t/p.name)
    for n in ('viewer_template.html','group_intent.json','group_report.json','hierarchy.json','power_report.json','pair_report.json','connector_report.json','usb_chain_report.json','negotiation_report.json'):
        shutil.copyfile(D/n,t/n)
    shutil.copyfile(D/'v10_candidate.json',t/'v9_candidate.json');shutil.copyfile(D/'v10_audit.json',t/'v9_audit.json');subprocess.run([sys.executable,str(t/'make_v9_viewer.py')],check=True)
    h=(t/'ct200h_v9_viewer.html').read_text()
h=h.replace('Negotiated routing V9','Route refinement V10')
mark='<section class="section"><h2>Schematic groups</h2>'
section=f'<section class="section"><h2>Route refinement V10</h2><p>24 bounded alternatives, one accepted net. Total trace length {r["baseline"]["route_length_mm"]:.2f} → {r["final"]["route_length_mm"]:.2f} mm; via count unchanged.</p><p class="note">Historical V6–V9 geometry measurements remain valid for their protected nets. Strict non-regression objective; no significant global routing improvement claimed. Electrical and EMC acceptance remain agent-owned.</p></section>'
(D/'ct200h_v10_viewer.html').write_text(h.replace(mark,section+mark))
