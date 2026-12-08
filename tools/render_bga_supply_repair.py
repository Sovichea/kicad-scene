"""Render the supplemental supply path from actual native re-imported copper."""
from pathlib import Path
import json,sys
import matplotlib;matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Circle
from kicad_scene.track_geometry import track_centerline

source,out=map(Path,sys.argv[1:3])
def read(root,name):return json.loads((root/(name+'.json')).read_text())
a=read(source,'power-improved');b=read(out,'power-improved-native');r=read(out,'power-improved')
old={t['id'] for t in a['tracks']};new=[t for t in r['tracks'] if t['id'] not in old]
def key(t):return (t['net'],t['layer'],tuple(sorted(tuple(round(x,6) for x in t[k]) for k in ('a','b'))),round(t['width_mm'],6))
keys={key(t) for t in new};traces=[t for t in b['tracks'] if key(t) in keys];assert len(traces)==len(new)
fig,ax=plt.subplots(figsize=(12,8),layout='constrained');fig.patch.set_facecolor('#111722');ax.set_facecolor('#1a2330');ax.set_aspect('equal')
for t in b['tracks']:
    if t['layer']!='B.Cu':continue
    x,y=track_centerline(t).xy;highlight=key(t) in keys
    ax.plot(x,y,color='#c6a4ef' if highlight else '#657b96',lw=2.6 if highlight else 1.2,alpha=1 if highlight else .35,zorder=4 if highlight else 2,solid_capstyle='round')
for v in b['vias']:
    x,y=v['at'];ax.add_patch(Circle((x,y),v['diameter_mm']/2,facecolor='#b2a3ca' if v['net']=='VDD_1V8' else '#708092',edgecolor='none',alpha=.8,zorder=3));ax.add_patch(Circle((x,y),v['drill_mm']/2,facecolor='#1a2330',edgecolor='none',zorder=4))
xs=[v for t in traces for v in (t['a'][0],t['b'][0])];ys=[v for t in traces for v in (t['a'][1],t['b'][1])];ax.set_xlim(min(xs)-4,max(xs)+4);ax.set_ylim(max(ys)+4,min(ys)-4)
from collections import Counter
ends=Counter(tuple(t[k]) for t in traces for k in ('a','b'));assert len([v for v,n in ends.items() if n==1])==2
for p in [v for v,n in ends.items() if n==1]:
    ax.scatter(*p,facecolors='none',edgecolors='#f2db98',s=130,lw=2,zorder=6);ax.annotate('Existing via',p,xytext=(12,12),textcoords='offset points',color='#f2db98',fontsize=10,arrowprops={'arrowstyle':'-','color':'#f2db98'})
ax.set_title('VDD_1V8 | supplemental B.Cu connection',color='#edf2f7',loc='left',fontsize=17,fontweight='bold',pad=15);ax.set_xlabel('Actual native copper • 0.15 mm track • 39.184 mm • no additional vias',color='#d2dbe8');ax.set_ylabel('mm',color='#d2dbe8');ax.tick_params(colors='#b7c7d9');ax.grid(alpha=.12);fig.savefig(out/'supply-repair-detail.png',dpi=160)
