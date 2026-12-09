"""Copy native project and remove only the explicitly planned four leaf objects."""
import sys,json
from pathlib import Path
from benchmark import copy_native,edit,head
from kicad_scene.sexpr import parse,value
src,plan,dest,moves=map(Path,sys.argv[1:]);d=json.loads(plan.read_text());b=copy_native(src,dest);ids={i for v in d['removed_copper'].values() for i in v};removed=[]
def one(s):
 if head(s) in ('segment','via','arc') and value(parse(s),'uuid') in ids:
  removed.append(value(parse(s),'uuid'));return ''
 return s
b.write_text(edit(b.read_text(),one));assert set(removed)==ids and len(removed)==len(ids)
moves.write_text(json.dumps({r:{'at':q['at'],'angle':q['angle']} for r,q in d['selected'].items()},indent=2)+'\n')
