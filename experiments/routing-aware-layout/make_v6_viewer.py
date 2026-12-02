"""Layer-aware inspection of additive supply polygons; preserves V5 controls."""
import json,subprocess,sys
from pathlib import Path
D=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(D/'make_v5_viewer.py')],check=True)
s=(D/'ct200h_v5_viewer.html').read_text();r=json.loads((D/'power_report.json').read_text());s=s.replace('Corridor repair V5','Power shaping V6')
s=s.replace("['track','Tracks','#d2aa6d']","['track','Tracks','#d2aa6d'],['power-polygon','Shaped power copper','#ffc56c']")
mark="for(const layer of [back,'In2.Cu',front]){"
assert mark in s
s=s.replace(mark,mark+'''for(const [i,p] of (D.power_polygons||[]).entries()){if(p.layer!==layer)continue;let xs=p.outer.map(q=>q[0]),ys=p.outer.map(q=>q[1]);let o=obj(world,'power-poly-'+i,'power-polygon',[layer],{title:'Shaped supply copper '+(i+1),net:p.net,layer,note:'Additive tapered copper; toggle to compare with V5 tracks'},[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]);const ring=q=>'M'+q.map(x=>x.join(' ')).join('L')+'Z';el('path',{d:[p.outer,...p.holes].map(ring).join(' '),fill:layer===back?'#71b7f3':'#ffc56c','fill-rule':'evenodd','class':'copper-shape'},o.e);}''')
s=s.replace("o.kind==='track'&&o.layers[0]===back", "['track','power-polygon'].includes(o.kind)&&o.layers[0]===back")
mark='<section class="section"><h2>Schematic groups</h2>'
rows=''.join('<tr><td>'+label+'</td><td>'+f'{r["before"][n][-1]["cases"][case]["worst_load_drop_mv"]:.2f}'+'</td><td>'+f'{r["after"][n][-1]["cases"][case]["worst_load_drop_mv"]:.2f}'+'</td></tr>' for n,case,label in [('1','active_86mA','86 mA'),('1','startup_150mA','150 mA'),('1','stress_300mA','300 mA'),('7','input_100mA','Input 100 mA')])
s=s.replace(mark,'<section class="section"><h2>Power copper V6</h2><p class="note">Supply-side DC model at 85°C, ideal ground. Provisional load scenarios, not RF transient verification. Toggle shaped power copper to compare V5.</p><table style="width:100%;text-align:right"><thead><tr><th>Load</th><th>V5 mV</th><th>V6 mV</th></tr></thead><tbody>'+rows+'</tbody></table></section>'+mark)
(D/'ct200h_v6_viewer.html').write_text(s)
