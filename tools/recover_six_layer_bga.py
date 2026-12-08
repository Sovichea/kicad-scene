"""Recover unresolved nets from a frozen pre-existing six-layer benchmark.

No waypoint input. Candidate groups and branches are explored independently
from the same checkpoint, then accepted only if combined physical geometry
and connectivity preserve the prior candidate. Timeouts are not infeasibility.
"""
from pathlib import Path
from copy import deepcopy
import argparse,json,math,time,shutil
from kicad_scene.routing.bga_layers import dogbone,route_bga_bundle
from kicad_scene.routing.geometry import audit,digest,_refilled_regions,shape
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.timing_bundle import _angular
from kicad_scene.routing.kernel import load_kernel
from kicad_scene import zone_fill
from benchmark_six_layer_bga import SIGNAL,PROTECTED,RAILS,TrialTimeout,bounded,save,export,zone_specs
from benchmark_power_polygons import allocate_zone,polyshape


def recover_timing(base,requests,prior,seconds=24):
    board=deepcopy(base);reports=deepcopy(prior);retries={}
    for row in requests:
        q=deepcopy(row['intent']);n=q['timing']['id']
        if reports[n]['status']=='accepted':continue
        q['baseline_digest']=digest(board);t=time.monotonic()
        try:c,r=bounded(lambda:route_bga_bundle(board,q,SIGNAL,force_escape=row['force_escape'],escape_width=.1,max_launch_trials=4),seconds)
        except (TrialTimeout,ValueError) as exc:c,r=board,{'status':'blocked','reason':str(exc),'rolled_back':True}
        r['elapsed_s']=round(time.monotonic()-t,3);retries[n]=r
        if r['status']=='accepted':board=c;reports[n]=r
        else:assert c==board
        print(n,r['status'],r.get('trunk_layer'),r.get('reason'),flush=True)
    return board,reports,retries


def recover_ordinary(base,seconds=12):
    board=deepcopy(base);reports={};kernel=load_kernel()
    for n in sorted(n for n in board['nets'] if n.startswith('SIG_')):
        pads={p['id']:p for p in board['pads'] if p['net']==n}
        for _ in range(len(pads)-1):
            prior=audit(board);groups=prior['nets'][n]['groups']
            if len(groups)<=1:break
            a,z=min(((a,z) for i,g in enumerate(groups) for h in groups[i+1:] for a in g for z in h),key=lambda az:(math.dist(pads[az[0]]['at'],pads[az[1]]['at']),az))
            accepted=False
            for use_dogbone in (False,True):
                trial=deepcopy(board);access={}
                if use_dogbone:
                    for pid in (a,z):
                        if any(t['net']==n and pads[pid]['at'] in (t['a'],t['b']) for t in trial['tracks']):continue
                        c,launch=dogbone(trial,[pid],width=.1)
                        if launch:trial=c;access[pid]=launch[pid]['via']['id']
                q={'schema':'pcb-route-branch/1','baseline_digest':digest(trial),'net':n,'terminals':[a,z],'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.1,'grid_mm':.1,'max_length_mm':120.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'access_vias':access,'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
                try:c,r=bounded(lambda:route_two_terminal(trial,q,kernel),seconds)
                except (TrialTimeout,ValueError) as exc:c,r=trial,{'status':'blocked','reason':str(exc)}
                if r['status']!='accepted':continue
                after=audit(c)
                if clean(after) and preserves_connections(prior,after) and after['nets'][n]['components']<prior['nets'][n]['components'] and not _angular(c,{n})['violations']:
                    board=c;accepted=True;reports[n]={'status':'accepted','width_mm':.1,'dogbone_access':access,'components':after['nets'][n]['components']};break
            if not accepted:reports[n]={'status':'blocked','reason':'no accepted narrow path within budget'};break
        if n in reports:print(n,reports[n],flush=True)
    return board,reports


def merge(base,timing,ordinary):
    board=deepcopy(timing);prior=audit(board);old={t['id'] for k in ('tracks','vias') for t in base[k]};report={}
    for n in sorted({t['net'] for k in ('tracks','vias') for t in ordinary[k] if t['id'] not in old}):
        c=deepcopy(board)
        for k in ('tracks','vias'):c[k].extend(deepcopy(t) for t in ordinary[k] if t['net']==n and t['id'] not in old)
        after=audit(c)
        if clean(after) and preserves_connections(prior,after) and after['nets'][n]['components']<prior['nets'][n]['components']:
            board=c;prior=after;report[n]='accepted'
        else:report[n]='conflict with timing recovery'
    return board,report


def refill(board,order=None):
    board=deepcopy(board);zones=zone_specs()[:2];prior=[];reports={}
    for n in (RAILS[1:] if order is None else order):
        z,r=allocate_zone(board,n,prior);reports[n]=r
        if z:zones.append(z);prior.append(shape(z['shape']))
    board['regions']=zones;f=_refilled_regions(json.dumps(board,sort_keys=True,separators=(',',':')))
    for z in zones:
        z['fill_status']='generated';z['fills']=[{'layer':z['layer'],'shape':polyshape(p)} for p in zone_fill._polygons(f[z['id']][z['layer']])]
    return board,reports


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('checkpoint',type=Path);ap.add_argument('output',type=Path);args=ap.parse_args();p,o=args.checkpoint,args.output;o.mkdir(parents=True,exist_ok=True)
    # A checkpoint may sit inside the complete benchmark directory.
    source=p if (p/'libraries').exists() else p.parent
    for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch'):
        if (source/name).exists():shutil.copy2(source/name,o/name)
    if (source/'libraries').exists():shutil.copytree(source/'libraries',o/'libraries',dirs_exist_ok=True)
    read=lambda n:json.loads((p/(n+'.json')).read_text())
    base=read('power-improved');base['regions']=[]
    timing,reports,retries=recover_timing(base,read('intents'),read('timing-reports'));save(o,'retry-board',timing);save(o,'timing-reports',reports);save(o,'timing-retries',retries)
    ordinary,normal=recover_ordinary(base);save(o,'ordinary-retry-board',ordinary);save(o,'ordinary-retry-report',normal)
    merged,r=merge(base,timing,ordinary);save(o,'merged-prefill',merged);save(o,'merge-report',r)
    final,power=refill(merged);save(o,'power-plan-report',power);save(o,'power-improved-audit',audit(final));assert clean(audit(final));export(o,'power-improved',final)

if __name__=='__main__':main()
