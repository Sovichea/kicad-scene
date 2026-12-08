"""Fixture-only supply repair via existing access vias, avoiding new antipads."""
from pathlib import Path
from copy import deepcopy
import argparse, math, shutil
from benchmark_six_layer_bga import SIGNAL,PROTECTED,RAILS,bounded,TrialTimeout,save,export
from recover_bga_congestion import read,filled_like
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.bga_negotiation import commit_if_improved
from kicad_scene.routing.timing_bundle import _angular


def run(source,out,seconds=10,max_targets=6):
    if source.resolve()==out.resolve():raise ValueError('output must differ from source checkpoint')
    old=read(source,'power-improved');base=deepcopy(old);base['regions']=[];before=audit(old);pads={p['id']:p for p in base['pads']};kernel=load_kernel();trials=[]
    for n in RAILS:
        groups=before['nets'][n]['groups']
        if len(groups)<=1:continue
        access={v['id'].removeprefix('bga:v:'):v['id'] for v in base['vias'] if v['net']==n and v['id'].startswith('bga:v:')}
        main=max(groups,key=len)
        pairs=sorted(((a,z) for g in groups if g!=main for a in g for z in main if a in access and z in access),key=lambda az:(math.dist(pads[az[0]]['at'],pads[az[1]]['at']),az))
        for a,z in pairs[:max_targets]:
            for layer in SIGNAL:
                q={'schema':'pcb-route-branch/1','baseline_digest':digest(base),'net':n,'terminals':[a,z],'active_layers':[layer],'protected_layers':PROTECTED,'protected_nets':[r for r in RAILS if r!=n],'width_mm':.15,'grid_mm':.1,'max_length_mm':100.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':0,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'access_vias':{k:access[k] for k in (a,z)},'costs':{'layer_weights':[1.],'via':5.,'secondary_via_extra':1.,'bend':.5,'extra_turn':2.}}
                try:c,r=bounded(lambda:route_two_terminal(base,q,kernel),seconds)
                except (TrialTimeout,ValueError) as exc:c=base;r={'status':'blocked','reason':str(exc)}
                row={'net':n,'terminals':[a,z],'layer':layer,'report':r};trials.append(row);save(out,'no-via-supply-trials',trials);print(n,z,layer,r['status'],r.get('reason'),flush=True)
                if r['status']!='accepted' or r.get('vias')!=0:continue
                angular=_angular(c,{n});row['angular']=angular
                if angular['violations']:continue
                c=filled_like(c,old);selected,gate=commit_if_improved(old,c,before=before);row['gate']=gate;save(out,'no-via-supply-trials',trials);print(gate,flush=True)
                if gate['status']=='accepted':save(out,'no-via-supply-board',selected);return True
    return False

def finalize(source,out):
    """Publish only a validated, connection-preserving synthetic checkpoint."""
    from kicad_scene.routing.placement import clean,preserves_connections
    from verify_six_layer_bga import run as verify
    if source.resolve()==out.resolve():raise ValueError('output must differ from source checkpoint')
    old=read(source,'power-improved');candidate=read(out,'no-via-supply-board')
    selected,gate=commit_if_improved(old,candidate)
    if gate['status']!='accepted':raise ValueError('saved candidate failed final gate')
    for name in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv','timing-reports.json'):
        shutil.copy2(source/name,out/name)
    shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True)
    save(out,'power-improved-audit',audit(selected));save(out,'recovery-decision',gate)
    native,na=export(out,'power-improved',selected)
    if not clean(na) or na['joined_links']!=gate['candidate_links'] or not preserves_connections(read(source,'power-improved-native-audit'),na):
        raise ValueError('native connection-preservation gate failed')
    verify(out)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('--seconds',type=int,default=10);p.add_argument('--max-targets',type=int,default=6);p.add_argument('--export',action='store_true');p.add_argument('--finalize-only',action='store_true');a=p.parse_args();a.out.mkdir(exist_ok=True,parents=True)
    ok=a.finalize_only or run(a.source,a.out,a.seconds,a.max_targets)
    if ok and (a.export or a.finalize_only):finalize(a.source,a.out)
    raise SystemExit(0 if ok else 2)
