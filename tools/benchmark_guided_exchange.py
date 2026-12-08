"""Fixture-only hybrid ordinary-net exchange: explicit agents' sites and victims.

All target and victim sites are reserved before routing.  The detailed router
must restore every prior connection; fixed inputs and prior timing are audited.
"""
import argparse, itertools, shutil
from pathlib import Path
from copy import deepcopy
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.placement import clean
from kicad_scene.routing.bga_allocation import launch_catalog,allocate_bga_sites
from kicad_scene.routing.ordinary_tree import route_ordinary_tree
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.bga_negotiation import commit_if_improved
from kicad_scene.routing.bga_layers import audit_bga_bundle
from recover_bga_congestion import read,filled_like
from benchmark_six_layer_bga import save,export,bounded,TrialTimeout,SIGNAL,PROTECTED,RAILS

PLANS=[
 {'target':'SIG_12','victims':['SIG_03','SIG_06','SIG_05'],'sites':{'U1:G4':[-.4,.4],'U2:J7':[-.4,.4],'U1:K3':[.4,.4],'U2:J6':[.4,-.4]},'order':['SIG_06','SIG_05','SIG_12','SIG_03']},
 {'target':'SIG_12','victims':['SIG_03','SIG_06','SIG_05'],'sites':{'U1:G4':[-.4,.4],'U2:J7':[-.4,.4],'U1:K3':[-.4,-.4],'U2:J6':[-.4,.4]},'order':['SIG_06','SIG_05','SIG_12','SIG_03']},
 {'target':'SIG_16','victims':['SIG_08','SIG_15','SIG_06'],'sites':{'U1:L4':[-.4,.4],'U3:E3':[.4,-.4],'U1:K4':[-.4,.4],'U3:D3':[.4,-.4]},'order':['SIG_15','SIG_06','SIG_16','SIG_08']},
 {'target':'SIG_16','victims':['SIG_08','SIG_15','SIG_04'],'sites':{'U1:L4':[-.4,.4],'U3:E3':[.4,-.4],'U1:K4':[.4,-.4],'U3:D3':[.4,-.4]},'order':['SIG_15','SIG_04','SIG_16','SIG_08']},
]

def run(source,out,plan_indices,seconds=15):
 if source.resolve()==out.resolve():raise ValueError('immutable checkpoint')
 out.mkdir(parents=True,exist_ok=True);old=read(source,'power-improved');before=audit(old);prior=read(source,'timing-reports');qs={x['intent']['timing']['id']:x['intent'] for x in read(source,'intents')};kernel=load_kernel();logs=[]
 def log(x):logs.append(x);save(out,'guided-exchanges',logs);print(x,flush=True)
 for index in plan_indices:
  plan=PLANS[index];target=plan['target'];victims=plan['victims'];units={target,*victims};sites=plan['sites'];pads={p['id']:p for p in old['pads']};assert all(pads[p]['net'] in units for p in sites)
  b=deepcopy(old);b['regions']=[]
  for k in ('tracks','vias'):b[k]=[t for t in b[k] if t['net'] not in units]
  for pid,shift in sites.items():
   cat,_=launch_catalog(b);v=cat(pid,shift,None,0)
   if v is None:break
   b['tracks'].append(v['track']);b['vias'].append(v['via'])
  else:
   requests=[{'id':p['id'],'banks':[[p['id']]]} for p in b['pads'] if p['net'] in units and p['id'] not in sites and p['part'].startswith('U')];c,ar=allocate_bga_sites(b,requests);log({'plan':index,'stage':'allocation','assigned':ar['assigned_pads'],'requested':ar['requested_pads'],'allocations':{k:v['shifts'] for k,v in ar['allocations'].items()}})
   if ar['assigned_pads']!=ar['requested_pads']:continue
   allsites=set(sites)|set(ar['allocations']);orders=[plan['order'],[target,*victims],list(reversed(plan['order']))]
   for order in orders:
    trial=deepcopy(c)
    for n in order:
     pp=[p['id'] for p in trial['pads'] if p['net']==n];access={p:'bga:v:'+p for p in pp if p in allsites};q={'schema':'pcb-route-branch/1','baseline_digest':digest(trial),'net':n,'terminals':pp,'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.1,'grid_mm':.1,'max_length_mm':120.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'access_vias':access,'max_turn_deg':45,'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
     def branch(bb,qq):
      try:return bounded(lambda:route_two_terminal(bb,qq,kernel),seconds)
      except (TrialTimeout,ValueError) as e:return bb,{'status':'blocked','reason':str(e)}
     d,r=route_ordinary_tree(trial,q,max_trials=4,branch_router=branch);log({'plan':index,'stage':'route','order':order,'net':n,'status':r['status'],'reason':r.get('reason'),'attempts':r.get('attempts')})
     if r['status']!='accepted':break
     trial=d
    else:
     trial=filled_like(trial,old);_,gate=commit_if_improved(old,trial,before=before);log({'plan':index,'stage':'gate','gate':gate})
     if gate['status']!='accepted':continue
     if any(audit_bga_bundle(trial,qs[k],r['target_length_mm'],expected_vias=r['via_count_per_signal'])['status']!='accepted' for k,r in prior.items() if r['status']=='accepted'):continue
     for n in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv','timing-reports.json'):shutil.copy2(source/n,out/n)
     shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True);save(out,'power-improved-audit',audit(trial));native,na=export(out,'power-improved',trial);assert clean(na) and na['joined_links']==gate['candidate_links'];print('ACCEPTED',na['joined_links'],flush=True);return True
   continue
  log({'plan':index,'stage':'explicit_sites','status':'blocked','pad':pid})
 return False

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('--plans',type=int,nargs='+',required=True);p.add_argument('--seconds',type=int,default=15);a=p.parse_args();raise SystemExit(0 if run(a.source,a.out,a.plans,a.seconds) else 2)
