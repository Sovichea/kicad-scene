"""Re-evaluate ordinary-site reservations on a fresh timing checkpoint.

Do not remove a consumed timing allocation or an established supply escape.
The original checkpoint and the site-retaining experiment stay immutable.
"""
import argparse,json,shutil
from pathlib import Path
from copy import deepcopy
from kicad_scene.routing.bga_global import release_bga_allocation
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene.routing.bga_layers import audit_bga_bundle
from benchmark_six_layer_bga import save,export,RAILS
from recover_six_layer_bga import recover_ordinary,refill


def run(source,planned,out,seconds=5):
    if out.resolve() in (source.resolve(),planned.resolve()):raise ValueError('output must differ from inputs')
    out.mkdir(exist_ok=True,parents=True);read=lambda p,n:json.loads((p/(n+'.json')).read_text())
    b=read(planned,'timing-progress');a=read(planned,'channel-plan');reports=read(planned,'timing-reports');q={r['intent']['timing']['id']:r['intent'] for r in read(source,'intents')}
    if len(reports)!=len(q):raise ValueError('timing pass incomplete')
    old=audit(b);released=[];c=deepcopy(b)
    for pid,v in a['allocations'].items():
        if not v['channels'] and all(x['via']['net'].startswith('SIG_') for x in v['launches'].values()):
            c=release_bga_allocation(c,v);released.append(pid)
    prior=audit(c);assert clean(prior) and preserves_connections(old,prior)
    save(out,'released-sites',{'pads':released,'checkpoint_digest':digest(b),'candidate_digest':digest(c)});save(out,'timing-progress',c);save(out,'timing-reports',reports)
    c,r=recover_ordinary(c,seconds);save(out,'ordinary-report',r);save(out,'prefill',c)
    final,power=refill(c);pa=audit(final);save(out,'power-plan-report',power);save(out,'power-improved-audit',pa);assert clean(pa) and preserves_connections(prior,pa)
    for n in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv'):
        if (source/n).exists():shutil.copy2(source/n,out/n)
    shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
    checks={k:audit_bga_bundle(final,q[k],v['target_length_mm'],expected_vias=v['via_count_per_signal']) for k,v in reports.items() if v['status']=='accepted'};save(out,'physical-timing-audits',checks);assert all(v['status']=='accepted' for v in checks.values())
    native,na=export(out,'power-improved',final);print('final',pa['joined_links'],na['joined_links'],na['required_links'],len(na['findings']),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('planned',type=Path);p.add_argument('out',type=Path);p.add_argument('--seconds',type=int,default=5);a=p.parse_args();run(a.source,a.planned,a.out,a.seconds)
