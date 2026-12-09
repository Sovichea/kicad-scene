"""Inspect source geometry, not heuristic pattern labels; render functional-group routing."""
import argparse, hashlib, json
from collections import Counter
from pathlib import Path
from kicad_scene_reference.catalog import Catalog
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle
SELECTIONS=[
 ('olimex-a20-can',['U1','CAN1','C1','C2'],['/CANH','/CANL'],'CAN transceiver to connector'),
 ('antmicro-environment-sensor',['J1','D5','R3','R4','U1'],['/USB_D_P','/USB_D_N'],'USB-C / ESD / controller'),
 ('antmicro-poe-usb-c-pd-converter',['J3','U10','U5'],['/FTDI/D+','/FTDI/D-'],'USB-C alternative'),
 ('olimex-rp2350-pico2-bb48',['U2','C22','L2','R13','R14'],['/SW1','Net-(U2-FB)'],'Buck switch and feedback'),
 ('olimex-esp32-c5-evb',['U4','R9','R10','R3','C5'],['Net-(U4-IO13{slash}GPIO13{slash}USB_D-{slash}SDIO_DATA3)','Net-(U4-IO14{slash}GPIO14{slash}USB_D+{slash}SDIO_DATA2)'],'Module USB escape')]
# Git blob IDs retrieved from the current r2 remote tree. Older package data is
# acceptable only for the byte-identical artifacts used here, never all patterns.
REMOTE={
'olimex-a20-can':('2020c91236415722b5e92937a9f822229d42f81f','bb2ed79d92bda87026e02665db904899ecaad42f'),
'antmicro-environment-sensor':('0225adfa38908148e42bc9b22448b7ee75867e3e','75536738e3513f35cffb4534548ef12fbcb9e2b8'),
'antmicro-poe-usb-c-pd-converter':('0a3cb71cda38798704e2557efe61cb311a95d0ef','c9e3e1463dff6ae183e46c7927aef83edf10522f'),
'olimex-rp2350-pico2-bb48':('3c056e1fb7bd11d7bf26b8a989ed28ea5606f707','7ab005b2e40fc385d1cb5557acc39a418eca3b9d'),
'olimex-esp32-c5-evb':('0413ae9e324d4fe1279b4313f93d3bc8babb0c7d','09dab33b9abda835f686b6c9d7bd6768dde7f024')}
def git_blob(p):
 b=p.read_bytes();return hashlib.sha1(f'blob {len(b)}\0'.encode()+b).hexdigest()
def review(cat,out):
 c=Catalog(cat);latest=json.loads((cat/'latest.json').read_text());root=cat/Path(latest['catalog']).parent
 assert git_blob(root/'search.json.br')=='5bbde131031a325c0bcf03ff342a4ae9cc96b5ff'
 searches={q:[h['id'] for h in c.search(q,limit=8)] for q in ['CC1101','ESP32-H2','ESP32','GNSS','GPS','CAN','switching converter','USB','RF','QFN']}
 rows=[];fig,axs=plt.subplots(len(SELECTIONS),2,figsize=(12,17))
 for i,(bid,refs,nets,label) in enumerate(SELECTIONS):
  ids={kind:git_blob(root/'boards'/bid/(kind+'.json.br')) for kind in ('placement','routing')};assert tuple(ids.values())==REMOTE[bid]
  p,r=c.placement(bid),c.routing(bid);cs={x['reference']:x for x in p['components']};members=[cs[x] for x in refs];points=[q['at_mm'] for x in members for q in x['pads']];lo=[min(x[k] for x in points)-2 for k in range(2)];hi=[max(x[k] for x in points)+2 for k in range(2)];colors=['#0072BD','#D95319']
  rows.append({'board':bid,'source':p['source'],'geometry_git_blobs':ids,'layers':r['copper_layers'],'components':[{'ref':x['reference'],'value':x['value'],'origin_mm':x['origin_mm'],'side':x['side']} for x in members], 'nets':[{'net':n,'segments':sum(t['net']==n for t in r['tracks']),'layers':dict(Counter(t['layer'] for t in r['tracks'] if t['net']==n)),'vias':sum(v['net']==n for v in r['vias']),'length_mm':round(sum(t['length_mm'] for t in r['tracks'] if t['net']==n),6),'widths_mm':sorted({t['width_mm'] for t in r['tracks'] if t['net']==n})} for n in nets]})
  for ax,layer in zip(axs[i],['F.Cu','B.Cu']):
   for t in r['tracks']:
    if t['layer']!=layer:continue
    color=colors[nets.index(t['net'])] if t['net'] in nets else '#aaaaaa';ax.plot([t['start_mm'][0],t['end_mm'][0]],[t['start_mm'][1],t['end_mm'][1]],color=color,lw=1.8 if t['net'] in nets else .35,alpha=.95 if t['net'] in nets else .3)
   for v in r['vias']:
    if lo[0]<=v['at_mm'][0]<=hi[0] and lo[1]<=v['at_mm'][1]<=hi[1]: ax.add_patch(Circle(v['at_mm'],v['diameter_mm']/2,fc=colors[nets.index(v['net'])] if v['net'] in nets else '#999999',alpha=.7))
   for x in p['components']:
    for q in x['pads']:
     if layer in q['layers'] or '*.Cu' in q['layers']:
      if lo[0]<=q['at_mm'][0]<=hi[0] and lo[1]<=q['at_mm'][1]<=hi[1]:ax.add_patch(Circle(q['at_mm'],min(q['size_mm'])/2,fc=colors[nets.index(q['net'])] if q['net'] in nets else '#777777',alpha=.6))
   for x in members:ax.text(*x['origin_mm'],x['reference'],ha='center',va='center',fontsize=8,bbox={'fc':'white','alpha':.8,'ec':'none'})
   ax.set(xlim=(lo[0],hi[0]),ylim=(hi[1],lo[1]),aspect='equal',title=f'{label} | {layer}',xlabel='mm',ylabel='mm');ax.grid(alpha=.2)
 fig.tight_layout();fig.savefig(out/'reference-geometry.png',dpi=140);plt.close(fig)
 (out/'reference-observations.json').write_text(json.dumps({'local_catalog':latest,'current_remote_revision':'2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2','current_catalog_id':'365aa9c7ee0b57f2ee235469a60654970f07857cd73aa94334048407bf8bfa85','current_package_id':'a8148e0a3e4d8df7d8370294bb1a0d0899eb8f4d09f3e0a329a7a052ac0b7264','search_index_blob':'5bbde131031a325c0bcf03ff342a4ae9cc96b5ff','searches':searches,'selected':rows},indent=2,sort_keys=True)+'\n')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('cat',type=Path);p.add_argument('out',type=Path);a=p.parse_args();review(a.cat,a.out)
