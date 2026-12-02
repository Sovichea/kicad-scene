"""Stage local sheet connections before inter-sheet routing, with preserved TPMS trial."""
import json, math
from pathlib import Path
from group_plan import membership
D=Path(__file__).resolve().parent

def tree(pads):
    if not pads:return []
    used=[pads[0]];rest=list(pads[1:]);out=[]
    while rest:
        _,i,j=min((math.dist((a['x'],a['y']),(b['x'],b['y'])),i,j) for i,a in enumerate(used) for j,b in enumerate(rest));q=rest.pop(j);out.append((used[i],q));used.append(q)
    return out

def schedule(npads,owners,priority,order):
    ranks={n:i for i,n in enumerate(order)};local={g:[] for g in priority};cross=[]
    for n,pads in npads.items():
        if not 0<n<56 or n==39:continue
        groups={}
        for p in pads:groups.setdefault(owners[p['ref']],[]).append(p)
        for g,pp in groups.items():
            if g not in local:raise ValueError('electrical pad without sheet')
            local[g].extend((n,a,b) for a,b in tree(pp))
        ids=sorted(groups,key=lambda g:(priority[g],g));used=ids[:1];rest=ids[1:]
        while rest:
            _,i,j,k,m=min((math.dist((a['x'],a['y']),(b['x'],b['y'])),i,j,k,m) for i,g in enumerate(used) for j,h in enumerate(rest) for k,a in enumerate(groups[g]) for m,b in enumerate(groups[h]));cross.append((n,groups[used[i]][k],groups[rest[j]][m]));used.append(rest.pop(j))
    def key(e):return (ranks.get(e[0],999),e[0])
    return [(g,sorted(local[g],key=key)) for g in sorted(local,key=lambda g:(priority[g],g))],sorted(cross,key=key)

def reserve_escapes(R, C):
    """Reserve explicit legal outward pad-to-via paths before other routing.
    Failed requests remain failures; do not fabricate via accessibility.
    """
    reserved={};records=[]
    for g in sorted(C['groups'].values(),key=lambda g:g['priority']):
        for req in g.get('reserve_escape',[]):
            ref,pin=req['ref'],req['pin'];dx,dy=req['direction']
            if abs(dx)+abs(dy)!=1:raise ValueError('escape direction must be axial')
            p=next(p for p in R.pad_records if p['ref']==ref and p['pin']==pin and p['net'] and not p['drill'] and p['shape'] not in ('p','b','n'))
            n=p['net'];w=.13;b,v=R.masks(n,w);sx,sy,_=R.node(p);opts=[]
            # Distances are trial-search parameters, not universal design rules.
            for along in range(12,37):
                for across in range(-8,9):
                    x=sx+dx*along-dy*across;y=sy+dy*along+dx*across
                    if 0<=x<R.W and 0<=y<R.H and v[y,x] and not b[0,y,x]:opts.append((along+2*abs(across),x,y))
            for _,x,y in sorted(opts)[:80]:
                path=R.run(b,v,(sx,sy,0),(x,y,0),0)
                if path and len(path)*R.S<=2.5:
                    R.commit(n,path,w);at=R.mm(x,y);R.stamp_via(n,at);reserved[(ref,pin)]={**p,'x':at[0],'y':at[1],'drill':R.DR};records.append({'ref':ref,'pin':pin,'net':n,'status':'reserved','at':at});break
            else:records.append({'ref':ref,'pin':pin,'net':n,'status':'unavailable'})
    return reserved,records

def main():
    import route as R
    import apply_plan as A
    H=json.loads((D/'hierarchy.json').read_text());C=json.loads((D/'group_intent.json').read_text());OWN,NAMES=membership(H,R.parts)
    priority={NAMES[n]:c['priority'] for n,c in C['groups'].items()}
    local,cross=schedule(R.npads,OWN,priority,R.order);stages=[]
    reserved,escapes=reserve_escapes(R,C);print("escape reservations",escapes,flush=True)
    for g,links in local:
        name=next(n for n,id in NAMES.items() if id==g);before=len(R.failures)
        critical=[e for e in links if e[0] in R.RF|R.HOT|R.USB|{21,22}];ordinary=[e for e in links if e not in critical]
        for n,a,b in critical:R.routepair(n,a,b)
        R.attach_ground([p for p in R.smd if OWN[p['ref']]==g])
        for n,a,b in ordinary:R.routepair(n,a,b)
        stages.append(dict(sheet=name,local_links=len(links),failed_attempts=len(R.failures)-before));print('local',stages[-1],flush=True)
    before=len(R.failures)
    for n,a,b in cross:R.routepair(n,reserved.get((a['ref'],a['pin']),a),reserved.get((b['ref'],b['pin']),b))
    stages.append(dict(sheet='inter-sheet',local_links=len(cross),failed_attempts=len(R.failures)-before));print('cross',stages[-1],flush=True)
    result=dict(layer_policy=json.loads((D/'layer_policy.json').read_text()),schema='ct200h-layout-experiment/4',source_revision=H['source_revision'],outline=[54,50,107,95],units='mm',layers=['F.Cu','In1.Cu','In2.Cu','B.Cu'],nets=R.nets,parts=R.parts,traces=R.traces,vias=R.vias,attempts=R.attempts,ground_attachments=R.gpass,unrouted=R.failures,plane_intent=['In1.Cu:GND primary reference, no signal tracks','In2.Cu:GND with selective signal routing, unfilled'],limitations=['conservative pad envelopes; no native DRC','staged sheet routing is sequential, not region-contained or globally optimal','coupled pairs, PDN and RF performance not validated'],group_stages=stages,escape_reservations=escapes)
    (D/'candidate.json').write_text(json.dumps(result,indent=2));(D/'stage_report.json').write_text(json.dumps(stages,indent=2));print('RESULT',len(R.traces),len(R.vias),len(R.failures),flush=True)
if __name__=='__main__':main()
