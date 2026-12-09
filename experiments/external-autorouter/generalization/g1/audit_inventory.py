"""Independently check staged logical inventory, immutable anchors and project sources."""
import argparse, hashlib, json
from pathlib import Path
from kicad_scene.sexpr import parse_file, child, child_all, value, tag

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def ref(fp): return next(f[2] for f in child_all(fp,'property') if f[1]=='Reference')
def audit(source, staged, netlist):
    a,b,n=map(parse_file,(source,staged,netlist))
    original={ref(f):f for f in child_all(a,'footprint')}
    actual={ref(f):f for f in child_all(b,'footprint')}
    comps={value(c,'ref') for c in child_all(child(n,'components'),'comp')}
    expected={(value(node,'ref'),value(node,'pin')):value(net,'name') for net in child_all(child(n,'nets'),'net') for node in child_all(net,'node')}
    pads=[((r,p[1]),value(p,'net')) for r,f in actual.items() for p in child_all(f,'pad') if p[1] and p[2]!='np_thru_hole']
    mismatch=[{'terminal':key,'actual':net,'expected':expected.get(key)} for key,net in pads if net!=expected.get(key)]
    missing=sorted(set(expected)-{key for key,_ in pads})
    anchors={r:f==actual.get(r) for r,f in original.items()}
    nonfootprints=[x for x in a if tag(x)!='footprint']==[x for x in b if tag(x)!='footprint']
    sources={str(p.relative_to(source.parent)):digest(p)==digest(staged.parent/p.relative_to(source.parent)) for p in source.parent.rglob('*') if p.is_file() and p!=source and p.suffix not in ('.kicad_prl', '.lck') and '.z2ems' not in p.parts}
    report={'status':'UNPLACED', 'source_sha256':digest(source), 'staged_sha256':digest(staged), 'schematic_components':len(comps), 'footprints':len(actual), 'logical_terminals':len(expected), 'physical_pad_records':sum(len(child_all(f,'pad')) for f in actual.values()), 'missing_components':sorted(comps-set(actual)), 'unexpected_components':sorted(set(actual)-comps-set(original)), 'missing_terminals':missing,'mismatched_pads':mismatch,'anchors_unchanged':anchors,'nonfootprint_geometry_and_settings_identical':nonfootprints,'source_files_unchanged':sources}
    report['pass']=not(missing or mismatch or report['missing_components'] or report['unexpected_components']) and all(anchors.values()) and nonfootprints and all(sources.values())
    return report
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for key in ['source','staged','netlist','output']:p.add_argument(key,type=Path)
    a=p.parse_args();r=audit(a.source,a.staged,a.netlist);a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n');raise SystemExit(0 if r['pass'] else 1)
