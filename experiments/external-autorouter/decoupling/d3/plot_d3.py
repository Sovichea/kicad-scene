"""Native bottom copper comparison: U1 balls shown in projection only."""
import sys,json
from pathlib import Path
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Rectangle,Circle
from matplotlib.collections import PatchCollection,LineCollection
from matplotlib.lines import Line2D

def read(p):return json.loads(Path(p).read_text())
a,b,p,q,out=sys.argv[1:]; gs=[read(a),read(b)];ps=[read(p),read(q)];refs={'C16','C19','C25'};colors={'+3V3':'#c23c36','GND':'#237f78'}
fig,axs=plt.subplots(1,2,figsize=(14,8),layout='constrained');fig.patch.set_facecolor('white');
for ax,g,poses,title in zip(axs,gs,ps,['D1 | baseline','D3 | three more capacitors']):
 ax.set_aspect('equal');ax.set_xlim(130,160);ax.set_ylim(108,77);ax.set_title(title,loc='left',fontsize=14,fontweight='bold');ax.set_xlabel('Board x (mm)');ax.set_ylabel('Board y (mm)');ax.grid(alpha=.15)
 x,y,X,Y=poses['U1']['courtyard_bbox'];ax.add_patch(Rectangle((x,y),X-x,Y-y,facecolor='#eef4f9',edgecolor='#4c7da8',linestyle='--',linewidth=1.2));ax.text(x+.25,y+.3,'U1 front footprint projection',color='#325e87',fontsize=8,va='top')
 ts=[t for t in g['tracks'] if t['layer']=='B.Cu'];ax.add_collection(LineCollection([[t['a'],t['b']] for t in ts],colors='#aab0b7',linewidths=.6,alpha=.75,zorder=2))
 vv=[v for v in g['vias'] if 'B.Cu' in v['layers']];ax.add_collection(PatchCollection([Circle(v['at'],v['diameter_mm']/2) for v in vv],facecolor=[colors.get(v['net'],'#89919a') for v in vv],edgecolor='none',alpha=.65,zorder=3))
 for pad in g['pads']:
  if pad['part']=='U1' and pad['net'] in colors:ax.plot(*pad['at'],marker='x',markersize=3,color=colors[pad['net']],alpha=.8,zorder=4)
  if 'B.Cu' not in pad['layers']:continue
  if not (130<=pad['at'][0]<=160 and 77<=pad['at'][1]<=108):continue
  selected=pad['part'] in refs;ax.add_patch(Polygon(pad['shape']['outer'],facecolor=colors.get(pad['net'],'#747d86') if selected else '#b5bbc1',edgecolor='none',alpha=.95 if selected else .5,zorder=5 if selected else 3))
 for r in sorted(refs):
  pose=poses[r]; x,y,X,Y=pose['courtyard_bbox'];ax.add_patch(Rectangle((x,y),X-x,Y-y,facecolor='none',edgecolor='#23272d',linewidth=1.7,zorder=6)); ax.annotate(r,pose['at'],xytext=(8,-18),textcoords='offset points',color='#16191d',fontsize=11,fontweight='bold',bbox={'fc':'white','ec':'none','alpha':.9,'pad':1.5},arrowprops={'arrowstyle':'-','color':'#222'},zorder=8)
 if title.startswith('D3'):
  old={t['id'] for t in gs[0]['tracks']};ts=[t for t in g['tracks'] if t['id'] not in old];ax.add_collection(LineCollection([[t['a'],t['b']] for t in ts],colors=[colors[t['net']] for t in ts],linewidths=2.2,zorder=7,capstyle='round'))
fig.suptitle('STM32H750 experiment D3 | backside copper, equal scale',fontsize=18,fontweight='bold');fig.legend(handles=[Line2D([0],[0],color=colors['+3V3'],lw=2,label='+3V3'),Line2D([0],[0],color=colors['GND'],lw=2,label='GND'),Line2D([0],[0],color='#aab0b7',lw=2,label='Existing bottom routing'),Line2D([0],[0],marker='x',color='#555',linestyle='None',label='Front power/ground ball projection')],loc='outside lower center',ncol=4,frameon=False);fig.savefig(out,dpi=160);plt.close(fig)
