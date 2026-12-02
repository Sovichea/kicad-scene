"""Build V7 read-only HTML; pair geometry and measured gap/skew, not compliance."""
import json,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(D/'make_region_viewer.py')],check=True)
s=(D/'ct200h_polygon_viewer.html').read_text().replace('Polygon regions V6.1','Differential corridor V7')
r=json.loads((D/'pair_report.json').read_text());a=r['after'];b=r['before']
mark='<section class="section"><h2>Schematic groups</h2>'
section=f'''<section class="section"><h2>USB pair experiment</h2><p class="note">R24/R25 to U9 only. Geometry targets, not impedance or EMI validation.</p><p>Parallel target-gap length: {a['parallel_target_gap_overlap_mm']:.2f} mm<br>Length mismatch: {b['skew_mm']:.3f} → {a['skew_mm']:.3f} mm<br>Minimum trace edge gap: {a['minimum_trace_edge_gap_mm']:.3f} mm</p><button id="pair-focus">Highlight USB pair</button></section>'''
s=s.replace(mark,section+mark)
# The pair toggle is independent of single-net highlighting.
s=s.replace('function matching(o){','function matching(o){if(state.pair)return o.meta.net===13||o.meta.net===14;')
s=s.replace('let has=!!state.group','let has=!!state.pair||!!state.group').replace('let has=state.group','let has=state.pair||state.group')
# Clear the special pair focus when selecting a different object/filter.
s=s.replace('function clearHighlight(){','function clearHighlight(){state.pair=false;').replace('function highlightNet(n){','function highlightNet(n){state.pair=false;').replace('function highlightRef(r,fit=false){','function highlightRef(r,fit=false){state.pair=false;')
s=s.replace("$('#net-select').onchange=e=>{","$('#net-select').onchange=e=>{state.pair=false;").replace("$('#group-select').onchange=e=>{","$('#group-select').onchange=e=>{state.pair=false;").replace('b.onclick=()=>{state.group=null;','b.onclick=()=>{state.pair=false;state.group=null;')
# DOM/script initialized before handler; inserted before script close.
index=s.rfind('</script>');s=s[:index]+"\n$('#pair-focus').onclick=()=>{const old=state.pair;clearHighlight();state.pair=!old;render();};\n"+s[index:]
(D/'ct200h_v7_viewer.html').write_text(s)
