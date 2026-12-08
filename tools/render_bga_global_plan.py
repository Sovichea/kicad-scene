"""Plot the actual provisional physical channel plan, not fabricated trunks."""
import json,sys
from pathlib import Path
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle,Rectangle
from matplotlib.collections import LineCollection
from kicad_scene.routing.geometry import shape
from itertools import combinations

root=Path(sys.argv[1]);a=json.loads((root/'channel-plan.json').read_text());b=json.loads((root/'channel-reserved.json').read_text());alloc=a['allocations'];timing={k:v for k,v in alloc.items() if v['channels']};colors={'In2.Cu':'#74d4b1','B.Cu':'#84aaff'}
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'figure.facecolor':'#10151d','axes.facecolor':'#171e27','text.color':'#e8eef4','axes.labelcolor':'#bac7d3','xtick.color':'#bac7d3','ytick.color':'#bac7d3'})
fig,axs=plt.subplots(2,2,figsize=(14,10),layout='constrained')
for ax,(ref,lay) in zip(axs.flat,[(r,l) for r in ('U1','U2') for l in ('In2.Cu','B.Cu')]):
    x,y,X,Y=shape(next(p['envelope'] for p in b['parts'] if p['id']==ref)).bounds;ax.set(xlim=(x-3,X+3),ylim=(Y+3,y-3),aspect='equal');ax.add_patch(Rectangle((x,y),X-x,Y-y,fill=False,edgecolor='#718090',lw=1));ax.grid(alpha=.1);ax.set_axisbelow(True);ax.set_title(f'{ref} | {lay}',loc='left',weight='bold');ax.set_xlabel('mm');ax.set_ylabel('mm')
    for p in b['pads']:
        if p['part']==ref:
            ax.add_patch(Circle(p['at'],p['shape'].get('diameter',.38)/2,facecolor='#6b7783',edgecolor='none',alpha=.20))
    for v in b['vias']:
        if x-3<=v['at'][0]<=X+3 and y-3<=v['at'][1]<=Y+3:
            ax.add_patch(Circle(v['at'],v['diameter_mm']/2,facecolor='#c7ac7e' if v['net'].startswith(('GND','VDD')) else '#b8c4d5',edgecolor='none',alpha=.85));ax.add_patch(Circle(v['at'],v['drill_mm']/2,facecolor='#171e27',edgecolor='none'))
    for key,v in timing.items():
        if v['layer']!=lay:continue
        for ch in v['channels']:
            pts=list(ch['anchors'].values());cx=sum(p[0] for p in pts)/len(pts);cy=sum(p[1] for p in pts)/len(pts)
            if not(x-3<=cx<=X+3 and y-3<=cy<=Y+3):continue
            ax.add_collection(LineCollection([[t['a'],t['b']] for t in ch['tracks']],colors=colors[lay],linewidths=[t['width_mm']*7 for t in ch['tracks']],capstyle='round'))
            ax.annotate(key,(cx,cy),xytext=(5,4),textcoords='offset points',fontsize=8,color=colors[lay])
fig.suptitle(f'Prospective BGA escape allocation | {len(timing)} complete timing-bank reservations',fontsize=17,weight='bold');fig.supxlabel('Provisional via and channel copper only; no signal trunks are implied. Gray circles show the projected top-side ball field.');fig.savefig(root/'channel-plan-detail.png',dpi=150);plt.close(fig)
