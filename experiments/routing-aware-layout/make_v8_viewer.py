"""Render V8 inspection controls for all three USB copper sections."""
import json,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(D/'make_pair_viewer.py')],check=True)
s=(D/'ct200h_v7_viewer.html').read_text().replace('Differential corridor V7','USB chain V8')
s=s.replace('o.meta.net===13||o.meta.net===14','[13,14,27,28,35,36].includes(o.meta.net)').replace('Highlight USB pair','Highlight complete USB chain')
r=json.loads((D/'connector_report.json').read_text());a=r['after'];chain=json.loads((D/'usb_chain_report.json').read_text())['after'];mark='<section class="section"><h2>Schematic groups</h2>'
s=s.replace(mark,f'<section class="section"><h2>Connector-side trunk (V8)</h2><p>Target-gap overlap: {a["parallel_target_gap_overlap_mm"]:.2f} mm. Minimum gap: {a["minimum_trace_edge_gap_mm"]:.3f} mm. No 90° bends.</p><p class="note">Full-chain planar mismatch: A {abs(chain["A"]["signed_planar_mismatch_mm"]):.2f} mm; B {abs(chain["B"]["signed_planar_mismatch_mm"]):.2f} mm. U10-to-resistor paired transition remains blocked. Copper lengths are not electrical delays.</p></section>'+mark)
(D/'ct200h_v8_viewer.html').write_text(s)
