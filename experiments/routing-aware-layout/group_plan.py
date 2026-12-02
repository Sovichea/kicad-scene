"""Bounded hierarchy-aware floorplanning experiment on extracted geometry.
Sheet UUIDs define identity; names are configuration/display aliases only.
Preserve critical/locked positions, relocate explicitly flexible passives.
Regions and electrical roles are engineer-provided intent, not inferred limits.
"""
import copy, json, math, itertools
from pathlib import Path
from shapely.geometry import box, Point
from escape_placement import pose
D=Path(__file__).resolve().parent

def membership(h, parts):
    refs=[p['ref'] for p in parts]
    if len(refs)!=len(set(refs)):raise ValueError('duplicate board reference')
    names={};owners={};ids=set()
    for s in h['sheets']:
        uid='/'+h['root_uuid']+'/'+s['id']
        if uid in ids or s['name'] in names:raise ValueError('duplicate sheet identity')
        ids.add(uid);names[s['name']]=uid
        for ref in s['refs'].split():
            if ref in owners:raise ValueError('ambiguous reference '+ref)
            owners[ref]=uid
    extra=set(h['board_only'])
    if extra&owners.keys() or set(refs)!=set(owners)|extra:raise ValueError('unmapped/missing footprints')
    for ref in extra:owners[ref]='board-only'
    return owners,names

def validate_intent(parts,h,c):
    owners,names=membership(h,parts);lookup={p['ref']:p for p in parts}
    if set(c['groups'])!=set(names):raise ValueError('intent sheet mismatch')
    for name,g in c['groups'].items():
        if owners.get(g['primary'])!=names[name]:raise ValueError('foreign primary')
        for ref in g['flexible']:
            if owners.get(ref)!=names[name] or lookup[ref]['fixed']:raise ValueError('invalid flexible ref '+ref)
    return owners,names

def distance_to_region(p,region):
    return Point(*p['origin']).distance(box(*region))

def report(parts,h,c):
    owners,names=validate_intent(parts,h,c);out={}
    for name,g in c['groups'].items():
        pp=[p for p in parts if owners[p['ref']]==names[name]];a=next(p for p in pp if p['ref']==g['primary']);region=box(*g['region']);exceptions=g.get('exceptions',{})
        out[name]={'members':len(pp),'fixed':[p['ref'] for p in pp if p['fixed']], 'outside_region':[p['ref'] for p in pp if not p['fixed'] and p['ref'] not in exceptions and not region.covers(box(*p['world_box']))], 'declared_exceptions':exceptions,'mean_anchor_distance_mm':round(sum(math.dist(p['origin'],a['origin']) for p in pp)/len(pp),3),'flexible_distance_outside_mm':round(sum(distance_to_region(p,g['region']) for p in pp if p['ref'] in g['flexible']),3)}
    return out

def plan(parts,h,c):
    owners,names=validate_intent(parts,h,c);lookup={p['ref']:copy.deepcopy(p) for p in parts};moves=[];gap=c['placement_gap_mm'];step=c['grid_mm'];board=box(54.25,50.25,106.75,94.75)
    for name,g in sorted(c['groups'].items(),key=lambda x:(x[1]['priority'],x[0])):
        if not g['flexible']:continue
        region=box(*g['region']).intersection(board);keep=[box(*b) for b in g.get('fanout_keepclear',[])];flex=set(g['flexible']);anchor=lookup[g['primary']]['origin'];obstacles=[box(*p['world_box']) for r,p in lookup.items() if r not in flex]
        # Enumerate legal locations. Pick constrained components first; no preference
        # for hugging the IC: distance cost is to the group's available interior.
        slots={};l,t,r,b=region.bounds;cx,cy=region.centroid.coords[0]
        for ref in sorted(flex):
            src=lookup[ref];cand=[]
            for i,j,k in itertools.product(range(math.ceil(l/step),math.floor(r/step)+1),range(math.ceil(t/step),math.floor(b/step)+1),range(4)):
                q=pose(src,i*step,j*step,k);bb=box(*q['world_box'])
                if not region.covers(bb) or any(bb.distance(o)<gap-1e-7 for o in obstacles) or any(bb.intersects(o) for o in keep):continue
                # Favor compact aligned banks with space for fanout, not shortest pin distance.
                # Aim at a row on the side of the block away from its fixed anchor.
                target=(cx, t+1.0 if anchor[1]>cy else b-1.0)
                score=abs(q['origin'][1]-target[1])*2+abs(q['origin'][0]-target[0])*.15+(.04 if k%2 else 0)
                cand.append((score,q,bb))
            slots[ref]=sorted(cand,key=lambda x:(x[0],x[1]['origin'],x[1]['turn']))
        chosen={};occupied=[]
        for ref in sorted(flex,key=lambda r:(len(slots[r]),r)):
            candidate=next(((q,b) for _,q,b in slots[ref] if all(b.distance(o)>=gap-1e-7 for o in occupied)),None)
            if candidate is None:raise RuntimeError('block placement infeasible: '+name+' '+ref)
            q,b=candidate;occupied.append(b);chosen[ref]=q
        # Atomic block commit only if every flexible part has a feasible pose.
        for ref,q in chosen.items():
            old=lookup[ref];lookup[ref]=q
            if old['origin']!=q['origin'] or old['turn']!=q['turn']:moves.append({'ref':ref,'sheet':name,'from':old['origin'],'to':q['origin'],'turn':q['turn']})
    result=[lookup[p['ref']] for p in parts]
    for a,b in itertools.combinations(result,2):
        if not (a['fixed'] and b['fixed']) and box(*a['world_box']).intersection(box(*b['world_box'])).area>1e-7:raise RuntimeError('overlap '+a['ref']+' '+b['ref'])
    for p,q in zip(parts,result):
        if p['fixed'] and p!=q:raise RuntimeError('anchor changed')
        q['sheet_instance']=owners[q['ref']]
    return result,moves

def main():
    h=json.loads((D/'hierarchy.json').read_text());c=json.loads((D/'group_intent.json').read_text());p=json.loads((D/'layer_baseline_placement.json').read_text());before=report(p,h,c);q,moves=plan(p,h,c);after=report(q,h,c)
    (D/'placement.json').write_text(json.dumps(q,indent=2));(D/'group_report.json').write_text(json.dumps({'before':before,'after':after,'moves':moves},indent=2));print(json.dumps({'before':before,'after':after,'moves':moves},indent=2))
if __name__=='__main__':main()
