"""Fresh-board prospective channel allocation benchmark; never overwrite a checkpoint."""
import argparse,json,time,shutil
from copy import deepcopy
from pathlib import Path
from kicad_scene.routing.bga_global import allocate_bga_channels,route_reserved_channels,release_bga_allocation
from kicad_scene.routing.bga_layers import route_bga_bundle,audit_bga_bundle
from kicad_scene.routing.geometry import audit,digest
from benchmark_six_layer_bga import SIGNAL,save,bounded,TrialTimeout
from benchmark_joint_bga_allocation import finish


def run(source,out,seconds=12,bank_limit=1,stage='all',balance_corridors=True,mixed_channels=False,complete_nets=False,ordinary_tree=False,trunk_reachability=False):
    if source.resolve()==out.resolve():raise ValueError('immutable fixture directory')
    if type(seconds) is not int or seconds<=0:raise ValueError('invalid routing budget')
    out.mkdir(exist_ok=True,parents=True)
    read=lambda p,n:json.loads((p/(n+'.json')).read_text())
    baseline=read(source,'baseline');intents=read(source,'intents');byid={r['intent']['timing']['id']:r for r in intents}
    if baseline['tracks'] or baseline['vias'] or baseline['regions']:raise ValueError('expected unrouted board')
    timing_pads={m[k] for r in intents for p in r['intent']['timing']['pairs'] for m in p['group']['members'] for k in ('from','to')}
    sites=[p['id'] for p in baseline['pads'] if p['net'] and p['id'] not in timing_pads]
    ordinary=[p['id'] for p in baseline['pads'] if p['id'] in sites and p['net'].startswith('SIG_')] if mixed_channels or complete_nets else []
    if stage in ('all','plan'):
        t=time.monotonic();c,a=allocate_bga_channels(baseline,[r['intent'] for r in intents if r['force_escape']],[p for p in sites if p not in ordinary],ordinary_pads=ordinary,bank_limit=bank_limit,balance_corridors=balance_corridors,complete_nets=complete_nets,trunk_reachability=trunk_reachability)
        a['elapsed_s']=round(time.monotonic()-t,3);save(out,'channel-plan',a);save(out,'channel-reserved',c)
        print('channel plan',a['status'],a.get('assigned_timing_groups'),a.get('assigned_site_pads'),a.get('assigned_ordinary_channels'),a.get('candidate_count'),a.get('conflicts'),a['elapsed_s'],flush=True)
        if a['status']!='accepted':return False
    if stage=='plan':return True
    a=read(out,'channel-plan');c=read(out,'channel-reserved');alloc=a['allocations'];reports={};decisions=[]
    if stage in ('all','timing'):
        planned=sorted((k for k in byid if k in alloc),key=lambda k:(a['options_per_request'][k],k))
        direct=[k for k in byid if not byid[k]['force_escape']];other=[k for k in byid if k not in planned+direct]
        for k in planned+direct+other:
            row=byid[k];q=deepcopy(row['intent']);q['baseline_digest']=digest(c);q['bundle_routing'].update(max_layouts=4,max_tuning_trials=60,max_partition_states=4);t=time.monotonic()
            try:
                if k in alloc:b,r=bounded(lambda:route_reserved_channels(c,q,alloc[k],escape_width=.1),seconds)
                else:b,r=bounded(lambda:route_bga_bundle(c,q,['In2.Cu','B.Cu'] if row['force_escape'] else SIGNAL,force_escape=row['force_escape'],escape_width=.1,channel_escape=row['force_escape'],max_launch_trials=4,max_channel_trials=4),seconds)
            except (TrialTimeout,ValueError) as e:b,r=c,{'status':'blocked','reason':str(e),'rolled_back':True}
            if r['status']=='accepted':c=b
            else:
                assert b==c
                if k in alloc:c=release_bga_allocation(c,alloc[k])
            r['elapsed_s']=round(time.monotonic()-t,3);reports[k]=r;decisions.append({'group':k,'reserved':k in alloc,'status':r['status'],'elapsed_s':r['elapsed_s'],'layer':r.get('trunk_layer'),'reason':r.get('reason')});save(out,'timing-reports',reports);save(out,'timing-progress',c);save(out,'timing-decisions',decisions)
            print(k,r['status'],r.get('trunk_layer'),r.get('reason'),r['elapsed_s'],flush=True)
    if stage=='timing':return True
    c=read(out,'timing-progress');reports=read(out,'timing-reports');save(out,'fresh-progress',c);save(out,'fresh-timing-reports',reports);save(out,'joint-launch-report',{'allocations':{k:v for k,v in alloc.items() if k not in byid}})
    finish(source,out,seconds=min(seconds,8),ordinary_tree=ordinary_tree)
    for p in out.glob('fresh-filled*'):
        shutil.copy2(p,out/p.name.replace('fresh-filled','power-improved'))
    final=read(out,'power-improved');checks={k:audit_bga_bundle(final,byid[k]['intent'],r['target_length_mm'],expected_vias=r['via_count_per_signal']) for k,r in reports.items() if r['status']=='accepted'};save(out,'physical-timing-audits',checks)
    assert all(r['status']=='accepted' for r in checks.values())
    return True

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('--seconds',type=int,default=12);p.add_argument('--bank-limit',type=int,default=1);p.add_argument('--stage',choices=['all','plan','timing','finish'],default='all');p.add_argument('--no-balance',action='store_true');p.add_argument('--mixed-channels',action='store_true');p.add_argument('--complete-nets',action='store_true');p.add_argument('--ordinary-tree',action='store_true');p.add_argument('--trunk-reachability',action='store_true');a=p.parse_args();raise SystemExit(0 if run(a.source,a.out,a.seconds,a.bank_limit,a.stage,not a.no_balance,a.mixed_channels,a.complete_nets,a.ordinary_tree,a.trunk_reachability) else 2)
