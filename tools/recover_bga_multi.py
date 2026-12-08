"""Synthetic benchmark: bounded multi-unit launch negotiation, no guided paths."""
from pathlib import Path
from copy import deepcopy
import argparse, json
from kicad_scene.routing.bga_negotiation import (object_owners, ripup_units,
    negotiation_plans, negotiation_orders, commit_if_improved)
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.bga_layers import route_allocated_bga_bundle, audit_bga_bundle
from kicad_scene.routing.geometry import audit, digest
from kicad_scene.routing.placement import clean
from benchmark_six_layer_bga import bounded, TrialTimeout, save
from recover_bga_congestion import read, diagnose, filled_like, select
from recover_supply_bga import reroute_ordinary


def multi_attempt(source,out,plan,seconds=25,max_orders=3,max_allocations=2,max_ordinary_orders=2):
    old=read(source,'power-improved');source_digest=digest(old);base=deepcopy(old);base['regions']=[]
    prior=read(source,'timing-reports');qs={x['intent']['timing']['id']:x['intent'] for x in read(source,'intents')}
    ordinary={n for n in base['nets'] if n.startswith('SIG_')};target=plan['target'];blockers=plan['blockers']
    if target not in qs or prior[target]['status']!='blocked' or len(set(blockers))!=len(blockers) or target in blockers or any(k not in ordinary and prior.get(k,{}).get('status')!='accepted' for k in blockers):raise ValueError('unauthorized exchange')
    owners=object_owners(base,qs,prior,ordinary);base=ripup_units(base,blockers,owners,qs)
    requests=[];timing=[target]+[k for k in blockers if k in qs];normal=[k for k in blockers if k in ordinary]
    for k in timing:
        q=qs[k];members=[m for p in q['timing']['pairs'] for m in p['group']['members']]
        requests.append({'id':k,'banks':[[m[s] for m in members] for s in ('from','to')],'region':q['bundle_routing']['routing_region'],'guard_mm':q['bundle_routing']['region_guard_mm']})
    label=target+'-multi-'+'-'.join(blockers);result={'plan':plan,'source_digest':source_digest,'status':'blocked','rolled_back':True,'orders':[]}
    def record():save(out,label+'-report',result)
    excluded=[];result['site_allocations']=[]
    if type(max_ordinary_orders) is not int or not 1<=max_ordinary_orders<=8:raise ValueError('invalid ordinary restoration budget')
    if type(max_allocations) is not int or not 1<=max_allocations<=16:raise ValueError('invalid allocation budget')
    for allocation_index in range(max_allocations):
        c,r=allocate_bga_sites(base,requests,excluded_assignments=excluded);result['site_allocations'].append(r);record()
        print(label,'sites',r.get('assigned_requests'), '/',len(requests),flush=True)
        if r.get('assigned_requests')!=len(requests):break
        excluded.append({k:v['shifts'] for k,v in r['allocations'].items()})
        for order in negotiation_orders(target,blockers,prior,max_orders=max_orders):
            trial=deepcopy(c);reports=deepcopy(prior);steps=[];result['orders'].append({'allocation':allocation_index,'order':list(order),'steps':steps})
            for k in order:
                q=deepcopy(qs[k]);q['baseline_digest']=digest(trial);q['bundle_routing'].update(max_layouts=4,max_tuning_trials=60,max_partition_states=4)
                try:t,rr=bounded(lambda:route_allocated_bga_bundle(trial,q,['In2.Cu','B.Cu'],r['allocations'][k],escape_width=.1,channel_escape=True,max_channel_trials=8),seconds)
                except (TrialTimeout,ValueError) as exc:t=trial;rr={'status':'blocked','reason':str(exc)}
                steps.append({'group':k,'report':rr});record();print(label,k,rr['status'],rr.get('reason'),flush=True)
                if rr['status']!='accepted':break
                trial=t;reports[k]=rr
            else:
                if normal:
                    # Reconsider the order without committing any intermediate
                    # ordinary route. A failed net gets first access on retry.
                    trunk=trial;restore_order=list(normal);seen=set();restored=False
                    for _ in range(max_ordinary_orders):
                        if tuple(restore_order) in seen:break
                        seen.add(tuple(restore_order))
                        trial,nr=reroute_ordinary(trunk,restore_order,seconds=min(seconds,12));steps.append({'ordinary':nr,'ordinary_order':restore_order});record()
                        failed=[k for k in restore_order if nr[k]['components']>1]
                        if not failed:restored=True;break
                        restore_order=failed+[k for k in restore_order if k not in failed]
                    if not restored:continue
                trial=filled_like(trial,old);selected,gate=commit_if_improved(old,trial);steps.append({'gate':gate});record();print(label,gate,flush=True)
                if gate['status']!='accepted':continue
                checks={k:audit_bga_bundle(selected,qs[k],v['target_length_mm'],expected_vias=v['via_count_per_signal']) for k,v in reports.items() if v['status']=='accepted'}
                result['timing_checks']=checks;record()
                if not all(a['status']=='accepted' for a in checks.values()):continue
                result.update(status='accepted',rolled_back=False);record();save(out,label+'-joint-board',selected);save(out,label+'-joint-timing-reports',reports);return True
    return False


def run(source,out,seconds,limit,max_blockers,max_orders,min_blockers=0,max_allocations=2,max_ordinary_orders=2,start_plan=0):
    if source.resolve()==out.resolve():raise ValueError('output must differ from immutable source checkpoint')
    if type(limit) is not int or not 1<=limit<=128 or type(seconds) is not int or seconds<=0 or not 0<=min_blockers<=max_blockers or type(start_plan) is not int or start_plan<0:raise ValueError('invalid search budget')
    out.mkdir(parents=True,exist_ok=True)
    fingerprint=digest(read(source,'power-improved'))
    if (out/'diagnostic.json').exists() and (out/'diagnostic-base.json').exists() and read(out,'diagnostic-base')==fingerprint:
        diag=read(out,'diagnostic')
    else:
        diag=diagnose(source,out);save(out,'diagnostic-base',fingerprint)
    prior=read(source,'timing-reports');ordinary={n for n in read(source,'baseline')['nets'] if n.startswith('SIG_')}
    plans=[p for p in negotiation_plans(diag,prior,ordinary,max_blockers=max_blockers) if len(p['blockers'])>=min_blockers];save(out,'multi-plans',plans)
    results=[]
    for plan in plans[start_plan:start_plan+limit]:
        ok=multi_attempt(source,out,plan,seconds,max_orders,max_allocations,max_ordinary_orders);results.append({**plan,'accepted':ok});save(out,'multi-search-summary',results)
        if ok:break
    labels={r['target']+'-multi-'+'-'.join(r['blockers']) for r in results if r['accepted']}
    if labels:return select(source,out,labels)
    return False

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('--seconds',type=int,default=25);p.add_argument('--limit',type=int,default=4);p.add_argument('--max-blockers',type=int,default=7);p.add_argument('--min-blockers',type=int,default=0);p.add_argument('--max-orders',type=int,default=3);p.add_argument('--max-allocations',type=int,default=2);p.add_argument('--max-ordinary-orders',type=int,default=2);p.add_argument('--start-plan',type=int,default=0);a=p.parse_args();raise SystemExit(0 if run(a.source,a.out,a.seconds,a.limit,a.max_blockers,a.max_orders,a.min_blockers,a.max_allocations,a.max_ordinary_orders,a.start_plan) else 2)
