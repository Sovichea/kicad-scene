"""Draw actual placed native footprint bounding boxes and pad centers for review."""
import json,sys,matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from pathlib import Path
G=json.load(open(sys.argv[1]));fig,ax=plt.subplots(figsize=(15,11));groups=sorted(set(v['sheet'] for v in G.values()));colors=dict(zip(groups,plt.cm.tab10.colors))
for r,f in G.items():
 x,y,_=f['at'];l,t,h,b=f['bbox'];c=colors[f['sheet']]; ax.add_patch(Rectangle((x+l,y+t),h-l,b-t,facecolor=c,alpha=.22,edgecolor='black',linewidth=.6));ax.text(x,y,r,ha='center',va='center',fontsize=7 if not f['locked'] else 10,fontweight='bold' if f['locked'] else 'normal');
 for p in f['pads']: ax.plot(x+p['xy'][0],y+p['xy'][1],'.',color=c,ms=2.3)
l,t,r,b=json.loads(sys.argv[3]);ax.add_patch(Rectangle((l,t),r-l,b-t,fill=False,lw=1.7));ax.set_aspect('equal');ax.autoscale_view();ax.invert_yaxis();ax.set_xlabel('X (mm)');ax.set_ylabel('Y (mm)');ax.set_title('Front-side placement candidate | locked anchors unchanged');ax.grid(alpha=.17);fig.tight_layout();fig.savefig(sys.argv[2],dpi=160);fig.savefig(str(Path(sys.argv[2]).with_suffix('.svg')));plt.close(fig)
