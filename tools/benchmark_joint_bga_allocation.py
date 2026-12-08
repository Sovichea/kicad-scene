"""Fresh-board joint launch planning and bounded trunk experiment.

Run from the existing six-layer fixture's immutable baseline and intents.
Provisional launches for failed timing groups are removed before final export.
"""
from pathlib import Path
from copy import deepcopy
import argparse,json,time,shutil
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.bga_layers import route_bga_bundle, route_allocated_bga_bundle
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.placement import clean,preserves_connections
from benchmark_six_layer_bga import SIGNAL,PROTECTED,RAILS,save,bounded,TrialTimeout,export
from recover_six_layer_bga import refill
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.timing_bundle import _angular


def plan(b,intents):
    requested=[];timing_pads=set()
    for row in intents:
        q=row['intent'];m=[m for p in q['timing']['pairs'] for m in p['group']['members']];banks=[[x[k] for x in m] for k in ('from','to')];timing_pads.update(sum(banks,[]))
        if row['force_escape']:
            requested.append({'id':q['timing']['id'],'banks':banks,'region':q['bundle_routing']['routing_region'],'guard_mm':q['bundle_routing']['region_guard_mm']})
    for p in b['pads']:
        if p['net'] and p['id'] not in timing_pads:requested.append({'id':p['id'],'banks':[[p['id']]]})
    return allocate_bga_sites(b,requested),requested


def route_timing_step(board,row,allocations,seconds):
    q=deepcopy(row['intent']);n=q['timing']['id'];q['baseline_digest']=digest(board);t=time.monotonic()
    try:
        if n in allocations:
            c,r=bounded(lambda:route_allocated_bga_bundle(board,q,SIGNAL,allocations[n]),seconds)
        elif row['force_escape']:
            c,r=board,{'status':'blocked','reason':'no joint launch allocation'}
        else:
            c,r=bounded(lambda:route_bga_bundle(board,q,['F.Cu']),seconds)
    except (TrialTimeout,ValueError) as exc:c,r=board,{'status':'blocked','reason':str(exc)}
    if r['status']!='accepted':assert c==board
    r['elapsed_s']=round(time.monotonic()-t,3)
    return c,r


def timing_pass(source,out,seconds,limit):
    read=lambda p,n:json.loads((p/(n+'.json')).read_text());intents=read(source,'intents');b=read(source,'baseline')
    if (out/'fresh-progress.json').exists():c=read(out,'fresh-progress');reports=read(out,'fresh-timing-reports');a=read(out,'joint-launch-report')
    else:
        (c,a),req=plan(b,intents);assert a['status']=='accepted',a
        save(out,'joint-launch-requests',req);save(out,'joint-launch-board',c);save(out,'joint-launch-report',a);reports={}
    remaining=[row for row in intents if row['intent']['timing']['id'] not in reports]
    # Most constrained banks first, then direct launch routes. Reservations for
    # all other requested pads remain physical obstacles during this trial.
    remaining.sort(key=lambda row:(not row['force_escape'],a['options_per_request'].get(row['intent']['timing']['id'],999),row['intent']['timing']['id']))
    for row in remaining[:limit]:
        n=row['intent']['timing']['id'];c,r=route_timing_step(c,row,a['allocations'],seconds);reports[n]=r
        print(n,r['status'],r.get('trunk_layer'),r.get('reason'),r['elapsed_s'],flush=True)
        save(out,'fresh-progress',c);save(out,'fresh-timing-reports',reports)
    return c,reports


def finish(source,out,seconds,ordinary_tree=False):
    read=lambda p,n:json.loads((p/(n+'.json')).read_text());c=read(out,'fresh-progress');a=read(out,'joint-launch-report');reports=read(out,'fresh-timing-reports');intents=read(source,'intents');assert len(reports)==len(intents)
    # Failed timing-group stubs are proposals, not completed routes.
    for n,r in reports.items():
        if r['status']!='accepted' and n in a['allocations']:
            for v in a['allocations'][n]['launches'].values():c['tracks'].remove(v['track']);c['vias'].remove(v['via'])
    kernel=load_kernel();ordinary={}
    nets=sorted(n for n in c['nets'] if n.startswith('SIG_'))
    if ordinary_tree:
        # Prefer complete reserved nets, then deterministic name order.
        nets.sort(key=lambda n:(-sum(p['id'] in a['allocations'] for p in c['pads'] if p['net']==n)/sum(p['net']==n for p in c['pads']),n))
    for n in nets:
        pads={p['id']:p for p in c['pads'] if p['net']==n};access={pid:v['launches'][pid]['via']['id'] for pid,v in a['allocations'].items() if pid in pads and pid in v['launches']}
        channel_access={pid:t['id'] for pid,v in a['allocations'].items() if pid in pads for ch in v.get('channels',[]) if pid in ch['anchors'] for t in ch['tracks'] if t['net']==n and t['b']==ch['anchors'][pid]}
        access={p:v for p,v in access.items() if p not in channel_access}
        if ordinary_tree:
            from kicad_scene.routing.ordinary_tree import route_ordinary_tree
            q={'schema':'pcb-route-branch/1','baseline_digest':digest(c),'net':n,'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.1,'grid_mm':.1,'max_length_mm':120.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'access_vias':access,'access_tracks':channel_access,'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
            def branch(base,request):
                try:return bounded(lambda:route_two_terminal(base,request,kernel),seconds)
                except (TrialTimeout,ValueError) as exc:return base,{'status':'blocked','reason':str(exc)}
            c,r=route_ordinary_tree(c,q,max_trials=8,branch_router=branch)
            ordinary[n]={**r,'components':audit(c)['nets'][n]['components']}
            if r['status']!='accepted' and ordinary[n]['components']==len(pads):
                # Failed, unconsumed reservations must not obstruct later nets.
                planned={pid:a['allocations'][pid] for pid in pads if pid in a['allocations']}
                reserved_tracks=[t for v in planned.values() for t in [*(x['track'] for x in v['launches'].values()),*(t for ch in v['channels'] for t in ch['tracks'])]]
                reserved_vias=[x['via'] for v in planned.values() for x in v['launches'].values()]
                if all(t in reserved_tracks for t in c['tracks'] if t['net']==n) and all(v in reserved_vias for v in c['vias'] if v['net']==n):
                    trial=deepcopy(c);trial['tracks']=[t for t in trial['tracks'] if t not in reserved_tracks];trial['vias']=[v for v in trial['vias'] if v not in reserved_vias]
                    after=audit(trial)
                    if clean(after) and preserves_connections(audit(c),after):c=trial;ordinary[n]['released_failed_reservations']=list(planned)
            print(n,ordinary[n]['components'],r['status'],flush=True)
            continue
        for _ in range(len(pads)-1):
            prior=audit(c);groups=prior['nets'][n]['groups']
            if len(groups)<=1:break
            import math
            x,z=min(((x,z) for i,g in enumerate(groups) for h in groups[i+1:] for x in g for z in h),key=lambda xz:(math.dist(pads[xz[0]]['at'],pads[xz[1]]['at']),xz))
            q={'schema':'pcb-route-branch/1','baseline_digest':digest(c),'net':n,'terminals':[x,z],'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.1,'grid_mm':.1,'max_length_mm':120.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'access_vias':{p:access[p] for p in (x,z) if p in access},'access_tracks':{p:channel_access[p] for p in (x,z) if p in channel_access},'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
            try:b,r=bounded(lambda:route_two_terminal(c,q,kernel),seconds)
            except (TrialTimeout,ValueError) as exc:b,r=c,{'status':'blocked','reason':str(exc)}
            if r['status']=='accepted' and clean(audit(b)) and preserves_connections(prior,audit(b)) and not _angular(b,{n})['violations']:c=b
            else:break
        ordinary[n]={'components':audit(c)['nets'][n]['components']};print(n,ordinary[n],flush=True)
    save(out,'fresh-ordinary-report',ordinary);save(out,'fresh-prefill',c)
    final,power=refill(c);save(out,'fresh-power-report',power);save(out,'fresh-audit',audit(final));save(out,'fresh-filled',final)
    for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv'):
        if (source/name).exists():shutil.copy2(source/name,out/name)
    shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
    native,na=export(out,'fresh-filled',final);print('final',na['joined_links'],na['required_links'],len(na['findings']),flush=True)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('source',type=Path);ap.add_argument('out',type=Path);ap.add_argument('--seconds',type=int,default=5);ap.add_argument('--limit',type=int,default=16);ap.add_argument('--finish',action='store_true');a=ap.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    if a.finish:finish(a.source,a.out,a.seconds)
    else:timing_pass(a.source,a.out,a.seconds,a.limit)
