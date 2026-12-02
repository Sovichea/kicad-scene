"""Extend the offline layer inspector with sheet regions and sheet highlighting."""
import json, subprocess, sys
from pathlib import Path
D=Path(__file__).resolve().parent
subprocess.run([sys.executable,str(D/'make_viewer.py')],check=True)
h=(D/'ct200h_layer_policy.html').read_text();c=json.loads((D/'group_intent.json').read_text());hi=json.loads((D/'hierarchy.json').read_text());rep=json.loads((D/'group_report.json').read_text())
colors=['#c5a0dc','#dba65a','#80c8ba','#86add6','#93b3dc','#d4bf87']
regions=[dict(name=name,uid='/'+hi['root_uuid']+'/'+next(s['id'] for s in hi['sheets'] if s['name']==name),region=g['region'],color=colors[i],count=rep['after'][name]['members']) for i,(name,g) in enumerate(c['groups'].items())]
h=h.replace('CT200h / Equal outer-layer routing','CT200h / Hierarchy-aware V4').replace('Heading-aware routing ·','Sheet-stage routing ·')
h=h.replace('<section class="section"><h2>Find &amp; highlight</h2>','<section class="section"><h2>Schematic groups</h2><label class="field" for="group-select">Highlight sheet</label><select id="group-select"><option value="">All sheets</option></select><label class="toggle"><input id="region-toggle" type="checkbox" checked><span>Show planning regions</span></label><p class="note">Groups highlight member components and sheet-exclusive nets. Regions are placement intent, not copper boundaries.</p></section><section class="section"><h2>Find &amp; highlight</h2>')
h=h.replace('const state={layers:', 'const groups='+json.dumps(regions,separators=(',',':'))+';const state={group:null,layers:')
h=h.replace("function visible(o){", "function visible(o){if(o.kind==='group-region')return $('#region-toggle').checked;")
mark='function matching(o){'
js='''const owner=new Map(D.parts.map(p=>[p.ref,p.sheet_instance]));const netSheets=new Map();for(const p of D.parts)for(const pad of p.world_pads){if(!pad.net)continue;if(!netSheets.has(pad.net))netSheets.set(pad.net,new Set());netSheets.get(pad.net).add(p.sheet_instance);}
const regionObjects=[];for(const g of groups){const [a,b,c,d]=g.region;let o=obj(world,'group-'+g.uid,'group-region',[],{title:g.name,sheet:g.uid,note:'Placement intent, not a copper boundary'},g.region);rect(o.e,a,b,c-a,d-b,{fill:g.color,'fill-opacity':.055,stroke:g.color,'stroke-width':.09,'stroke-dasharray':'.6 .35','pointer-events':'none'});text(o.e,(a+c)/2,b+.75,g.name,.63,g.color,{'font-weight':'600','pointer-events':'none'});world.insertBefore(o.e,world.children[1]||null);regionObjects.push(o);$('#group-select').add(new Option(g.name+' ('+g.count+')',g.uid));}
function groupMatches(o){if(!state.group)return true;if(o.kind==='group-region')return o.meta.sheet===state.group;if(o.meta.ref)return owner.get(o.meta.ref)===state.group;return o.meta.net!==undefined&&netSheets.get(o.meta.net)?.size===1&&netSheets.get(o.meta.net).has(state.group);}
$('#group-select').onchange=e=>{state.group=e.target.value||null;state.kind=null;state.net=null;state.ref=null;$('#net-select').value='';$('#ref-search').value='';render();};$('#region-toggle').onchange=render;
'''
h=h.replace(mark,js+mark+'if(!groupMatches(o))return false;')
h=h.replace('let has=!!state.kind||state.net!==null||!!state.ref','let has=!!state.group||!!state.kind||state.net!==null||!!state.ref').replace('let has=state.kind||state.net!==null||state.ref','let has=state.group||state.kind||state.net!==null||state.ref')
h=h.replace('function clearHighlight(){','function clearHighlight(){state.group=null;$(\'#group-select\').value=\'\';').replace('function highlightNet(n){','function highlightNet(n){state.group=null;$(\'#group-select\').value=\'\';').replace('function highlightRef(r,fit=false){','function highlightRef(r,fit=false){state.group=null;$(\'#group-select\').value=\'\';')
h=h.replace("$('#net-select').onchange=e=>{", "$('#net-select').onchange=e=>{state.group=null;$('#group-select').value='';")
h=h.replace("b.onclick=()=>{state.kind=state.kind===id?null:id;", "b.onclick=()=>{state.group=null;$('#group-select').value='';state.kind=state.kind===id?null:id;")
h=h.replace("const m=o.meta;if(m.net", "const m=o.meta;if(m.ref&&owner.has(m.ref)){let g=groups.find(x=>x.uid===owner.get(m.ref));if(g)add('Sheet',g.name);}if(m.sheet)add('Sheet instance',m.sheet);if(m.net")
(D/'ct200h_v4_viewer.html').write_text(h)
print('V4 viewer',len(h.encode()))
