"""Build offline HTML from the original viewer template with revised layout data."""
import json,re
from pathlib import Path
D=Path(__file__).parent
r=json.loads((D/'candidate.json').read_text());a=json.loads((D/'audit.json').read_text());s=a['summary'];p=r['plane_report']
source=D/'viewer_template.html'
if not source.exists():source.write_text((D.parent/'ct200h_layout_viewer.html').read_text())
h=source.read_text()
for id,data in [('layout-data',r),('audit-data',a)]:
    h=re.sub(r'(<script id="'+id+r'" type="application/json">).*?(</script>)',lambda m:m[1]+json.dumps(data,separators=(',',':')).replace('</','<\\/')+m[2],h,flags=re.S)
h=h.replace('CT200h / Layout inspector','CT200h / Equal outer-layer routing').replace('Independent routing experiment ·','Heading-aware routing ·')
h=h.replace('11 unresolved connection attempts. Inner layers are ground-plane intent only; copper fills, RF/USB impedance and native DRC have not been validated.',f'{len(r["unrouted"])} independently detected open links. Inner-layer copper is a geometric solid-fill model, not production zones. RF/USB impedance and native DRC are unverified.')
h=h.replace('Inner layers show intended plane boundaries, not filled copper. Vias span all four layers.','Toggle plane copper separately from tracks. In1 is reserved; In2 contains selective routes. All new vias are through vias.')
h=h.replace('<button data-preset="both" class="active">Both</button>','<button data-preset="both" class="active">Outer</button><button data-preset="inner">In2</button><button data-preset="all">All</button>')
h=h.replace('<b>1,256</b>','<b>'+f'{s["segments"]:,}'+'</b>').replace('<b>159</b>',f'<b>{s["vias"]}</b>').replace('<b>11</b>',f'<b>{len(r["unrouted"])}</b>').replace('129/134 non-ground links connected; 97/103 ground attachments.',f'{s["non_ground_geometric_links_connected"]}/{s["non_ground_geometric_links_required"]} non-ground links; {s["ground"]["attached"]}/{s["ground"]["terminals"]} ground terminals in the main modeled ground network.')
h=h.replace('Markers indicate failed connection attempts, not additional copper.','Markers connect disconnected copper components found by the final audit, not additional copper.')
h=h.replace("'Inner 1 · GND intent'","'Inner 1 · reference'").replace("'Inner 2 · GND intent'","'Inner 2 · GND / signals'").replace("['track','Tracks','#d2aa6d']","['track','Tracks','#d2aa6d'],['plane','Ground planes (model)','#79b3a0']")
h=h.replace("const copper=(n,l)=>l==='B.Cu'?'#71b7f3':", "const copper=(n,l)=>l==='In2.Cu'?'#d4a7ff':l==='B.Cu'?'#71b7f3':")
start=h.index('for(const [l,p,c] of ');end=h.index('\nconst ko=',start)
h=h[:start]+'''for(const l of ['In1.Cu','In2.Cu']){const c=l==='In1.Cu'?'#79b3a0':'#8f79b9';for(const [i,g] of (D.plane_fills[l]||[]).entries()){const o=obj(world,'plane-'+l+'-'+i,'plane',[l],{title:l+' / geometric GND fill',net:39,layer:l,note:'Solid-connect polygon model, no native thermal relief / minimum-neck validation'},[54.25,50.25,106.75,94.75]);let ring=pts=>'M'+pts.map(p=>p.join(' ')).join('L')+'Z';el('path',{d:[g.outer,...g.holes].map(ring).join(' '),fill:c,'fill-rule':'evenodd','fill-opacity':.42,stroke:c,'stroke-width':.025,'class':'copper-shape'},o.e);}}''' +h[end:]
h=h.replace('for(const layer of [back,front])','for(const layer of [back,\'In2.Cu\',front])')
h=h.replace("(o.kind==='plane'||state.types.has(o.kind))","state.types.has(o.kind)")
h=h.replace("e.dataset.preset==='bottom'?[back]:[front,back]","e.dataset.preset==='bottom'?[back]:e.dataset.preset==='inner'?['In2.Cu']:e.dataset.preset==='all'?allLayers:[front,back]")
h=h.replace("b.dataset.preset==='bottom'?[back]:[front,back]","b.dataset.preset==='bottom'?[back]:b.dataset.preset==='inner'?['In2.Cu']:b.dataset.preset==='all'?allLayers:[front,back]")
h=h.replace('No filled planes. Incomplete routing; conservative pad envelopes.', 'Geometric inner-plane solid-fill model. Incomplete routing; conservative pad envelopes.')
h=h.replace('<span><i class="swatch" style="background:#ffc56c"></i>Power</span>','<span><i class="swatch" style="background:#d4a7ff"></i>In2.Cu</span><span><i class="swatch" style="background:#ffc56c"></i>Power</span>')
(D/'ct200h_layer_policy.html').write_text(h)
print('Viewer bytes',len(h.encode()))
