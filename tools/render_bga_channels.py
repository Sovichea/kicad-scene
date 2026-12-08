"""Highlight the recovered LINK_12 route using native imported geometry."""
from pathlib import Path
import json,sys
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from matplotlib.lines import Line2D
from kicad_scene.routing.geometry import shape
from kicad_scene.track_geometry import track_copper

p=Path(sys.argv[1]);b=json.loads((p/'power-improved-native.json').read_text());r=json.loads((p/'LINK_12-channel-report.json').read_text())
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.facecolor':'#171e27','figure.facecolor':'#10151d','text.color':'#e8eef4','axes.labelcolor':'#bac7d3','xtick.color':'#bac7d3','ytick.color':'#bac7d3'})
fig,axs=plt.subplots(2,2,figsize=(14,9),layout='constrained',gridspec_kw={'height_ratios':[1,1.8]});ax=axs[0,0];axs[0,1].remove();ax.remove();ax=fig.add_subplot(axs[0,0].get_gridspec()[0,:])
colors={0:'#7fcae6',1:'#d9be7d'}
def polygon(ax,g,c,alpha=1,zorder=3):
    for h in getattr(g,'geoms',[g]):
        if h.geom_type=='Polygon':
            x,y=h.exterior.xy;ax.fill(x,y,color=c,alpha=alpha,zorder=zorder,linewidth=0)
def draw(ax,limits,title):
    ax.set(xlim=limits[:2],ylim=limits[2:],aspect='equal');ax.grid(alpha=.1);ax.set_axisbelow(True);ax.set_title(title,loc='left',fontsize=13,weight='bold');ax.set_xlabel('mm');ax.set_ylabel('mm');
    for p in b['parts']:
        if p['id'].startswith('U'):polygon(ax,shape(p['envelope']),'#415367',.25,0)
    for t in b['tracks']:
        if t['layer']!='B.Cu':continue
        active=t['net'].startswith('LINK_12_');col=colors[int(t['net'].split('_')[2])] if active else '#596776';polygon(ax,track_copper(t),col,1 if active else .5,4 if active else 2)
    for v in b['vias']:
        active=v['net'].startswith('LINK_12_');x,y=v['at'];col='#d4deee' if active else '#687687';ax.add_patch(Circle((x,y),v['diameter_mm']/2,facecolor=col,edgecolor='#141923',lw=.5,zorder=5));ax.add_patch(Circle((x,y),v['drill_mm']/2,facecolor='#151b23',edgecolor='none',zorder=6))
    for t in b['tracks']:
        if t['layer']=='B.Cu' and t['net'].startswith('LINK_12_') and t['width_mm']<.149:
            ax.plot([t['a'][0],t['b'][0]],[t['a'][1],t['b'][1]],color='#ff9e89',lw=1.5,zorder=7,solid_capstyle='round')
    for sp in ax.spines.values():sp.set_color('#52616f')
draw(ax,(16,57,31.8,39.3),'LINK_12 | B.Cu trunk and two endpoint escape banks');ax.legend(handles=[Line2D([0],[0],color=colors[0],lw=3,label='Pair 0'),Line2D([0],[0],color=colors[1],lw=3,label='Pair 1'),Line2D([0],[0],color='#ff9e89',lw=2,label='0.10 mm neck-down highlight')],ncol=3,loc='lower left',facecolor='#171e27',labelcolor='#e8eef4');draw(axs[1,0],(17.4,22.7,33.5,38.3),'U1 third-row exit | 0.8 mm neck-down');draw(axs[1,1],(49.7,55.7,33.5,38.3),'U2 third-row entry | 0.8 mm neck-down');fig.suptitle('Recovered timing group | actual native copper, B.Cu',fontsize=19,weight='bold');fig.savefig(p/'link12-channel-detail.png',dpi=175);plt.close(fig)
