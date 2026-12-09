"""Agent-authored four-net In2 corridor plan; existing staggered F escape vias retained."""
import sys,shutil,uuid,json
from pathlib import Path
from benchmark import edit,head,sha,metrics,write
from kicad_scene.sexpr import parse,parse_file,value
# B.Cu transfer rejected: 0.47 mm between U1C via center and J3.4 centerline,
# requiring 0.675 mm for .25 + .075 existing copper radii + .15 track width + 2*.10 mm clearance.
# Keep the In2 fallback, ordered four lanes. Independent guides leave gaps to geometric router.
LAYER='In2.Cu'
GUIDES={
 5:[[(141.5,93.3),(141.5,95.1)],[(142.10,103.2),(142.10,106.60)],[(139.61,109.66),(140.65,108.62)]],
 8:[[(143.865,92.7),(142.065,94.5)],[(142.40,103.2),(142.40,111.00),(139.70,113.70),(139.0,113.70),(138.58,114.12),(138.58,116.25),(139.61,117.28)]],
 7:[[(145.065,92.3),(144.615,92.75),(144.615,93.4),(142.98,95.035),(142.98,101.9),(142.80,102.08),(142.80,110.95)],[(139.61,114.74),(140.6,113.75)]],
 9:[[(145.065,93.1),(145.065,93.65)],[(143.20,103.2),(143.20,115.9)],[(139.61,119.82),(140.6,118.83)]]
}
NETS=[f'Net-(J3-Pin_{i})' for i in GUIDES]
def plan(src,dst,report):
 shutil.copytree(src.parent,dst,ignore=shutil.ignore_patterns('*.kicad_prl','*.lck','~*'));b=dst/src.name;removed=[]
 def change(s):
  if head(s)=='segment':
   n=parse(s)
   if value(n,'net') in NETS and value(n,'layer')==LAYER:removed.append(value(n,'uuid'));return ''
  if head(s)=='zone':return edit(s,lambda x:'' if head(x) in ('filled_polygon','fill_segments') else x)
  return s
 text=edit(src.read_text(),change);blocks=[];authored=[]
 for pin,paths in GUIDES.items():
  net=f'Net-(J3-Pin_{pin})'
  for path in paths:
   for a,c in zip(path,path[1:]):
    uid=str(uuid.uuid5(uuid.NAMESPACE_URL,f'kicad-scene/f3/{net}/{a}/{c}'));blocks.append(f'(segment (start {a[0]} {a[1]}) (end {c[0]} {c[1]}) (width 0.15) (layer "{LAYER}") (net "{net}") (uuid "{uid}"))');authored.append({'id':uid,'net':net,'a':list(a),'b':list(c),'layer':LAYER,'width_mm':.15})
 b.write_text(text.rstrip()[:-1]+'\n'+'\n'.join(blocks)+'\n)\n');write(report,{'source_sha256':sha(src),'selected_nets':NETS,'removed_ids':sorted(removed),'authored_guides':authored,'seed_sha256':sha(b),'policy':'In2.Cu only, existing F.Cu escapes and all vias fixed. Four ordered trunks between power/ground vias; J3.8 approaches around west of J3.7. B.Cu transfer rejected due bottleneck and protected +3V3 spine. No new vias.','metrics':metrics(parse_file(b))})
if __name__=='__main__':plan(*map(Path,sys.argv[1:]))
