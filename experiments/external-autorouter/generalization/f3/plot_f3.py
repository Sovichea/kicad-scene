"""Review actual target paths with distinct agent and router geometry."""
import sys,json
from pathlib import Path
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Circle
from kicad_scene.pcb_model import load
from kicad_scene.sexpr import parse_file
from protected_exchange import geometry,items
base,seed,final,plan,out=map(Path,sys.argv[1:]);p=json.loads(plan.read_text());ids={x['id'] for x in p['authored_guides']};nets=set(p['selected_nets']);fixed={t['id'] for t in geometry(items(parse_file(seed)))['tracks']};fig,axs=plt.subplots(1,3,figsize=(12,11))
for ax,board,label in zip(axs,[base,seed,final],['F2 parent','Agent plan','Router completion']):
 b=load(board);g=geometry(items(parse_file(board)))
 for z in b.zones:
  for poly,layer in zip(z.fills,z.fill_layers):
   if layer=='In2.Cu':ax.add_patch(Polygon(list(poly.exterior.coords),fc='#a3c6a8',ec='none',alpha=.22))
 for t in g['tracks']:
  if t['layer']!='In2.Cu':continue
  color=('#0072BD' if t['net'] in nets else '#999999') if board==base else '#D95319' if t['id'] in ids else '#0072BD' if t['id'] not in fixed else '#999999';ax.plot(*zip(t['a'],t['b']),color=color,lw=2 if t['net'] in nets else .6)
 for v in g['vias']:ax.add_patch(Circle(v['at'],v['diameter_mm']/2,color='#777777',alpha=.65))
 for pad in b.pads:
  if 'In2.Cu' in pad.layers and pad.geometry is not None:
   for poly in ([pad.geometry] if pad.geometry.geom_type=='Polygon' else pad.geometry.geoms):ax.add_patch(Polygon(list(poly.exterior.coords),fc='#777777',alpha=.65))
 for pin in [5,7,8,9]:ax.text(138,102.04+2.54*(pin-2),str(pin),fontsize=9,ha='left',va='center')
 ax.set(xlim=(137.8,146.3),ylim=(121,91.5),aspect='equal',title=label,xlabel='x (mm)',ylabel='y (mm)');ax.grid(alpha=.15)
axs[2].plot([],[],color='#D95319',lw=2,label='Agent guides');axs[2].plot([],[],color='#0072BD',lw=2,label='Router paths');axs[2].legend(loc='lower right',fontsize=8);fig.suptitle('F3 | J3 pins 5, 7, 8, 9 | In2.Cu');fig.tight_layout();fig.savefig(out,dpi=160)
