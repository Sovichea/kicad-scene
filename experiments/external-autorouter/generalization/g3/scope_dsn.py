"""Split net classes for scoped external routing without changing pin assignments.

Run with the existing experimental benchmark helper and kicad_scene on PYTHONPATH.
This partitions the exchange only; downstream fixed-copper verification,
explicit net scope and native DRC remain mandatory.
"""
import json, copy
from benchmark import edit, sha
from kicad_scene.sexpr import parse, child_all, tag

def form(n):
    return '('+' '.join(form(x) if isinstance(x,list) else (x if i==0 or x.replace(".", "", 1).isdigit() else json.dumps(x,ensure_ascii=False)) for i,x in enumerate(n))+')'

def scope(src,dst,selected,overrides):
    s=src.read_text();a=s.index('  (network\n');b=s.index('  (wiring\n',a);nw=parse(s[a:b]);found={x[1] for x in child_all(nw,'net')};assert selected<=found,selected-found
    deferred=[];active=[];entries=[]
    def change(raw):
        n=parse(raw)
        if tag(n)!='class':return raw
        names=[x for x in n[2:] if isinstance(x,str)];rules=[x for x in n[2:] if isinstance(x,list)];groups={}
        for name in names:
            key=('active' if name in selected else 'deferred',tuple(sorted(overrides.get(name,{}).items())) if name in selected else ())
            groups.setdefault(key,[]).append(name)
        result=[]
        for (kind,ov),nets in groups.items():
            ident=f'{kind}_{len(entries)}';rr=copy.deepcopy(rules)
            for k,v in ov:
                rule=next(r for r in rr if tag(r)=='rule');f=next(x for x in rule[1:] if tag(x)==k);f[1]=str(v)
            entry=['class',ident,*nets,*rr];result.append(form(entry));entries.append(entry);(active if kind=='active' else deferred).append(ident)
        return '\n    '.join(result)
    new=s[:a]+edit(s[a:b],change)+s[b:];after=parse(new[a:new.index('  (wiring\n',a)]);assert child_all(after,'net')==child_all(nw,'net')
    assert sorted(x for c in child_all(after,'class') for x in c[2:] if isinstance(x,str))==sorted(x for c in child_all(nw,'class') for x in c[2:] if isinstance(x,str))
    dst.write_text(new);return {'active_classes':active,'deferred_classes':deferred,'selected_nets':sorted(selected),'overrides':overrides,'sha256':sha(dst)}
