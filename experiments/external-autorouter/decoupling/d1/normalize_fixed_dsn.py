"""Remove only zero-length DSN wires from the fixed-wiring export.
Native objects remain intact; the existing protected exchange checks both directions.
"""
import sys,json
from pathlib import Path
from benchmark import edit,head
from kicad_scene.sexpr import parse,child,value
src,dst,ledger=map(Path,sys.argv[1:]);s=src.read_text();i=s.index('  (wiring\n');end=s.rfind(')');wire=s[i:end].strip();removed=[]
def one(block):
    if head(block)!='wire':return block
    n=parse(block);p=child(n,'path');points=[(float(p[i]),float(p[i+1])) for i in range(3,len(p),2)]
    if len(set(points))==1:
        removed.append({'net':value(n,'net'),'layer':p[1],'width_um':p[2],'points_um':points});return ''
    if any(a==b for a,b in zip(points,points[1:])):raise ValueError('Mixed degenerate and nondegenerate path requires review')
    return block
out=s[:i]+'  '+edit(wire,one)+'\n'+s[end:];dst.write_text(out);ledger.write_text(json.dumps({'removed_zero_length_wires':removed,'count':len(removed)},indent=2)+'\n')
