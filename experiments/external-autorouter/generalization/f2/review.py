"""Review actual catalog and target geometry, with no inferred topology from proximity."""
import sys,json,subprocess,hashlib
from pathlib import Path
from collections import Counter
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Circle
from kicad_scene_reference.catalog import Catalog
from kicad_scene.pcb_model import load
from kicad_scene.sexpr import parse_file
from protected_exchange import geometry,items
cat=Path(sys.argv[1]);board=Path(sys.argv[2]);out=Path(sys.argv[3]);out.mkdir(exist_ok=True,parents=True)
c=Catalog(cat);r=c.routing('olimex-rp2350-pico2-bb48');p=c.placement('olimex-rp2350-pico2-bb48');a=c.routing('antmicro-environment-sensor');ap=c.placement('antmicro-environment-sensor');comp={x['reference']:x for x in p['components']};u={x['net']:x for x in comp['U3']['pads']};hdr={x['net']:x for k in ['EXT1','EXT2'] for x in comp[k]['pads']};ns=sorted(n for n in u.keys()&hdr.keys() if 'GPIO' in n); rows=[]
for n in ns:
 ts=[t for t in r['tracks'] if t['net']==n];vs=[v for v in r['vias'] if v['net']==n];rows.append({'net':n,'u_pad':u[n]['number'],'header_pad':hdr[n]['number'],'layers':dict(Counter(t['layer'] for t in ts)),'via_count':len(vs),'tracks':ts,'vias':vs})
fig,axs=plt.subplots(1,2,figsize=(13,8));colors=['#0072BD','#D95319','#77AC30','#7E2F8E','#EDB120'];selected=[next(n for n in ns if n.startswith('/GPIO'+str(i)+'\\') or n=='/GPIO'+str(i)) for i in [35,36,37,38,39]]
for ax,layer in zip(axs,['F.Cu','B.Cu']):
 for t in r['tracks']:
  if t['layer']==layer:ax.plot([t['start_mm'][0],t['end_mm'][0]],[t['start_mm'][1],t['end_mm'][1]],color=colors[selected.index(t['net'])] if t['net'] in selected else '#aaaaaa',lw=1.9 if t['net'] in selected else .35,alpha=1 if t['net'] in selected else .5)
 for v in r['vias']:
  ax.add_patch(Circle(v['at_mm'],v['diameter_mm']/2,color=colors[selected.index(v['net'])] if v['net'] in selected else '#cccccc',alpha=.8))
 for x in p['components']:
  for pad in x['pads']:
   if layer in pad['layers'] or '*.Cu' in pad['layers']:ax.add_patch(Circle(pad['at_mm'],min(pad['size_mm'])/2,color=colors[selected.index(pad['net'])] if pad['net'] in selected else '#777777',alpha=.65))
 ax.set(xlim=(8,18.5),ylim=(49,29),aspect='equal',title=layer+' | RP2350 GPIO35–39');ax.grid(alpha=.2)
fig.tight_layout();fig.savefig(out/'reference-gpio.png',dpi=160);plt.close(fig)
b=load(board);g=geometry(items(parse_file(board)));nets=['Net-(J3-Pin_3)','Net-(J3-Pin_4)'];fig,axs=plt.subplots(1,2,figsize=(12,8));
for ax,l in zip(axs,['F.Cu','B.Cu']):
 for z in b.zones:
  for f,fl in zip(z.fills,z.fill_layers):
   if fl==l:
    ax.add_patch(Polygon(list(f.exterior.coords),fc='#E0B66A',ec='none',alpha=.36))
 for t in g['tracks']:
  if t['layer']==l:ax.plot([t['a'][0],t['b'][0]],[t['a'][1],t['b'][1]],color=colors[nets.index(t['net'])] if t['net'] in nets else '#999999',lw=2 if t['net'] in nets else .5)
 for v in g['vias']:ax.add_patch(Circle(v['at'],v['diameter_mm']/2,color=colors[nets.index(v['net'])] if v['net'] in nets else '#bbbbbb',alpha=.8))
 for pad in b.pads:
  if l in pad.layers and pad.geometry is not None:
   for poly in ([pad.geometry] if pad.geometry.geom_type=='Polygon' else pad.geometry.geoms):ax.add_patch(Polygon(list(poly.exterior.coords),fc=colors[nets.index(pad.net)] if pad.net in nets else '#888888',alpha=.8))
 ax.set(xlim=(137.8,149),ylim=(110,88),aspect='equal',title=l+' | J3 pins 3 and 4');ax.grid(alpha=.2)
fig.tight_layout();fig.savefig(out/'target-baseline.png',dpi=160);plt.close(fig)
# Store compact observations, full source geometry stays in catalog.
report={'local_catalog':json.loads((cat/'latest.json').read_text()),'searches':{q:c.search(q,limit=12) for q in ['RP2350','environment sensor','ESP32 C5','QFN RF']},'rp2350':{'source':p['source'],'layers':r['copper_layers'],'gpio_header_count':len(rows),'gpio35_39':[x for x in rows if x['net'] in selected],'ground_fill_mm2':{l:sum(f['area_mm2'] for z in r['zones'] if z['net']=='GND' for f in z['fills'] if f['layer']==l) for l in r['copper_layers']}},'environment_sensor':{'source':ap['source'],'layers':a['copper_layers'],'zone_summary':[{'net':z['net'],'layers':z['layers'],'area_mm2':sum(f['area_mm2'] for f in z['fills'])} for z in a['zones']]},'target':{'board_sha256':hashlib.sha256(board.read_bytes()).hexdigest(),'nets':nets,'vias':[v for v in g['vias'] if v['net'] in nets],'tracks':[t for t in g['tracks'] if t['net'] in nets]}}
(out/'reference-observations.json').write_text(json.dumps(report,indent=2,sort_keys=True)+'\n')
