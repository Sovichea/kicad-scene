"""Independently verify add-only native routing, scoped closure and unchanged sources.
Expected opens outside the selected group are deferred, not a final DRC pass.
"""
import argparse,collections,hashlib,json,re
from pathlib import Path
from kicad_scene.sexpr import parse_file,child_all,tag,value

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def grouped_opens(d):
 counts=collections.Counter()
 for item in d['unconnected_items']:
  nets={m.group(1) for row in item['items'] for m in re.finditer(r'\[([^\]]+)\]',row['description'])}
  if len(nets)!=1:raise ValueError('unresolved open net identity: '+str(item))
  counts[nets.pop()]+=1
 return counts

def verify(src,dst,base_drc,final_drc,plan,closed_nets):
 src,dst=map(Path,(src,dst));a,b=map(parse_file,(src,dst));kinds={'segment','arc','via','zone'}
 # Compare all footprint, stackup, board settings, drawings, etc., exactly.
 same=[x for x in a if tag(x) not in kinds]==[x for x in b if tag(x) not in kinds]
 old={value(x,'uuid'):x for x in a if tag(x) in kinds};new={value(x,'uuid'):x for x in b if tag(x) in kinds}
 # Existing zones may have changed derived fill, which this deliberately narrow first-route verifier does not permit.
 preserved=all(new.get(u)==x for u,x in old.items());added=[x for u,x in new.items() if u not in old]
 def coords(q,k):return tuple(round(float(s),5) for s in child_all(q,k)[0][1:])
 def track_key(x):return (value(x,'net'),value(x,'layer'),round(float(value(x,'width')),5),tuple(sorted((coords(x,'start'),coords(x,'end')))))
 expected=collections.Counter((t['net'],t['layer'],round(t['width'],5),tuple(sorted((tuple(round(v,5) for v in p),tuple(round(v,5) for v in q))))) for t in plan.get('tracks',[]) for p,q in zip(t['points'],t['points'][1:]))
 actual=collections.Counter(track_key(x) for x in added if tag(x)=='segment')
 via_actual=collections.Counter((value(x,'net'),coords(x,'at'),round(float(value(x,'size')),5),round(float(value(x,'drill')),5)) for x in added if tag(x)=='via')
 via_expected=collections.Counter((v['net'],tuple(round(q,5) for q in v['at']),round(v['diameter'],5),round(v['drill'],5)) for v in plan.get('vias',[]))
 zones=[x for x in added if tag(x)=='zone'];zone_actual=collections.Counter((value(z,'net'),value(z,'layer'),value(z,'name')) for z in zones);zone_expected=collections.Counter((z['net'],z['layer'],z['name']) for z in plan.get('zones',[]))
 scope_exact=expected==actual and via_expected==via_actual and zone_expected==zone_actual and all(tag(x) in {'segment','via','zone'} for x in added)
 before,after=grouped_opens(base_drc),grouped_opens(final_drc)
 closure=all(before[n]>0 and after[n]==0 for n in closed_nets);monotonic=all(v<=before[n] for n,v in after.items())
 old_warn=collections.Counter((x['type'],x['description'],tuple(sorted(i['uuid'] for i in x['items']))) for x in base_drc['violations']);new_warn=collections.Counter((x['type'],x['description'],tuple(sorted(i['uuid'] for i in x['items']))) for x in final_drc['violations'])
 no_new_findings=not (new_warn-old_warn) and not any(x['severity']=='error' for x in final_drc['violations'])
 sources={str(p.relative_to(src.parent)): (dst.parent/p.relative_to(src.parent)).is_file() and digest(p)==digest(dst.parent/p.relative_to(src.parent)) for p in src.parent.rglob('*') if p.is_file() and p!=src and p.suffix not in ('.kicad_prl','.lck') and '.z2ems' not in p.parts}
 r={'nonrouting_identical':same,'prior_copper_preserved':preserved,'scope_exact':scope_exact,'closed_nets':list(closed_nets),'selected_closure':closure,'opens_monotonic':monotonic,'opens_before':sum(before.values()),'opens_after':sum(after.values()),'opens_by_net_before':dict(before),'opens_by_net_after':dict(after),'no_new_findings':no_new_findings,'schematic_parity_issues':len(final_drc['schematic_parity']),'same_ignored_checks':base_drc['ignored_checks']==final_drc['ignored_checks'],'source_files_unchanged':sources,'added_objects':dict(collections.Counter(tag(x) for x in added)),'final_board_sha256':digest(dst),'final_acceptance':False}
 r['partial_pass']=all((same,preserved,scope_exact,closure,monotonic,no_new_findings,not r['schematic_parity_issues'],r['same_ignored_checks'],all(sources.values())))
 return r
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('src',type=Path);p.add_argument('dst',type=Path);p.add_argument('base_drc',type=Path);p.add_argument('final_drc',type=Path);p.add_argument('plan',type=Path);p.add_argument('output',type=Path);p.add_argument('--close',action='append',required=True);a=p.parse_args();r=verify(a.src,a.dst,*[json.loads(x.read_text()) for x in (a.base_drc,a.final_drc,a.plan)],a.close);a.output.write_text(json.dumps(r,indent=2,sort_keys=True)+'\n');raise SystemExit(0 if r['partial_pass'] else 1)
