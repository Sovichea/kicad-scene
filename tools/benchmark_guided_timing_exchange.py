"""Fixture-only guided exchange using a named, previously generated timing route.

Agent selects target and reference route. Physical conflict evidence identifies
whole routing units to relocate. Reused copper is not an autonomous new route.
Preserve original board and reject every incomplete exchange.
"""
import argparse, itertools, shutil
from pathlib import Path
from copy import deepcopy
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.placement import clean,preserves_connections
from kicad_scene.routing.bga_negotiation import object_owners, group_nets, ripup_units, commit_if_improved
from kicad_scene.routing.bga_layers import route_bga_bundle,audit_bga_bundle
from kicad_scene.routing.bga_allocation import allocate_bga_sites
from kicad_scene.routing.ordinary_tree import route_ordinary_tree
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from recover_bga_congestion import read,filled_like
from benchmark_six_layer_bga import save,export,bounded,TrialTimeout,SIGNAL,PROTECTED,RAILS

def run(source,reference,out,target,seconds=20,retain_sig02=False):
 if source.resolve()==out.resolve() or reference.resolve()==out.resolve():raise ValueError('immutable checkpoint')
 out.mkdir(parents=True,exist_ok=True);old=read(source,'power-improved');before=audit(old);base={**old,'regions':[]};ref=read(reference,'power-improved');prior=read(source,'timing-reports');rr=read(reference,'timing-reports');qs={x['intent']['timing']['id']:x['intent'] for x in read(source,'intents')};ordinary={n for n in base['nets'] if n.startswith('SIG_')};assert read(source,'baseline')==read(reference,'baseline') and read(source,'intents')==read(reference,'intents');assert prior[target]['status']=='blocked' and rr[target]['status']=='accepted'
 owners=object_owners(base,qs,prior,ordinary);ro=object_owners(ref,qs,rr,ordinary);objects={k:[t for t in ref[k] if ro.get(t['id'])=={target}] for k in ('tracks','vias')};objects['tuning_windows']=[w for w in ref.get('tuning_windows',[]) if {w['net'],w.get('partner_net')}&group_nets(qs[target])];c=deepcopy(base)
 for k in objects:c[k].extend(deepcopy(objects[k]))
 findings=audit(c)['findings'];blockers=sorted({u for f in findings for j in f if isinstance(j,str) for u in owners.get(j,set())});log={'target':target,'reference':reference.name,'blocking_units':blockers,'findings':findings,'steps':[],'status':'blocked','rolled_back':True}
 def record(x):log['steps'].append(x);save(out,'guided-timing-exchange',log);print(x,flush=True)
 record({'stage':'conflicts','blockers':blockers,'findings':len(findings)})
 c=ripup_units(base,blockers,owners,qs)
 retained={}
 if retain_sig02:
  if 'SIG_02' not in blockers:raise ValueError('expected SIG_02 as a displaced unit')
  # Agent selected the existing, physically connected local escape outside
  # the timing region. Preserve it rather than forcing a dogbone where none fits.
  tids={'route:SIG_02:t:13','route:SIG_02:t:14'};vid='route:SIG_02:v:2'
  ts=[t for t in base['tracks'] if t['id'] in tids and t['net']=='SIG_02'];vs=[v for v in base['vias'] if v['id']==vid and v['net']=='SIG_02']
  if len(ts)!=2 or len(vs)!=1:raise ValueError('expected original escape geometry')
  c['tracks'].extend(deepcopy(ts));c['vias'].extend(deepcopy(vs));retained={'U1:F3':vid};record({'stage':'retained_escape','pad':'U1:F3','tracks':sorted(tids),'via':vid})
 for k in objects:c[k].extend(deepcopy(objects[k]))
 if not clean(audit(c)):record({'stage':'target','status':'blocked','reason':'fixed or shared copper conflict'});return False
 checked=audit_bga_bundle(c,qs[target],rr[target]['target_length_mm'],expected_vias=rr[target]['via_count_per_signal']);record({'stage':'target','status':checked['status'],'violations':checked['violations']})
 if checked['status']!='accepted':return False
 reports=deepcopy(prior);reports[target]=rr[target];timing=[k for k in blockers if k in qs];normal=[k for k in blockers if k in ordinary]
 for k in timing:
  q=deepcopy(qs[k]);q['baseline_digest']=digest(c);q['bundle_routing'].update(max_layouts=8,max_tuning_trials=120,max_partition_states=12)
  layers=[prior[k]['trunk_layer']]+[l for l in SIGNAL if l!=prior[k]['trunk_layer']]
  for layer in layers:
   try:d,r=bounded(lambda:route_bga_bundle(c,q,[layer],force_escape=layer!='F.Cu',escape_width=.1,channel_escape=True,max_launch_trials=8,max_channel_trials=8),seconds)
   except (TrialTimeout,ValueError) as e:d=c;r={'status':'blocked','reason':str(e)}
   record({'stage':'restore_timing','unit':k,'layer':layer,'status':r['status'],'reason':r.get('reason'),'layer_attempts':r.get('layer_attempts',[])})
   if r['status']=='accepted':c=d;reports[k]=r;break
  else:return False
 # Reserve ordinary endpoints together. Replaying the target does not grant it
 # permission to consume the last escape site of an ordinary victim.
 req=[{'id':p['id'],'banks':[[p['id']]]} for p in c['pads'] if p['net'] in normal and p['part'].startswith('U') and p['id'] not in retained]
 b,ar=allocate_bga_sites(c,req);record({'stage':'reserve','assigned':ar['assigned_pads'],'requested':ar['requested_pads'],'allocations':{k:v['shifts'] for k,v in ar['allocations'].items()}});kernel=load_kernel()
 for order in [normal,list(reversed(normal))]:
  c=deepcopy(b)
  for n in order:
   pp=[p['id'] for p in c['pads'] if p['net']==n];q={'schema':'pcb-route-branch/1','baseline_digest':digest(c),'net':n,'terminals':pp,'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':RAILS,'width_mm':.1,'grid_mm':.1,'max_length_mm':120.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'access_vias':{**{p:'bga:v:'+p for p in pp if p in ar['allocations']},**{p:retained[p] for p in pp if p in retained}},'max_turn_deg':45,'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
   def branch(bb,qq):
    try:return bounded(lambda:route_two_terminal(bb,qq,kernel),min(seconds,12))
    except (TrialTimeout,ValueError) as e:return bb,{'status':'blocked','reason':str(e)}
   d,r=route_ordinary_tree(c,q,max_trials=4,branch_router=branch);record({'stage':'restore_ordinary','order':order,'net':n,'status':r['status'],'attempts':r.get('attempts')})
   if r['status']!='accepted':break
   c=d
  else:
   c=filled_like(c,old);save(out,'candidate-filled',c);save(out,'candidate-audit',audit(c));save(out,'candidate-timing-reports',reports);_,gate=commit_if_improved(old,c,before=before);record({'stage':'final','gate':gate})
   if gate['status']!='accepted':continue
   if any(audit_bga_bundle(c,qs[k],r['target_length_mm'],expected_vias=r['via_count_per_signal'])['status']!='accepted' for k,r in reports.items() if r['status']=='accepted'):continue
   for n in ('baseline.json','intents.json','fp-lib-table','baseline.kicad_sch','ball-map.csv'):shutil.copy2(source/n,out/n)
   shutil.copytree(source/'libraries',out/'libraries',dirs_exist_ok=True);save(out,'timing-reports',reports);save(out,'power-improved-audit',audit(c));native,na=export(out,'power-improved',c);assert clean(na) and na['joined_links']==gate['candidate_links'];log.update(status='accepted',rolled_back=False);save(out,'guided-timing-exchange',log);print('ACCEPTED',na['joined_links'],flush=True);return True
 return False

if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('source',type=Path);p.add_argument('reference',type=Path);p.add_argument('out',type=Path);p.add_argument('target');p.add_argument('--seconds',type=int,default=20);p.add_argument('--retain-sig02-escape',action='store_true');a=p.parse_args();raise SystemExit(0 if run(a.source,a.reference,a.out,a.target,a.seconds,a.retain_sig02_escape) else 2)
