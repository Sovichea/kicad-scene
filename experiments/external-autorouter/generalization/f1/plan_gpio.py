"""Remove exactly the existing ordinary GPIO nets; retain every other object."""
import argparse,json,re,shutil
from pathlib import Path
from benchmark import edit,head,sha,metrics
from protected_exchange import items
from kicad_scene.sexpr import parse,parse_file,value

def plan(source, destination, report):
    shutil.copytree(source.parent,destination,ignore=shutil.ignore_patterns('*.kicad_prl','*.kicad-scene-fill.json','render','~*','*.lck'))
    b=destination/source.name; txt=b.read_text(); removed=[]
    selected={value(n,'net') for n in items(parse(txt)) if re.fullmatch(r'Net-\(J[34]-Pin_\d+\)',value(n,'net'))}
    if len(selected)!=19: raise ValueError('Unexpected GPIO net count')
    def remove(s):
        if head(s) in ('segment','via','arc'):
            n=parse(s)
            if value(n,'net') in selected:
                removed.append(value(n,'uuid')); return ''
        if head(s)=='zone': return edit(s,lambda x:'' if head(x) in ('filled_polygon','fill_segments') else x)
        return s
    b.write_text(edit(txt,remove))
    d={'source_sha256':sha(source),'selected_nets':sorted(selected),'removed_ids':sorted(removed),'seed_sha256':sha(b),'policy':'fixed assembly and placement; protect all non-GPIO tracks, vias and zones; retain plane layer policy and source rules','seed_metrics':metrics(parse_file(b))}
    report.write_text(json.dumps(d,indent=2,sort_keys=True)+'\n'); return d
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('destination',type=Path);p.add_argument('report',type=Path);a=p.parse_args();plan(a.source,a.destination,a.report)
