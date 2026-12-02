"""Bounded connectivity repair based on independent copper-component audit.
Connect alternate terminals, not merely retrying the failed MST edge.
"""
import json, math, subprocess, sys
from pathlib import Path
from layer_policy import endpoint_layers
import route as R
D=Path(__file__).parent
r=json.loads((D/'candidate.json').read_text());a=json.loads((D/'audit.json').read_text())
for t in r['traces']:R.stamp_segment(t['net'],['F.Cu','B.Cu','In2.Cu'].index(t['layer']),t['a'],t['b'],t['width'])
for v in r['vias']:R.stamp_via(v['net'],v['at'])
lookup={R.label(p):p for p in R.pad_records if p['shape'] not in ('p','n','b')}
R.attempts.extend(r['attempts']);R.gpass.extend(r['ground_attachments']);R.failures.extend(r['unrouted'])
log=[]
def try_link(n,p,q):
    allow=0 if n in R.RF or n in (51,52,53) else 2 if n in R.INNER_ALLOWED else 1
    # For oscillator nets a 0.13 mm local escape is permitted by project min-track rule.
    widths=[.2,.13] if n not in R.RF or n in (5,6) else [.2]
    for w in widths:
        b,v=R.masks(n,w);best=None
        for sl in endpoint_layers(p,allow):
            for tl in endpoint_layers(q,allow):
                if allow==0 and sl!=tl:continue
                path=R.run(b,v,R.node(p,sl),R.node(q,tl),allow)
                if path:
                    cost=R.policy.score(path)
                    if best is None or cost<best[0]:best=(cost,path)
        if best:
            R.commit(n,best[1],w);log.append(dict(net=n,a=R.label(p),b=R.label(q),width=w,status='repaired'));return True
    return False
# Try pairs connecting independently measured disconnected components, shortest first.
for net,g in sorted(a['net_connectivity'].items(),key=lambda t:(t[0] not in (R.nets[5],R.nets[6]), t[0])):
    groups=g['unconnected_groups'];n=R.nets.index(net)
    if not groups:continue
    while len(groups)>1:
        pairs=[]
        for i,u in enumerate(groups):
            for j in range(i+1,len(groups)):
                for k in u:
                    for v in groups[j]:
                        p,q=lookup[k],lookup[v];pairs.append((math.hypot(p['x']-q['x'],p['y']-q['y']),i,j,k,v))
        done=False
        for _,i,j,k,v in sorted(pairs)[:10]:
            if try_link(n,lookup[k],lookup[v]):groups[i]+=groups.pop(j);done=True;break
        if not done:break
    print('repair net',net,'remaining groups',len(groups),flush=True)
# Retry local ground attachments with the updated occupancy and additional same-net terminals.
for label in a['summary']['ground']['unattached']:
    p=lookup[label];before=len(R.gpass);R.attach_ground([p]);
    print('repair ground',label,R.gpass[-1]['status'],flush=True)
# Keep original attempt history and rebuild explicit unresolved connection markers from final audit later.
r['traces']=R.traces;r['vias']=R.vias;r['repair_attempts']=log;r['ground_attachments']=R.gpass
(D/'candidate.json').write_text(json.dumps(r,indent=2));(D/'repair_log.json').write_text(json.dumps(log,indent=2));print('repair added',len(log),'successful connections',flush=True)
