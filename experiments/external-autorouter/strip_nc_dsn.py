#!/usr/bin/env python3
"""Experimental DSN adapter: omit explicit singleton NC net assignments, not pads.
No native changes. Validate structural equality outside network and every connected net.
This is a separate input variant, not the raw Experiment A benchmark.
"""
import argparse, json, hashlib
from pathlib import Path
from kicad_scene.sexpr import parse,child_all,values,tag
from benchmark import edit
import re

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def normalize(src,dest,ledger):
    s=src.read_text(); a=s.index('  (network\n'); b=s.index('  (wiring\n',a)
    network=parse(s[a:b]); nets=child_all(network,'net')
    nc={n[1]:values(n,'pins') for n in nets if n[1].startswith('unconnected-(') and len(values(n,'pins'))==1}
    assert nc and len(nc)==sum(n[1].startswith('unconnected-(') for n in nets), 'unexpected NC net cardinality'
    changed=[]
    for n in network[1:]:
        if tag(n)=='net' and n[1] in nc: continue
        if tag(n)=='class':
            n=[x for x in n if not (isinstance(x,str) and x in nc)]
        changed.append(n)
    new=['network',*changed]
    def remove_nc(raw):
        n=parse(raw)
        if tag(n)=='net' and n[1] in nc: return ''
        if tag(n)=='class':
            for name in nc:
                token=json.dumps(name,ensure_ascii=False)
                assert raw.count(token)==1
                raw=raw.replace(token,'')
        return raw
    # Preserve Specctra pin-token spelling (including pin suffixes) and quoting.
    out=s[:a]+edit(s[a:b],remove_nc)+s[b:]
    assert parse(out[a:out.index('  (wiring\n',a)])==new
    assert [n for n in child_all(new,'net')]==[n for n in nets if n[1] not in nc]
    dest.write_text(out)
    ledger.write_text(json.dumps({'source_sha256':sha(src),'result_sha256':sha(dest),'omitted_singleton_nc_assignments':nc,'preserved_non_nc_nets':len(nets)-len(nc),'unchanged_placement_and_library_and_structure':True},indent=2)+'\n')
    print('Omitted',len(nc),'singleton NC assignments, preserved',len(nets)-len(nc),'routable net records')
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('destination',type=Path);p.add_argument('ledger',type=Path);a=p.parse_args();normalize(a.source,a.destination,a.ledger)
