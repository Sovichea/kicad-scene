from pathlib import Path
from copy import deepcopy
import json,math
from benchmark_six_layer_bga import SIGNAL,PROTECTED,RAILS,bounded,TrialTimeout,save
from recover_bga_congestion import filled_like
from kicad_scene.routing.geometry import audit,digest
from kicad_scene.routing.transaction import route_two_terminal
from kicad_scene.routing.kernel import load_kernel
from kicad_scene.routing.bga_negotiation import commit_if_improved
from kicad_scene.routing.timing_bundle import _angular
import sys
p=Path(sys.argv[1]);o=Path(sys.argv[2]);o.mkdir(parents=True,exist_ok=True);old=json.loads((p/'power-improved.json').read_text());b=deepcopy(old);b['regions']=[];old_a=audit(old);pads={p['id']:p for p in b['pads']};n='VDD_1V8';groups=old_a['nets'][n]['groups'];a=next(g[0] for g in groups if len(g)==1);targets=sorted((p for g in groups if len(g)>1 for p in g),key=lambda z:math.dist(pads[a]['at'],pads[z]['at']));access={v['id'].removeprefix('bga:v:'):v['id'] for v in b['vias'] if v['net']==n and v['id'].startswith('bga:v:')};kernel=load_kernel();results=[]
for z in targets[:3]:
 for width in (.25,.15):
  q={'schema':'pcb-route-branch/1','baseline_digest':digest(b),'net':n,'terminals':[a,z],'active_layers':SIGNAL,'protected_layers':PROTECTED,'protected_nets':[r for r in RAILS if r!=n],'width_mm':width,'grid_mm':.1,'max_length_mm':65.,'via_diameter_mm':.48,'via_drill_mm':.25,'max_vias':4,'max_cells':500000,'region_mm':[.5,.5,75.5,46.5],'connected_access':True,'access_vias':{k:access[k] for k in (a,z)},'costs':{'layer_weights':[1.,1.,1.25],'via':5.,'secondary_via_extra':1.,'bend':.3,'extra_turn':1.}}
  try:c,r=bounded(lambda:route_two_terminal(b,q,kernel),12)
  except (TrialTimeout,ValueError) as e:c=b;r={'status':'blocked','reason':str(e)}
  print(z,width,r['status'],r.get('reason'),flush=True);results.append({'terminal':z,'width_mm':width,'report':r});save(o,'last-supply-trials',results)
  if r['status']=='accepted' and not _angular(c,{n})['violations']:
   c=filled_like(c,old);selected,gate=commit_if_improved(old,c);print(gate,flush=True);results[-1]['gate']=gate;save(o,'last-supply-trials',results)
   if gate['status']=='accepted':save(o,'last-supply-board',selected);raise SystemExit
