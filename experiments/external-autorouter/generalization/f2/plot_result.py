"""Plot target geometry; show agent guides separately from router-authored segments."""
import sys,json
from pathlib import Path
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Circle
from kicad_scene.pcb_model import load
from kicad_scene.sexpr import parse_file
from protected_exchange import geometry,items
seed,final,plan,out=map(Path,sys.argv[1:]);p=json.loads(plan.read_text());ids={x['id'] for x in p['authored_guides']};nets=set(p['selected_nets']);g0=geometry(items(parse_file(seed)));fixed={t['id'] for t in g0['tracks']};fig,axs=plt.subplots(1,2,figsize=(10,9))
for ax,board,label in zip(axs,[seed,final],['Agent plan: guide segments','Freerouting: completed corridors']):
 b=load(board);g=geometry(items(parse_file(board)))
 for z in b.zones:
  for poly,layer in zip(z.fills,z.fill_layers):
   if layer=='B.Cu':ax.add_patch(Polygon(list(poly.exterior.coords),fc='#E0B66A',ec='none',alpha=.36))
 for t in g['tracks']:
  if t['layer']!='B.Cu':continue
  color='#D95319' if t['id'] in ids else '#0072BD' if t['id'] not in fixed else '#999999';ax.plot([t['a'][0],t['b'][0]],[t['a'][1],t['b'][1]],color=color,lw=2.5 if t['net'] in nets else .5)
 for v in g['vias']:ax.add_patch(Circle(v['at'],v['diameter_mm']/2,color='#777777',alpha=.65))
 for pad in b.pads:
  if 'B.Cu' in pad.layers and pad.geometry is not None:
   for poly in ([pad.geometry] if pad.geometry.geom_type=='Polygon' else pad.geometry.geoms):ax.add_patch(Polygon(list(poly.exterior.coords),fc='#777777',alpha=.65))
 ax.set(xlim=(137.8,145),ylim=(109,92),aspect='equal',title=label,xlabel='x (mm)',ylabel='y (mm)');ax.grid(alpha=.2)
axs[1].plot([],[],color='#D95319',lw=2.5,label='Agent guides');axs[1].plot([],[],color='#0072BD',lw=2.5,label='Router paths');axs[1].legend(loc='lower right');fig.suptitle('F2 | J3 pins 3 and 4 | B.Cu');fig.tight_layout();fig.savefig(out,dpi=160)
