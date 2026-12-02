"""Build V9 inspection HTML without changing historical candidates."""
import json,subprocess,sys,tempfile,shutil
from pathlib import Path
D=Path(__file__).resolve().parent
r=json.loads((D/'negotiation_report.json').read_text());trow=next(x for x in r['trials'] if x['trial']['name']==r['selected']);u=trow['usb'];pair=trow['pair']
with tempfile.TemporaryDirectory() as td:
    t=Path(td)
    for p in [p for p in D.glob('make*viewer.py') if p.name!='make_v9_viewer.py']+[D/'viewer_template.html']+[D/n for n in ('group_intent.json','group_report.json','hierarchy.json','power_report.json','pair_report.json','connector_report.json','usb_chain_report.json')]:shutil.copyfile(p,t/p.name)
    shutil.copyfile(D/'v9_candidate.json',t/'candidate.json');shutil.copyfile(D/'v9_audit.json',t/'audit.json');subprocess.run([sys.executable,str(t/'make_v8_viewer.py')],check=True)
    h=(t/'ct200h_v8_viewer.html').read_text()
h=h.replace('USB chain V8','Negotiated routing V9').replace('U10-to-resistor paired transition remains blocked.','U10-to-resistor paired transition accepted in V9. Historical V8 length figures above are retained for comparison.')
mark='<section class="section"><h2>Schematic groups</h2>'
section=f'<section class="section"><h2>Negotiated USB transition V9</h2><p>Actual paired bottom corridor: {pair["bottom_metrics"]["parallel_target_gap_overlap_mm"]:.2f} mm. Two transitions per member.</p><p>Planar chain mismatch: A {abs(u["A"]["signed_planar_mismatch_mm"]):.3f} mm; B {abs(u["B"]["signed_planar_mismatch_mm"]):.3f} mm.</p><p class="note">USB_VBUS spur and TPMS_IRQ rebuilt; all other unrelated copper and all component poses preserved. Electrical/EMC review remains agent-owned.</p></section>'
h=h.replace(mark,section+mark)
(D/'ct200h_v9_viewer.html').write_text(h)
