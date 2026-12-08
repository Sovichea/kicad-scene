"""Fixture-only whole-group negotiation from an audited checkpoint."""
from pathlib import Path
from copy import deepcopy
import argparse,json,time,shutil
from kicad_scene.routing.bga_negotiation import object_owners,launch_blockers,ripup_units,commit_if_improved
from kicad_scene.routing.bga_layers import route_bga_bundle,route_allocated_bga_bundle,audit_bga_bundle
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.geometry import audit,digest,_refilled_regions
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene import zone_fill
from benchmark_six_layer_bga import SIGNAL,bounded,TrialTimeout,save,export
from benchmark_power_polygons import polyshape
from recover_supply_bga import reroute_ordinary


def read(p,n):return json.loads((p/(n+'.json')).read_text())

def filled_like(board,source):
    c=deepcopy(board);c['regions']=deepcopy(source['regions'])
    for z in c['regions']:z.pop('fills',None);z['fill_status']='unfilled'
    f=_refilled_regions(json.dumps(c,sort_keys=True,separators=(',',':')))
    for z in c['regions']:
        z['fill_status']='generated';z['fills']=[{'layer':z['layer'],'shape':polyshape(p)} for p in zone_fill._polygons(f[z['id']][z['layer']])]
    return c

def route(board,row,seconds,shifts=None,preferred=None):
    q=deepcopy(row['intent']);q['baseline_digest']=digest(board);q['bundle_routing'].update(max_layouts=4,max_tuning_trials=60,max_partition_states=4)
    layers=([preferred]+[l for l in SIGNAL if l!=preferred]) if preferred else ['In2.Cu','B.Cu','F.Cu']
    t=time.monotonic()
    try:c,r=bounded(lambda:route_bga_bundle(board,q,layers,force_escape=row['force_escape'] or shifts is not None,escape_width=.1,channel_escape=True,max_launch_trials=4,max_channel_trials=4,allocated_shifts=shifts),seconds)
    except (TrialTimeout,ValueError) as e:c,r=board,{'status':'blocked','reason':str(e),'rolled_back':True}
    r['elapsed_s']=round(time.monotonic()-t,3)
    return c,r

def diagnose(source,out):
    b=read(source,'power-improved');b['regions']=[];prior=read(source,'timing-reports');rows={x['intent']['timing']['id']:x for x in read(source,'intents')};qs={k:x['intent'] for k,x in rows.items()};owners=object_owners(b,qs,prior,{n for n in b['nets'] if n.startswith('SIG_')});res={}
    for k,q in qs.items():
        if prior[k]['status']=='accepted':continue
        res[k]=launch_blockers(b,q,owners);save(out,'diagnostic',res);print(k,res[k]['options'][:1],flush=True)
    return res

def attempt(source,out,group,index,seconds):
    old=read(source,'power-improved');base=deepcopy(old);base['regions']=[];prior=read(source,'timing-reports');rows={x['intent']['timing']['id']:x for x in read(source,'intents')};qs={k:x['intent'] for k,x in rows.items()};owners=object_owners(base,qs,prior,{n for n in base['nets'] if n.startswith('SIG_')});opt=read(out,'diagnostic')[group]['options'][index];blockers=opt['blockers'];label=f'{group}-{index}';r={'target':group,'candidate':opt,'steps':[],'status':'blocked','rolled_back':True};c=ripup_units(base,blockers,owners,qs)
    def record(k,rr):
        r['steps'].append({'unit':k,'report':rr});save(out,label+'-report',r);print(k,rr.get('status'),rr.get('reason'),rr.get('elapsed_s'),flush=True)
    if not clean(audit(c)):record('ripup',{'status':'blocked','reason':'geometry gate'});return
    c,rr=route(c,rows[group],seconds,opt['shifts']);record(group,rr)
    if rr['status']!='accepted':return
    prior[group]=rr
    for k in blockers:
        if k not in rows:continue
        c,rr=route(c,rows[k],seconds,preferred=prior[k].get('trunk_layer'));record(k,rr)
        if rr['status']!='accepted':return
        prior[k]=rr
    normal=[n for n in blockers if n not in rows]
    if normal:
        c,nr=reroute_ordinary(c,normal,seconds=min(seconds,15));record('ordinary',nr)
        if any(a['components']>1 for a in nr.values()):return
    c=filled_like(c,old);selected,gate=commit_if_improved(old,c);record('final',gate)
    if gate['status']!='accepted':return
    for k,rr in prior.items():
        if rr['status']!='accepted':continue
        check=audit_bga_bundle(selected,qs[k],rr['target_length_mm'],expected_vias=rr['via_count_per_signal'])
        if check['status']!='accepted':record(k,check);return
    r.update(status='accepted',rolled_back=False);save(out,label+'-report',r);save(out,label+'-board',selected);save(out,label+'-timing-reports',prior)
    print('accepted',group,gate,flush=True)

def joint_attempt(source,out,group,blocker,seconds):
    """Reserve both banks before either trunk: try both atomic group orders."""
    old=read(source,'power-improved');base=deepcopy(old);base['regions']=[]
    prior=read(source,'timing-reports');qs={x['intent']['timing']['id']:x['intent'] for x in read(source,'intents')}
    if prior[group]['status']=='accepted' or prior[blocker]['status']!='accepted':raise ValueError('expected blocked target and accepted blocker')
    owners=object_owners(base,qs,prior,{n for n in base['nets'] if n.startswith('SIG_')})
    base=ripup_units(base,[blocker],owners,qs);requests=[]
    for k in (group,blocker):
        q=qs[k];members=[m for p in q['timing']['pairs'] for m in p['group']['members']]
        requests.append({'id':k,'banks':[[m[s] for m in members] for s in ('from','to')],'region':q['bundle_routing']['routing_region'],'guard_mm':q['bundle_routing']['region_guard_mm']})
    c,r=allocate_bga_sites(base,requests);save(out,group+'-joint-site-report',r)
    print('sites',r.get('assigned_requests'),{k:v['shifts'] for k,v in r.get('allocations',{}).items()},flush=True)
    if r.get('assigned_requests')!=2:return False
    for order in ((group,blocker),(blocker,group)):
        trial=deepcopy(c);reports=deepcopy(prior);steps=[]
        for k in order:
            q=deepcopy(qs[k]);q['baseline_digest']=digest(trial);q['bundle_routing'].update(max_layouts=4,max_tuning_trials=60,max_partition_states=4)
            try:t,rr=bounded(lambda:route_allocated_bga_bundle(trial,q,['In2.Cu','B.Cu'],r['allocations'][k],escape_width=.1,channel_escape=True,max_channel_trials=8),seconds)
            except (TrialTimeout,ValueError) as e:t=trial;rr={'status':'blocked','reason':str(e)}
            print(order,k,rr['status'],rr.get('reason'),flush=True);steps.append({'group':k,'report':rr});save(out,group+'-joint-order-'+order[0],steps)
            if rr['status']!='accepted':break
            trial=t;reports[k]=rr
        else:
            trial=filled_like(trial,old);selected,gate=commit_if_improved(old,trial);print(gate,flush=True)
            if gate['status']=='accepted' and all(audit_bga_bundle(selected,qs[k],v['target_length_mm'],expected_vias=v['via_count_per_signal'])['status']=='accepted' for k,v in reports.items() if v['status']=='accepted'):
                save(out,group+'-joint-board',selected);save(out,group+'-joint-timing-reports',reports);return True
    return False


def auto_joint(source,out,seconds,limit):
    """Rank single-blocker exchanges from geometry, never a guided route."""
    diag=diagnose(source,out);prior=read(source,'timing-reports')
    plans=sorted({(k,option['blockers'][0]) for k,v in diag.items() for option in v['options'] if len(option['blockers'])==1 and option['blockers'][0] in prior and prior[option['blockers'][0]]['status']=='accepted'})
    results=[]
    for k,blocker in plans[:limit]:
        ok=joint_attempt(source,out,k,blocker,seconds);results.append({'target':k,'blocker':blocker,'accepted':ok});save(out,'joint-search-summary',results)
        if ok:return


def select(source,out,labels=None):
    """Export the highest-connectivity audited joint candidate, if any."""
    old=read(source,'power-improved');before=audit(old);best=None
    prior=read(source,'timing-reports')
    qs={x['intent']['timing']['id']:x['intent'] for x in read(source,'intents')}
    for path in sorted(out.glob('*-joint-board.json')):
        label=path.stem.removesuffix('-joint-board')
        if labels is not None and label not in labels:continue
        candidate=read(out,label+'-joint-board');reports=read(out,label+'-joint-timing-reports')
        if set(reports)!=set(qs) or any(reports[k]['status']!='accepted' for k,r in prior.items() if r['status']=='accepted'):continue
        selected,gate=commit_if_improved(old,candidate,before=before)
        if gate['status']!='accepted':continue
        if not all(audit_bga_bundle(selected,qs[k],r['target_length_mm'],expected_vias=r['via_count_per_signal'])['status']=='accepted' for k,r in reports.items() if r['status']=='accepted'):continue
        if best is None or gate['candidate_links']>best[0]:best=(gate['candidate_links'],selected,reports,gate,label)
    if best is None:return False
    _,selected,reports,gate,label=best
    for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv'):
        shutil.copy2(source/name,out/name)
    shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
    save(out,'timing-reports',reports);save(out,'power-improved-audit',audit(selected));save(out,'selected-joint-candidate',{'target':label,**gate})
    native,na=export(out,'power-improved',selected)
    if not clean(na) or na['joined_links']!=gate['candidate_links']:raise ValueError('native export audit failed')
    return True


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('stage',choices=['diagnose','attempt','joint','auto-joint','select']);p.add_argument('--group');p.add_argument('--blocker');p.add_argument('--index',type=int,default=0);p.add_argument('--seconds',type=int,default=35);p.add_argument('--limit',type=int,default=4);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if a.stage=='diagnose':diagnose(a.source,a.out)
    elif a.stage=='joint':joint_attempt(a.source,a.out,a.group,a.blocker,a.seconds)
    elif a.stage=='auto-joint':auto_joint(a.source,a.out,a.seconds,a.limit)
    elif a.stage=='select':select(a.source,a.out)
    else:attempt(a.source,a.out,a.group,a.index,a.seconds)
