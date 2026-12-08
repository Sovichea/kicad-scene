"""Fixture-only channel recovery, starting from a verified filled checkpoint."""
from pathlib import Path
from copy import deepcopy
import argparse,json,time,shutil
from kicad_scene.routing.bga_layers import route_bga_bundle
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.geometry import audit,digest,_refilled_regions
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene import zone_fill
from benchmark_power_polygons import polyshape
from benchmark_six_layer_bga import bounded,TrialTimeout,save,export


def read(p,n):return json.loads((p/(n+'.json')).read_text())


def probe(source,out,group,seconds,direct=False):
    base=read(source,'power-improved');base['regions']=[]
    row=next(x for x in read(source,'intents') if x['intent']['timing']['id']==group)
    q=deepcopy(row['intent']);q['baseline_digest']=digest(base)
    # Search limits only; no changes to geometry/timing constraints.
    q['bundle_routing'].update(max_layouts=4,max_tuning_trials=60,max_partition_states=4)
    t=time.monotonic()
    try:
        c,r=bounded(lambda:route_bga_bundle(base,q,['F.Cu'] if direct else ['In2.Cu','B.Cu'],force_escape=not direct,escape_width=.1,channel_escape=not direct,max_launch_trials=4,max_channel_trials=4),seconds)
    except (TrialTimeout,ValueError) as e:c=base;r={'status':'blocked','reason':str(e),'rolled_back':True}
    r['elapsed_s']=round(time.monotonic()-t,3);label=group+('-direct' if direct else '-channel')
    save(out,label+'-report',r)
    if r['status']=='accepted':save(out,label+'-board',c)
    else:assert c==base
    print(group,r['status'],r.get('trunk_layer'),r.get('reason'),r['elapsed_s'],flush=True)


def diagnose(source,out):
    b=read(source,'power-improved');b['regions']=[];prior=read(source,'timing-reports');requests=[]
    for row in read(source,'intents'):
        q=row['intent'];n=q['timing']['id']
        if prior[n]['status']=='accepted':continue
        for pair in q['timing']['pairs']:
            g=pair['group'];requests.append({'id':g['id'],'banks':[[m[s] for m in g['members']] for s in ('from','to')],'region':q['bundle_routing']['routing_region'],'guard_mm':q['bundle_routing']['region_guard_mm']})
    _,r=allocate_bga_sites(b,requests);save(out,'pair-launch-diagnostic',r)
    print(r['assigned_requests'],r['requested_pads'],r['assigned_pads'],r['options_per_request'])


def finish(source,out):
    old=read(source,'power-improved');before=audit(old);b=deepcopy(old);reports=read(source,'timing-reports');decision={}
    # Deterministic iteration, each candidate based on the unchanged checkpoint.
    for path in sorted(out.glob('LINK_*-board.json')):
        label=path.stem.removesuffix('-board');net=label.split('-')[0]
        if reports[net]['status']=='accepted':continue
        r=read(out,label+'-report')
        if r['status']!='accepted':continue
        c=read(out,label+'-board');trial=deepcopy(b);trial['regions']=[]
        oldids={t['id'] for k in ('tracks','vias') for t in old[k]};used={t['id']:t for k in ('tracks','vias') for t in trial[k]}
        if any(t['id'] in used and used[t['id']]!=t for k in ('tracks','vias') for t in c[k] if t['id'] not in oldids):
            decision[net]={'accepted':False,'reason':'candidate identity conflict'};continue
        for k in ('tracks','vias'):trial[k].extend(t for t in c[k] if t['id'] not in oldids and t['id'] not in used)
        known={w['id'] for w in trial.get('tuning_windows',[])};trial.setdefault('tuning_windows',[]).extend(w for w in c.get('tuning_windows',[]) if w['id'] not in known)
        if not clean(audit(trial)):decision[net]={'accepted':False,'reason':'combined prefill geometry conflict'};continue
        # Keep the original authorized power outlines; regenerate real antipads.
        trial['regions']=deepcopy(old['regions'])
        for z in trial['regions']:z.pop('fills',None);z['fill_status']='unfilled'
        f=_refilled_regions(json.dumps(trial,sort_keys=True,separators=(',',':')))
        for z in trial['regions']:
            z['fill_status']='generated';z['fills']=[{'layer':z['layer'],'shape':polyshape(poly)} for poly in zone_fill._polygons(f[z['id']][z['layer']])]
        a=audit(trial);ok=clean(a) and preserves_connections(before,a) and a['joined_links']>before['joined_links']
        decision[net]={'accepted':ok,'links':a['joined_links'],'findings':a['findings'],'preserves_previous':preserves_connections(before,a)};print(net,decision[net],flush=True)
        if ok:b=trial;before=a;reports[net]=r
    save(out,'recovery-decision',decision)
    if not any(x['accepted'] for x in decision.values()):return
    for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv'):shutil.copy2(source/name,out/name)
    shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
    save(out,'timing-reports',reports);save(out,'power-improved-audit',before);native,na=export(out,'power-improved',b);assert clean(na) and na['joined_links']==before['joined_links']
    print('native',na['joined_links'],na['required_links'],len(na['findings']),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('stage',choices=['probe','diagnose','finish']);p.add_argument('--group');p.add_argument('--seconds',type=int,default=30);p.add_argument('--direct',action='store_true');a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    if a.stage=='probe':
        if not a.group:p.error('--group required for probe')
        probe(a.source,a.out,a.group,a.seconds,a.direct)
    elif a.stage=='diagnose':diagnose(a.source,a.out)
    else:finish(a.source,a.out)
