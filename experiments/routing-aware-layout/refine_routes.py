"""Bounded sequential refinement of explicitly authorized two-terminal front-SMD nets.
Geometry only. Every unlisted net and all component poses and power regions are protected.
"""
import copy,json,math,os
from pathlib import Path
from collections import defaultdict
from negotiation import audit,bind,reroute,digest,CHECKS
from fill_planes import fill
from layer_policy import LayerPolicy,LAYERS
from usb_chain import report as usb_report
from pair_route import terminal
D=Path(__file__).resolve().parent

def metrics(c,n,policy,grid):
    ts=[t for t in c['traces'] if t['net']==n];vs=[v for v in c['vias'] if v['net']==n];adj=defaultdict(list);length=weighted=turncost=0.;bends=0
    for t in ts:
        a,b=tuple(t['a']),tuple(t['b']);l=t['layer'];d=math.dist(a,b);length+=d;weighted+=d*policy.weights[LAYERS.index(l)]/grid
        adj[l,a].append(b);adj[l,b].append(a)
    for (_,p),q in adj.items():
        if len(q)!=2:continue
        a,b=q;u=(p[0]-a[0],p[1]-a[1]);v=(b[0]-p[0],b[1]-p[1]);theta=abs(math.degrees(math.atan2(u[0]*v[1]-u[1]*v[0],u[0]*v[0]+u[1]*v[1])))
        if theta>1e-5:bends+=1;turncost+=policy.bend+policy.extra_turn*max(0,theta/45-1)
    extra=sum(any(l=='In2.Cu' and math.dist(p,v['at'])<1e-6 for l,p in adj) for v in vs)
    return dict(length_mm=length,vias=len(vs),bends=bends,segments=len(ts),inner_mm=sum(math.dist(t['a'],t['b']) for t in ts if t['layer']=='In2.Cu'),cost=weighted+turncost+len(vs)*policy.via+extra*policy.inner_via)

def validate(base,cfg):
    if cfg['schema']!='route-refinement/1' or cfg['baseline_digest']!=digest(base):raise ValueError('unsupported or stale intent')
    if cfg['grid_mm']!=.05 or not 0<len(cfg['nets'])<=12:raise ValueError('unsupported grid or net budget')
    if set(cfg['nets'])&set(cfg['protected_nets']):raise ValueError('protected net')
    multipliers=cfg['via_cost_multipliers']
    if not 0<len(multipliers)<=4 or any(type(v) not in (int,float) or not math.isfinite(v) or not 1<=v<=8 for v in multipliers):raise ValueError('invalid via cost trials')
    LayerPolicy(cfg['layer_policy'])
    for name,rule in cfg['nets'].items():
        n=base['nets'].index(name);pads=[(f['ref'],p) for f in base['parts'] for p in f['world_pads'] if p['net']==n and p['shape']!='p'];ts=[t for t in base['traces'] if t['net']==n]
        if len(pads)!=2 or any(p['drill'] or p['shape'] in ('b','n') for _,p in pads):raise ValueError('only two front SMD terminals supported')
        if {tuple(v) for v in rule['terminals']}!={(r,p['pin']) for r,p in pads}:raise ValueError('terminal identity mismatch')
        if not ts or any(t['width']!=rule['width_mm'] for t in ts) or any(p['net']==n for p in base['power_polygons']):raise ValueError('unsupported width or region')
        if type(rule['max_layer']) is not int or rule['max_layer'] not in (1,2) or len(rule['region_mm'])!=4 or not all(math.isfinite(x) for x in rule['region_mm']):raise ValueError('invalid geometry intent')
        x0,y0,x1,y1=rule['region_mm']
        if not (x0<x1 and y0<y1 and math.isfinite(rule['width_mm']) and rule['width_mm']>0):raise ValueError('invalid crop or width')
        if any(not (x0<=p['x']<=x1 and y0<=p['y']<=y1) for _,p in pads):raise ValueError('terminal outside crop')
    if sum(r['max_layer'] for r in cfg['nets'].values())*len(multipliers)>cfg['max_trials'] or type(cfg['max_trials']) is not int or not 1<=cfg['max_trials']<=48:raise ValueError('trial budget exceeded')
    return True

def improves(old,new):
    return new['cost']<old['cost']-1e-6 and new['length_mm']<=old['length_mm']+1e-6 and new['vias']<=old['vias'] and new['bends']<=old['bends']

def gate(base,c,n,before,after):
    for k in ('parts','nets','outline','layers','power_polygons'):
        if base[k]!=c[k]:raise ValueError('protected geometry changed: '+k)
    for k in ('traces','vias'):
        if [t for t in base[k] if t['net']!=n]!=[t for t in c[k] if t['net']!=n]:raise ValueError('foreign copper changed')
    s=after['summary'];o=before['summary']
    if any(s[k] for k in CHECKS):raise ValueError('geometry violation')
    if s['native_pad_envelope_clearance_pairs']!=o['native_pad_envelope_clearance_pairs'] or s['fixed_bbox_overlaps']!=o['fixed_bbox_overlaps']:raise ValueError('baseline defects changed')
    if after['net_connectivity']!=before['net_connectivity'] or s['ground']!=o['ground']:raise ValueError('connectivity regression')
    if s['non_ground_geometric_links_connected']!=s['non_ground_geometric_links_required'] or s['ground']['model_connected_groups']!=1 or s['ground']['attached']!=s['ground']['terminals']:raise ValueError('incomplete baseline or candidate')
    if any(x['components']!=1 for x in c['plane_report']['layers'].values()):raise ValueError('plane fragmentation')
    if usb_report(base)!=usb_report(c):raise ValueError('USB geometry changed')

def run(base,cfg):
    validate(base,cfg);policy=LayerPolicy(cfg['layer_policy']);kernel=bind();grid=cfg['grid_mm'];current=copy.deepcopy(base);initial=audit(base);au=initial;rows=[]
    for name,rule in cfg['nets'].items():
        n=base['nets'].index(name);old=metrics(current,n,policy,grid);row={'net':name,'before':old,'trials':[],'status':'unchanged'};winner=None
        for allow,multiplier in ((a,m) for a in range(1,rule['max_layer']+1) for m in cfg['via_cost_multipliers']):
            item={'max_layer':allow,'via_cost_multiplier':multiplier,'status':'rejected'};row['trials'].append(item);c=copy.deepcopy(current);c['traces']=[t for t in c['traces'] if t['net']!=n];c['vias']=[v for v in c['vias'] if v['net']!=n]
            a,b=[terminal(c,*v,n) for v in rule['terminals']];r={**rule,'max_layer':allow,'max_length_mm':old['length_mm']+1e-6,'max_vias':old['vias']}
            try:
                search_policy=copy.deepcopy(policy);search_policy.via*=multiplier;search_policy.values[3]=search_policy.via
                rep=reroute(c,n,a,b,r,grid,search_policy,kernel)
                if rep is None:raise ValueError('bounded route unavailable within budgets')
                new=metrics(c,n,policy,grid);item['metrics']=new
                if not improves(old,new):raise ValueError('non-improving geometric metrics')
                f,p=fill(c);c['plane_fills']=f;c['plane_report']=p;after=audit(c);gate(current,c,n,au,after);item['status']='feasible'
                if winner is None or new['cost']<winner[0]:winner=(new['cost'],c,after,new,allow,multiplier)
            except ValueError as e:item['reason']=str(e)
            print(name,allow,multiplier,item['status'],item.get('reason',item.get('metrics')),flush=True)
        if winner:_,current,au,row['after'],row['selected_max_layer'],row['selected_via_cost_multiplier']=winner;row['status']='accepted'
        rows.append(row)
    report=dict(schema='route-refinement-report/1',intent_digest=digest(cfg),baseline_digest=digest(base),candidate_digest=digest(current),trials=rows,baseline=initial['summary'],final=au['summary'],plane_report=current['plane_report'],scope='Single deterministic sweep of explicit two-terminal nets; geometry only; no global optimality, native DRC or EMC acceptance.')
    return current,au,report

def main():
    base=json.loads((D/'v9_candidate.json').read_text());cfg=json.loads((D/'refinement_intent.json').read_text());c,au,r=run(base,cfg)
    for name,value in [('v10_candidate.json',c),('v10_audit.json',au),('refinement_report.json',r)]:
        p=D/name;tmp=p.with_suffix('.tmp');tmp.write_text(json.dumps(value,indent=2 if name.endswith('report.json') else None,separators=None if name.endswith('report.json') else (',',':'),allow_nan=False));os.replace(tmp,p)
    print('accepted',sum(t['status']=='accepted' for t in r['trials']),r['baseline']['route_length_mm'],r['final']['route_length_mm'],flush=True)
if __name__=='__main__':main()
