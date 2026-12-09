"""Retain only explicit GPIO SES objects; reuse protected native merge."""
import argparse,json,shutil
from pathlib import Path
from benchmark import edit,head,spans,sha,strip_routes
from protected_exchange import merge
from kicad_scene.sexpr import parse,value

def scope(seed,raw,plan,dest,ledger):
    selected=set(json.loads(plan.read_text())['selected_nets']); keep=[]; discarded=[]
    text=raw.read_text()
    for a,b in spans(text):
        block=text[a:b]
        if head(block) not in ('segment','via','arc'):continue
        node=parse(block);net=value(node,'net'); uid=value(node,'uuid')
        if net in selected:keep.append(block)
        else:discarded.append({'id':uid,'net':net,'type':head(block)})
    if not keep: raise ValueError('Empty scoped session')
    # Keep source geometry and project, not the project defaults rewritten by native SES import.
    shutil.copytree(seed.parent,dest,ignore=shutil.ignore_patterns('*.kicad_prl','*.lck','~*'))
    scoped=ledger.with_suffix('.scoped.kicad_pcb');text=strip_routes(seed.read_text())
    scoped.write_text(text.rstrip()[:-1]+'\n'+'\n'.join(keep)+'\n)\n')
    result=merge(seed,scoped,dest/seed.name)
    report={'seed_sha256':sha(seed),'raw_sha256':sha(raw),'selected_nets':sorted(selected),'retained_objects':len(keep),'discarded_objects':discarded,'merge':result}
    ledger.write_text(json.dumps(report,indent=2,sort_keys=True)+'\n');return report
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('seed',type=Path);p.add_argument('raw',type=Path);p.add_argument('plan',type=Path);p.add_argument('dest',type=Path);p.add_argument('ledger',type=Path);a=p.parse_args();scope(a.seed,a.raw,a.plan,a.dest,a.ledger)
