"""Independent acceptance gate for the bounded F2 group; do not assume whole-net removal."""
import sys,json,math
from itertools import combinations
from pathlib import Path
from collections import Counter
from benchmark import sha,metrics,immutable_diff,write
from protected_exchange import items,geometry
from kicad_scene.sexpr import parse_file,value
from kicad_scene.pcb_model import load
from shapely.ops import unary_union

def audit(base,seed,candidate,plan,base_report,report,*,layer="B.Cu",preserve_other_fills=False):
 trees=list(map(parse_file,(base,seed,candidate)))
 def index(t):
  ns=items(t);d={value(n,'uuid'):n for n in ns};assert len(d)==len(ns);return d
 a,b,c=map(index,trees);p=json.loads(plan.read_text());nets=set(p['selected_nets']);removed=set(p['removed_ids']);guides={x['id']:x for x in p['authored_guides']};retained=set(a)-removed
 removed_ok=removed<=set(a) and all(value(a[i],'net') in nets and value(a[i],'layer')==layer and a[i][0]=='segment' for i in removed)
 seed_ok=set(b)==retained|set(guides) and all(b.get(i)==a[i] for i in retained)
 guide_geometry=geometry([b[i] for i in guides])['tracks'];guide_ok=all(t==guides[t['id']] for t in guide_geometry)
 fixed_ok=all(c.get(i)==n for i,n in b.items());added=geometry([n for i,n in c.items() if i not in b]);scope_ok=bool(added['tracks']) and not added['vias'] and all(t['net'] in nets and t['layer']==layer and abs(t['width_mm']-.15)<1e-8 for t in added['tracks']);vs=geometry(list(c.values()))['vias'];spacing=min(math.dist(x['at'],y['at']) for x,y in combinations(vs,2))
 def filemap(path):return {str(x.relative_to(path)):sha(x) for x in path.rglob('*') if x.is_file() and (x.suffix in ('.kicad_sch','.kicad_pro','.kicad_mod','.kicad_sym','.kicad_dru') or x.name in ('fp-lib-table','sym-lib-table'))}
 fa,fc=filemap(base.parent),filemap(candidate.parent);diff=immutable_diff(trees[0],trees[2]);dr=json.loads(report.read_text());br=json.loads(base_report.read_text())
 def warning(v):return v['type'],v['severity'],tuple(sorted(i['uuid'] for i in v['items']))
 inherited=Counter(map(warning,br['violations']));actual=Counter(map(warning,dr['violations']));novel=actual-inherited;counts={k:len(dr[k]) for k in ['violations','unconnected_items','schematic_parity']};fill=[];ab,cb=load(base),load(candidate);za={z.id:z for z in ab.zones};zc={z.id:z for z in cb.zones}
 for i,z in za.items():
  y=zc[i];xg=unary_union(z.fills);yg=unary_union(y.fills);fill.append({'id':i,'net':z.net,'layers':list(z.layers),'before_mm2':xg.area,'after_mm2':yg.area,'symmetric_difference_mm2':xg.symmetric_difference(yg).area,'before_components':len(xg.geoms) if xg.geom_type=='MultiPolygon' else int(not xg.is_empty),'after_components':len(yg.geoms) if yg.geom_type=='MultiPolygon' else int(not yg.is_empty)})
 result={'baseline_sha256':sha(base),'seed_sha256':sha(seed),'candidate_sha256':sha(candidate),'removed_objects':len(removed),'retained_original_objects':len(retained),'authored_guides':len(guides),'retained_seed_objects':len(b),'removed_ok':removed_ok,'seed_exact':seed_ok,'guide_geometry_exact':guide_ok,'fixed_exact':fixed_ok,'scope_ok':scope_ok,'new_router_geometry':added,'minimum_via_spacing_mm':spacing,'immutable_files':len(fa),'immutable_files_exact':fa==fc,'nonrouting_diff':diff,'native_counts':counts,'novel_findings':list(novel.elements()),'ignored_checks_unchanged':br.get('ignored_checks')==dr.get('ignored_checks'),'zone_fill_comparison':fill,'baseline_metrics':metrics(trees[0]),'candidate_metrics':metrics(trees[2])}
 result['fill_gate_passed']=set(za)==set(zc) and all((r['symmetric_difference_mm2']<=1e-10 if layer not in r['layers'] else r['after_components']==r['before_components']) for r in fill) if preserve_other_fills else True
 result['gate_passed']=all([result['fill_gate_passed'],removed_ok,seed_ok,guide_ok,fixed_ok,scope_ok,spacing>=.65-1e-8,fa==fc,not any(diff.values()),not novel,not counts['unconnected_items'],not counts['schematic_parity'],result['ignored_checks_unchanged']]);return result
if __name__=='__main__':
 args=list(map(Path,sys.argv[1:]));r=audit(*args[:-1]);write(args[-1],r);print('gate',r['gate_passed'],'counts',r['native_counts'],'min via spacing',r['minimum_via_spacing_mm']);raise SystemExit(0 if r['gate_passed'] else 2)
