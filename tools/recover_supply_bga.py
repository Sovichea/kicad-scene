"""Bounded ordinary-net rip-up to reserve missing supply launches jointly.

Fixture-only recovery: explicitly authorized SIG_* nets may be rerouted;
critical timing groups, existing supply launches, and unrelated copper stay.
Never substitute a worse board silently. Final filled connectivity is scored.
"""
from pathlib import Path
from copy import deepcopy
from itertools import product, permutations
import argparse,json,math,shutil
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.timing_bundle import _angular
from benchmark_six_layer_bga import SIGNAL,PROTECTED,RAILS,bounded,TrialTimeout,save,export
from recover_six_layer_bga import refill


def reserve_missing_supplies(base,missing,allowed,limit=4):
    """Discover ordinary-net blockers by trial copper audit, not manual routes."""
    pads={p['id']:p for p in base['pads']};objects={t['id']:t['net'] for k in ('tracks','vias') for t in base[k]};choices=[];details={}
    for pid in missing:
        p=pads[pid];options=[];details[pid]=[]
        for dx,dy in product((.4,-.4),repeat=2):
            c=deepcopy(base);at=[round(p['at'][0]+dx,6),round(p['at'][1]+dy,6)]
            t={'id':'__trial_track__','net':p['net'],'a':p['at'],'b':at,'width_mm':.1,'layer':'F.Cu'};v={'id':'__trial_via__','net':p['net'],'at':at,'diameter_mm':.48,'drill_mm':.25,'layers':base['layers']}
            c['tracks'].append(t);c['vias'].append(v);a=audit(c);blockers=set();unmovable=False
            for f in a['findings']:
                other=[x for x in f if x in objects]
                if not other or any(objects[x] not in allowed for x in other):unmovable=True
                else:blockers.update(objects[x] for x in other)
            details[pid].append({'shift':[dx,dy],'blocking_nets':sorted(blockers),'fixed_conflict':unmovable})
            if not unmovable:options.append(blockers)
        choices.append(options)
    subsets=sorted({tuple(sorted(set().union(*combo))) for combo in product(*choices)},key=lambda x:(len(x),x))
    tried=[];requests=[{'id':pid,'banks':[[pid]]} for pid in missing]
    for subset in subsets[:limit]:
        c=deepcopy(base)
        for k in ('tracks','vias'):c[k]=[t for t in c[k] if t['net'] not in subset]
        out,r=allocate_bga_sites(c,requests);tried.append({'ripup_nets':subset,'assigned':r.get('assigned_pads',0),'status':r['status']})
        if r.get('assigned_pads')==len(missing):return out,{'status':'accepted','ripup_nets':subset,'blockers':details,'trials':tried,'site_allocation':r}
    return base,{'status':'blocked','blockers':details,'trials':tried,'rolled_back':True}


def reroute_ordinary(board,nets,seconds=8):
    kernel=load_kernel();reports={}
    for n in nets:
        pads={p['id']:p for p in board['pads'] if p['net']==n};results=[]
        for _ in range(len(pads)-1):
            prior=audit(board);groups=prior['nets'][n]['groups']
            if len(groups)<=1:break
            a,z=min(((a,z) for i,g in enumerate(groups) for h in groups[i+1:] for a in g for z in h),key=lambda az:(math.dist(pads[az[0]]['at'],pads[az[1]]['at']),az))
            q={'schema':'pcb-route-branch/1','baseline_digest':digest(board),'net':n,'terminals':[a,z],'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.1,'grid_mm':.1,'max_length_mm':120.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
            try:c,r=bounded(lambda:route_two_terminal(board,q,kernel),seconds)
            except (TrialTimeout,ValueError) as exc:c,r=board,{'status':'blocked','reason':str(exc)}
            results.append({'status':r['status'],'reason':r.get('reason')})
            if r['status']=='accepted' and clean(audit(c)) and audit(c)['nets'][n]['components']<prior['nets'][n]['components'] and not _angular(c,{n})['violations']:board=c
            else:break
        reports[n]={'components':audit(board)['nets'][n]['components'],'attempts':results};print(n,reports[n],flush=True)
    return board,reports


def prepare(source,out):
    b=json.loads((source/'merged-prefill.json').read_text());a=json.loads((source/'power-improved-audit.json').read_text())
    missing=[g[0] for n in RAILS for g in a['nets'][n]['groups'] if len(g)==1 and a['nets'][n]['terminals']>1]
    c,r=reserve_missing_supplies(b,missing,{n for n in b['nets'] if n.startswith('SIG_')});save(out,'supply-ripup-plan',r);save(out,'supply-reserved',c);print('reserve',r['status'],r.get('ripup_nets'),r.get('trials'),flush=True)


def finish(source,out):
    c=json.loads((out/'supply-rerouted.json').read_text());before=json.loads((source/'power-improved-audit.json').read_text());best=None;trials=[]
    for order in permutations(RAILS[1:]):
        final,power=refill(c,order);a=audit(final);ok=clean(a) and preserves_connections(before,a);trials.append({'order':order,'joined_links':a['joined_links'],'preserves_prior':ok,'power':power})
        if ok and (best is None or a['joined_links']>best[0]):best=(a['joined_links'],final,power,a,order)
    save(out,'power-order-trials',trials)
    if best is None or best[0]<=before['joined_links']:
        save(out,'recovery-decision',{'status':'blocked','reason':'no connection-preserving improvement'});return
    _,final,power,a,order=best;save(out,'recovery-decision',{'status':'accepted','order':order,'previous_links':before['joined_links'],'new_links':a['joined_links']});save(out,'supply-filled-audit',a);save(out,'supply-power-report',power);save(out,'power-improved-audit',a);save(out,'power-plan-report',power);assert clean(a),a['findings']
    for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv','timing-reports.json'):
        if (source/name).exists():shutil.copy2(source/name,out/name)
    shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
    native,na=export(out,'power-improved',final);print('native',na['joined_links'],na['required_links'],len(na['findings']),{n:na['nets'][n]['components'] for n in RAILS},flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('stage',choices=['prepare','reroute','finish']);p.add_argument('--seconds',type=int,default=8);p.add_argument('--limit',type=int,default=20);a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    if a.stage=='prepare':prepare(a.source,a.out)
    elif a.stage=='finish':finish(a.source,a.out)
    else:
        r=json.loads((a.out/'supply-ripup-plan.json').read_text());assert r['status']=='accepted';prior=a.out/'supply-rerouted.json';c=json.loads((prior if prior.exists() else a.out/'supply-reserved.json').read_text());rr=a.out/'supply-reroute-report.json';reports=json.loads(rr.read_text()) if rr.exists() else {};nets=[n for n in r['ripup_nets'] if n not in reports];c,q=reroute_ordinary(c,nets[:a.limit],a.seconds);reports.update(q);save(a.out,'supply-rerouted',c);save(a.out,'supply-reroute-report',reports)
