"""Agent-authored two-net corridor plan. Reuse fixed native front escapes and vias."""
import sys,json,shutil,uuid
from pathlib import Path
from benchmark import edit,head,sha,metrics,write
from protected_exchange import items
from kicad_scene.sexpr import parse,parse_file,value
NETS=['Net-(J3-Pin_3)','Net-(J3-Pin_4)']
# Distinct lanes on opposite sides of J3-Pin_2; keep east of lane 4 clear for +3V3 spine.
GUIDES={NETS[0]:[[[140.6,94.6],[139.8,95.4]],[[139.61,104.58],[138.5,103.47]],[[138.5,103.47],[138.5,102.9]]],NETS[1]:[[[141.05,93.9],[141.05,94.35]],[[141.05,94.35],[141.12,94.42]],[[139.61,107.12],[140.78,105.95]],[[140.78,105.95],[140.78,104.9]]]}
def plan(src,dst,report):
 shutil.copytree(src.parent,dst,ignore=shutil.ignore_patterns('*.kicad_prl','*.lck','~*'));b=dst/src.name;removed=[]
 def change(s):
  k=head(s)
  if k=='segment':
   n=parse(s)
   if value(n,'net') in NETS and value(n,'layer')=='B.Cu':removed.append(value(n,'uuid'));return ''
  if k=='zone':return edit(s,lambda x:'' if head(x) in ('filled_polygon','fill_segments') else x)
  return s
 text=edit(src.read_text(),change);blocks=[];authored=[]
 for net,paths in GUIDES.items():
  for a,c in paths:
   uid=str(uuid.uuid5(uuid.NAMESPACE_URL,f'kicad-scene/f2/{net}/{a}/{c}'));blocks.append(f'(segment (start {a[0]} {a[1]}) (end {c[0]} {c[1]}) (width 0.15) (layer "B.Cu") (net "{net}") (uuid "{uid}"))');authored.append({'id':uid,'net':net,'a':a,'b':c,'layer':'B.Cu','width_mm':.15})
 b.write_text(text.rstrip()[:-1]+'\n'+'\n'.join(blocks)+'\n)\n');write(report,{'source_sha256':sha(src),'selected_nets':NETS,'removed_ids':sorted(removed),'authored_guides':authored,'seed_sha256':sha(b),'policy':'B.Cu only for new geometry, retain all existing F escapes and vias, no new vias, preserve west edge and inboard +3V3 spine','metrics':metrics(parse_file(b))})
if __name__=='__main__':plan(*map(Path,sys.argv[1:]))
