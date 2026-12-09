"""Independent native-object, policy and KiCad report audit for the radio trial."""
import argparse,json,math,collections
from itertools import combinations
from pathlib import Path
from benchmark import sha,metrics,immutable_diff
from protected_exchange import geometry,items
from kicad_scene.sexpr import parse_file,value

def audit(source,seed,candidate,plan,baseline_drc,drc,allowed):
    a,b,c=map(parse_file,(source,seed,candidate));selected=set(json.loads(plan.read_text())['selected_nets'])
    def byid(tree):
        ns=items(tree); d={value(x,'uuid'):x for x in ns};assert len(d)==len(ns);return d
    orig,old,new=map(byid,(a,b,c)); expected={uid:n for uid,n in orig.items() if value(n,'net') not in selected}
    preserved=expected==old and all(new.get(uid)==n for uid,n in old.items())
    added={uid:n for uid,n in new.items() if uid not in old}
    scope_ok=all(value(n,'net') in selected for n in added.values())
    g=geometry(list(added.values()));all_v=geometry(list(new.values()))['vias']
    bad_spacing=[{'a':x['id'],'b':y['id'],'distance_mm':math.dist(x['at'],y['at'])} for x,y in combinations(all_v,2) if math.dist(x['at'],y['at'])<.65-1e-8]
    policy_ok=all(t['layer'] in allowed and abs(t['width_mm']-.15)<1e-8 for t in g['tracks']) and all(abs(v['diameter_mm']-.5)<1e-8 and abs(v['drill_mm']-.2)<1e-8 and set(v['layers'])=={'F.Cu','B.Cu'} for v in g['vias']) and not bad_spacing
    def file_map(p):
        return {str(x.relative_to(p)):sha(x) for x in p.rglob('*') if x.is_file() and (x.suffix in ('.kicad_sch','.kicad_pro','.kicad_mod','.kicad_sym','.kicad_dru') or x.name in ('fp-lib-table','sym-lib-table'))}
    files_ok=file_map(source.parent)==file_map(candidate.parent)
    diff=immutable_diff(a,c);report=json.loads(drc.read_text()); base=json.loads(baseline_drc.read_text())
    def warning_key(v):return (v['type'],v['severity'],tuple(sorted(i['uuid'] for i in v['items'])))
    inherited={warning_key(v) for v in base['violations']}; novel=[v for v in report['violations'] if warning_key(v) not in inherited]
    counts={k:len(report[k]) for k in ('violations','unconnected_items','schematic_parity')}
    return {'source_sha256':sha(source),'seed_sha256':sha(seed),'candidate_sha256':sha(candidate),'retained_native_objects':len(old),'protected_exact':preserved,'scope_ok':scope_ok,'added_segments':len(g['tracks']),'added_vias':len(g['vias']),'min_via_spacing_mm':min(math.dist(x['at'],y['at']) for x,y in combinations(all_v,2)),'via_spacing_violations':bad_spacing,'routing_policy_ok':policy_ok,'allowed_signal_layers':allowed,'nonrouting_diff':diff,'project_files_unchanged':files_ok,'immutable_file_count':len(file_map(source.parent)),'native_counts':counts,'novel_native_findings':novel,'inherited_findings':len(report['violations'])-len(novel),'ignored_checks':report.get('ignored_checks',[]),'metrics':metrics(c),'gate_passed':preserved and scope_ok and policy_ok and not any(diff.values()) and files_ok and not novel and not counts['unconnected_items'] and not counts['schematic_parity'] and base.get('ignored_checks')==report.get('ignored_checks')}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('source',type=Path);p.add_argument('seed',type=Path);p.add_argument('candidate',type=Path);p.add_argument('plan',type=Path);p.add_argument('baseline_drc',type=Path);p.add_argument('drc',type=Path);p.add_argument('output',type=Path);p.add_argument('--allowed',required=True);a=p.parse_args();r=audit(a.source,a.seed,a.candidate,a.plan,a.baseline_drc,a.drc,a.allowed.split(','));a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n');print(json.dumps({k:v for k,v in r.items() if k not in ('metrics','novel_native_findings','via_spacing_violations','ignored_checks')},indent=2))
