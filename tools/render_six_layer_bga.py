"""Render physical copper from the native KiCad round-trip, not a concept diagram."""
from pathlib import Path
import json,sys,math
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.path import Path as MPath
from matplotlib.patches import PathPatch,Rectangle,Circle
from matplotlib.lines import Line2D
from shapely.geometry.polygon import orient
from kicad_scene.routing.geometry import shape
from kicad_scene import pcb_model,zone_fill
from kicad_scene.track_geometry import track_copper
import numpy as np
root=Path(sys.argv[1]); b=json.loads((root/'power-improved-native.json').read_text()); report=json.loads((root/'timing-reports.json').read_text()); audit=json.loads((root/'power-improved-native-audit.json').read_text()); baseline=json.loads((root/'baseline.json').read_text());
stored=pcb_model.load(root/'power-improved.kicad_pcb')
plt.rcParams.update({'font.family':'DejaVu Sans','font.size':11,'axes.facecolor':'#171e27','figure.facecolor':'#10151d','text.color':'#e8eef4','axes.labelcolor':'#bac7d3','xtick.color':'#bac7d3','ytick.color':'#bac7d3'})
colors={'F.Cu':'#ed796c','In2.Cu':'#7acfae','B.Cu':'#88a8ee','In1.Cu':'#558d79','In3.Cu':'#d8a964','In4.Cu':'#558d79'}
rail={'GND':'#609b83','VDD_1V0':'#dba35d','VDD_1V8':'#a38bd3','VDD_3V3':'#76b8db'}
def draw(ax,g,color,alpha=1,z=2,edge='none',lw=.5):
    for p in getattr(g,'geoms',[g]):
        if p.geom_type!='Polygon':continue
        p=orient(p,sign=1.0);rings=[p.exterior,*p.interiors];vs=[];cs=[]
        for r in rings:
            v=np.asarray(r.coords);vs.extend(v);cs.extend([MPath.MOVETO]+[MPath.LINETO]*(len(v)-2)+[MPath.CLOSEPOLY])
        ax.add_patch(PathPatch(MPath(vs,cs),facecolor=color,edgecolor=edge,linewidth=lw,alpha=alpha,zorder=z))
def setup(ax,lim=None):
    x,y,X,Y=(0,0,76,47) if lim is None else lim;ax.set(xlim=(x,X),ylim=(Y,y),aspect='equal');ax.tick_params(labelsize=8,length=3);ax.grid(alpha=.08);ax.set_axisbelow(True)
    for sp in ax.spines.values():sp.set_color('#52616f')
def plot(ax,layers,lim=None,showlabels=True,planes=False):
    setup(ax,lim)
    for k in b['parts']:
        if k['id'].startswith('U'):
            draw(ax,shape(k['envelope']),'#465362',.26,1,edge='#768494');
            if showlabels:
                x,y=k['origin'];ax.text(x,y,k['id'],ha='center',va='center',fontsize=10,weight='bold',zorder=6,color='#f6f1d8',bbox=dict(facecolor='#202a35',alpha=.8,edgecolor='none',pad=2))
    for z in stored.zones:
        if not z.is_keepout and planes:
            for l in layers:
                g=zone_fill._union([f for f,fl in zip(z.fills,z.fill_layers) if fl==l])
                if g is not None and not g.is_empty:draw(ax,g.simplify(.008,preserve_topology=True),rail.get(z.net,'#568b72'),.65,1)
    for k in b['keepouts']:
        if set(k['layers'])&set(layers):draw(ax,shape(k['shape']),'#a95e61',.22,2,edge='#bc8b87')
    if 'F.Cu' in layers:
        for p in b['pads']:draw(ax,shape(p['shape']),'#c0a778' if p['net'] else '#586570',.9,3)
    for t in b['tracks']:
        if t['layer'] in layers:draw(ax,track_copper(t),rail.get(t['net'],colors[t['layer']]),1,4)
    for v in b['vias']:
        if not set(v['layers'])&set(layers):continue
        x,y=v['at'];ax.add_patch(Circle((x,y),v['diameter_mm']/2,facecolor=rail.get(v['net'],'#d9dde7'),edgecolor='#141923',lw=.3,zorder=5));ax.add_patch(Circle((x,y),v['drill_mm']/2,facecolor='#141923',edgecolor='none',zorder=6))
fig,ax=plt.subplots(figsize=(14,9),layout='constrained');plot(ax,['F.Cu','In2.Cu','B.Cu']);ax.set_title('Six-layer BGA stress fixture | actual routed signal copper',loc='left',weight='bold',fontsize=17,pad=15);ax.set_xlabel('mm | '+str(sum(r['status']=='accepted' for r in report.values()))+' of '+str(len(report))+' timing groups accepted; unresolved connections are not drawn as copper');ax.set_ylabel('mm');ax.legend(handles=[Line2D([0],[0],color=colors[n],lw=3,label=n) for n in ['F.Cu','In2.Cu','B.Cu']]+[Line2D([0],[0],color='#d9dde7',marker='o',ls='',label='Through via')],loc='lower left',facecolor='#171e27',labelcolor='#e8eef4',ncol=4);fig.savefig(root/'six-layer-overview.png',dpi=170);plt.close(fig)
fig,axs=plt.subplots(3,2,figsize=(15,14),layout='constrained');fig.suptitle('Six copper layers | native re-imported geometry',weight='bold',fontsize=20)
for ax,l in zip(axs.flat,b['layers']):
    plot(ax,[l],planes=True);ax.set_title(l+' | '+('GND reference plane' if l in ['In1.Cu','In4.Cu'] else '3 power polygons' if l=='In3.Cu' else 'signal copper'),loc='left',weight='bold',fontsize=12)
fig.savefig(root/'six-layer-stack.png',dpi=155);plt.close(fig)
fig,axs=plt.subplots(1,2,figsize=(14,7),layout='constrained');fig.suptitle('BGA breakout | actual interstitial through vias and routed copper',weight='bold',fontsize=17);plot(axs[0],['F.Cu'],(7,23,23,39),False);axs[0].set_title('U1 top-side dogbones',loc='left');plot(axs[1],['F.Cu','In2.Cu','B.Cu'],(50,23,65,39),False);axs[1].set_title('U2 overlapping signal layers',loc='left');fig.savefig(root/'bga-fanout-detail.png',dpi=180);plt.close(fig)
print('rendered')
