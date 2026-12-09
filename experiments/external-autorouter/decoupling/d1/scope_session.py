"""Retain only routed session components attached to the four moved pads.
Reject raw via/arc additions in this bounded experiment. No copper synthesized.
Native DRC after exact fixed-input restoration is the independent gate.
"""
from pathlib import Path
import json,sys,math
from benchmark import edit,head,sha
from protected_exchange import geometry,items
from kicad_scene.sexpr import parse_file,parse,value
raw,seed,plan,dst,ledger=map(Path,sys.argv[1:]); d=json.loads(plan.read_text()); g=geometry(items(parse_file(raw))); assert not g['vias'];
selected=set(); paths=[];TOL=.0011
for ref in d['refs']:
    for net,at in d['selected'][ref]['centers'].items():
        todo=[at]; seen=set(); component=set()
        while todo:
            a=todo.pop(); key=tuple(a)
            if key in seen:continue
            seen.add(key)
            for t in g['tracks']:
                if t['net']!=net or t['layer']!='B.Cu' or t['id'] in component:continue
                if min(math.dist(a,t[k]) for k in ('a','b'))<=TOL:
                    component.add(t['id']);todo.extend([t['a'],t['b']])
        assert component and not component&selected, (ref,net,component)
        selected.update(component);paths.append({'ref':ref,'net':net,'new_track_ids':sorted(component)})
assert selected
removed=[]
def one(s):
    if head(s) not in ('segment','via','arc'):return s
    id=value(parse(s),'uuid')
    if id not in selected:removed.append(id);return ''
    return s
dst.write_text(edit(raw.read_text(),one)); assert len(selected)+len(removed)==len(g['tracks']);ledger.write_text(json.dumps({'raw_sha256':sha(raw),'filtered_sha256':sha(dst),'retained_count':len(selected),'discarded_count':len(removed),'paths':paths,'discarded_track_ids':sorted(removed)},indent=2)+'\n')
