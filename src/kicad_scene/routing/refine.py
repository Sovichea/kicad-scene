"""Bounded pre-M3 local placement refinement using private routing evidence.

Never publish trial copper or infer electrical permissions. The control and all
alternatives use the same explicit routing policy, and accepted connections
must not regress. The result is a diagnostic, unrouted placement candidate.
"""
from __future__ import annotations

from ..track_geometry import track_length

import argparse
from collections import defaultdict
from copy import deepcopy
import json
import math
from pathlib import Path

from shapely.strtree import STRtree
from shapely.geometry import LineString

from .autoplace import (_check, _compatible, _integer, _pad_compatible,
                        _pose_inventory, _query_window, _score, _unique)
from .cluster_moves import group_candidates, pose_count, validate_groups
from .loop_geometry import annotate_loops, loop_metrics, loops_preserved
from .geometry import audit, clearance, digest, holes, hole_spacing, positive, shape
from .intent import normalize_board_intent, plane_layers
from .kernel import load_kernel
from .placement import clean, preserves_connections
from .planner import route_board
from .planning import analyze, render_svg
from .preflight import courtyard_overhangs, evaluate


def _strict_audit(board):
    return audit({**board, 'rules': {**board['rules'], 'strict_pad_checks': True}})


def _placement_legal(board, policy):
    """Check the entire starting floorplan, including the inherited policy."""
    parts, pads, anchors, _ = _check(board, policy)
    outside, _ = courtyard_overhangs(board, policy.get('anchor_overhangs'))
    if outside or not clean(_strict_audit(board)):
        raise ValueError('refinement requires a legal complete floorplan')
    interior = shape(board['outline']).buffer(-policy['outline_margin_mm'])
    envelopes = [(p, shape(p['envelope'])) for p in parts.values()]
    for i, (part, envelope) in enumerate(envelopes):
        ref = part['id']
        if ref not in anchors:
            spec = policy['movable'][ref]
            if part.get('angle', 0) % 360 not in {a % 360 for a in spec['angles']}:
                raise ValueError(f'initial angle is not permitted: {ref}')
            if not interior.covers(envelope):
                raise ValueError(f'initial courtyard violates outline margin: {ref}')
            if 'region_mm' in spec:
                x,y,X,Y = spec['region_mm']; u,v = part['origin']
                if not (x <= u <= X and y <= v <= Y):
                    raise ValueError(f'initial origin outside permitted region: {ref}')
        for region in policy.get('placement_keepouts', []):
            if (part.get('layer') in region['sides'] or part.get('layer') not in {'F.Cu','B.Cu'}) and envelope.intersects(shape(region['shape'])):
                raise ValueError(f'initial placement intersects keepout: {ref}')
        for cluster in policy.get('clusters', []):
            if ref in cluster['members'] and 'bounds_mm' in cluster and not shape({'kind':'rect','bounds':cluster['bounds_mm']}).covers(envelope):
                raise ValueError(f'initial placement outside cluster: {ref}')
        if any(not _compatible((part,envelope), other, policy['courtyard_gap_mm']) for other in envelopes[i+1:]):
            raise ValueError('initial courtyard gap violates placement policy')
    if _score(board['parts'],board['pads'],policy) is None:
        raise ValueError('initial placement violates critical pad distance or loop limits')
    return anchors


def _route_policy(board, raw):
    # Diagnostic whole-board trials use an explicit legacy/demo intent or
    # approved per-net nominal values. Normalization must not substitute a
    # manufacturing minimum (or library fallback) for missing design widths.
    intent = deepcopy(raw)
    if intent.get('baseline_digest') is not None:
        raise ValueError('nested route policy must not specify baseline_digest')
    constraints = board.get('constraints') or {}
    fingerprint = board.get('constraints_fingerprint')
    if constraints.get('fingerprint') not in (None,fingerprint):
        raise ValueError('stale routing constraints')
    if set(intent.get('nets',{}))-set(board['nets']):
        raise ValueError('route policy names unknown nets')
    for net in board['nets']:
        effective = {**intent.get('defaults',{}), **intent.get('nets',{}).get(net,{})}
        nominal = constraints.get('net_nominal',{}).get(net,{})
        for k,n in [('width_mm','track_width'),('via_diameter_mm','via_diameter'),('via_drill_mm','via_drill')]:
            value = intent.get('nets',{}).get(net,{}).get(k,nominal.get(n) if nominal.get(n) is not None else effective.get(k))
            if value is None:
                raise ValueError(f'missing explicit or class nominal {k}: {net}')
            positive(value)
        if not effective.get('active_layers') or not set(effective['active_layers'])<=set(board['layers']):
            raise ValueError(f'missing or invalid explicit routing layers: {net}')
    if intent.get('planes'):
        planes = plane_layers(intent['planes'])
        if set(intent.get('protected_layers',[])) & {l for ls in planes.values() for l in ls}:
            raise ValueError('diagnostic plane overlaps protected layer')
        if set(intent.get('protected_nets',[])) & set(planes):
            raise ValueError('diagnostic plane uses protected net')
        for k in ('diameter_mm','drill_mm','layer'):
            if k not in intent.get('plane_escape',{}):
                raise ValueError(f'explicit plane escape {k} required')
        escape=intent['plane_escape']
        if escape['layer'] not in board['layers'] or escape['layer'] in intent.get('protected_layers',[]):
            raise ValueError('invalid or protected plane escape layer')
        diameter,drill=positive(escape['diameter_mm']),positive(escape['drill_mm'])
        if diameter<=drill or diameter<(constraints.get('via_diameter_mm') or 0) or drill<(constraints.get('via_drill_mm') or 0) or (diameter-drill)/2<(constraints.get('via_ring_mm') or 0)-1e-9:
            raise ValueError('plane escape dimensions below effective via limits')
    return normalize_board_intent(board,intent,{'fingerprint':fingerprint},constraints)


def _trial(board, policy, placement, kernel):
    if 'preflight' in policy:
        pre = deepcopy(policy['preflight'])
        if pre.get('baseline_digest') is not None:
            raise ValueError('nested preflight must not specify baseline_digest')
        pre['baseline_digest'] = digest(board)
        pre['outline']['anchor_overhangs'] = deepcopy(placement.get('anchor_overhangs',{}))
        copper, report = evaluate(board,pre,kernel)
        groups = {('bundle',*sorted(g['nets'])) for g in report['groups'] if g['status']=='candidate'}
        groups |= {('branch',r['id']) for r in report['branch_trials'] if r['status']=='accepted'}
        fanout = {p for f in report['fanout'] if f['status']=='accepted' for p in f['request']['pads']}
        failures = (sum(g['status']!='candidate' for g in report['groups'])
                    + sum(f['status']!='accepted' for f in report['fanout'])
                    + sum(r['status']!='accepted' for r in report['branch_trials']))
        status = report['status']
    else:
        copper, report = route_board(board,_route_policy(board,policy['board_route']),kernel)
        # Explicit group/fanout requests stay identical across all trials.
        groups = {('group',i) for i,g in enumerate(report.get('groups',[])) if g['status']=='accepted'}
        fanout = {('fanout',i) for i,f in enumerate(report.get('fanout',[])) if f['status']=='accepted'}
        failures = sum(g['status']!='accepted' for g in report.get('groups',[]))+sum(f['status']!='accepted' for f in report.get('fanout',[]))+len(report.get('plane_escape_failures',[]))
        status = report['status']
    result = _strict_audit(copper)
    metrics = {'status':status,'joined_links':result['joined_links'],'required_links':result['required_links'],
               'open_nets':sorted(n for n,g in result['nets'].items() if g['components']>1),
               'geometry_findings':sum(len(result[k]) for k in ('findings','baseline_pad_findings','fixed_overlap')),
               'route_failures':failures,'vias':len(copper['vias']),
               'track_length_mm':round(sum(track_length(t) for t in copper['tracks']),6),
               'trial_digest':digest(copper),
               'accepted_route_units':sorted([list(g) for g in groups],key=str),
               'accepted_fanout_units':sorted(fanout,key=str),
               'branch_outcomes':[{k:r[k] for k in ('id','net','status','reason') if k in r} for r in report.get('branch_trials',[])],
               'group_outcomes':[{k:r[k] for k in ('parts','nets','status','reason','attempts') if k in r} for r in report.get('groups',[])]}
    metrics['critical_loops'] = loop_metrics(board['pads'], placement.get('critical_loops', []))
    rank = (metrics['geometry_findings'], -metrics['joined_links'], failures,
            sum(r['score'] for r in metrics['critical_loops']), metrics['vias'], metrics['track_length_mm'])
    return copper, report, result, groups, fanout, metrics, rank


def _failed_chords(board, policy, trial):
    """Screen only actual failed route requests, not every unrouted net.

    A direct chord intersecting unrelated copper is a candidate obstacle,
    never a proof of the reason the real router failed. Use this information
    solely to diversify the local candidate shortlist.
    """
    report = trial[1]
    pads = {p['id']:p for p in board['pads']}
    rows = []
    if 'preflight' in policy:
        for r in report.get('branch_trials',[]):
            if r['status']=='accepted' or not r.get('intent'):continue
            i=r['intent'];rows.append((r['net'],i['terminals'],i['width_mm'],i['active_layers']))
        for r in report.get('groups',[]):
            if r['status']=='candidate':continue
            for net in r['nets']:
                width=(board.get('constraints') or {}).get('net_nominal',{}).get(net,{}).get('track_width')
                ids=[p['id'] for p in pads.values() if p['net']==net]
                if width is not None and len(ids)==2:
                    rows.append((net,ids,width,policy['preflight']['allowed_layers']))
    else:
        normalized=_route_policy(board,policy['board_route'])
        for r in report.get('attempts',[]):
            if r['status']=='accepted':continue
            settings=normalized['nets'][r['net']]
            rows.append((r['net'],r['terminals'],settings['width_mm'],settings['active_layers']))
    result=[];seen=set()
    for net,ids,width,layers in rows:
        key=(net,tuple(sorted(ids)))
        if key in seen:continue
        seen.add(key)
        a,b=[pads[i] for i in ids]
        if a['at']==b['at']:continue
        result.append((net,{a['part'],b['part']},width,set(layers),LineString([a['at'],b['at']])))
        if len(result)>=64:break
    return result


def _chord_conflicts(board, ref, owned, chords):
    count=0
    for net,ends,width,layers,line in chords:
        if ref in ends:continue
        for pad,geometry in owned:
            common=set(pad['layers'])&layers
            if pad['net']==net or not common:continue
            gap=max(clearance(board,net,pad['net'],l) for l in common)
            if geometry.distance(line)<width/2+gap-1e-5:count+=1
    return count


def _nearby(board, placement, ref, radius, step, max_poses, chords):
    """Enumerate local single-component alternatives with hard geometry checks."""
    part = next(p for p in board['parts'] if p['id']==ref)
    owned = [p for p in board['pads'] if p['part']==ref]
    other_parts = [(p,shape(p['envelope'])) for p in board['parts'] if p['id']!=ref]
    other_pads = [(p,shape(p['shape'])) for p in board['pads'] if p['part']!=ref]
    tree = STRtree([g for _,g in other_pads])
    c=board.get('constraints') or {}
    gap=max(board['rules']['clearance_mm'],c.get('clearance_mm') or 0,
            *board['rules']['net_clearance_mm'].values(),*c.get('net_clearance_mm',{}).values(),
            *(v.get('clearance') or 0 for v in c.get('layers',{}).values()))
    other_holes=holes({**board,'pads':[p for p,_ in other_pads]})
    drill_gap=max(board['rules'].get('smd_drill_clearance_mm',board['rules']['hole_clearance_mm']),c.get('hole_clearance_mm') or 0)
    hole_gap=hole_spacing(board)
    request=deepcopy(placement['movable'][ref]);x,y=part['origin']
    permitted=request.get('region_mm',list(shape(board['outline']).bounds))
    # Align the local grid to the existing pose, not to the global origin.
    count=math.floor(radius/step+1e-8)
    bounds=[x-count*step,y-count*step,x+count*step,y+count*step]
    bounds=[max(bounds[0],x+math.ceil((permitted[0]-x)/step-1e-8)*step),
            max(bounds[1],y+math.ceil((permitted[1]-y)/step-1e-8)*step),
            min(bounds[2],x+math.floor((permitted[2]-x)/step+1e-8)*step),
            min(bounds[3],y+math.floor((permitted[3]-y)/step+1e-8)*step)]
    if bounds[0]>bounds[2] or bounds[1]>bounds[3]:return []
    request['region_mm']=bounds
    local={**placement,'grid_mm':step,'max_grid_poses_per_part':max_poses}
    alternatives=[]
    for p,env,pads,new_drills in _pose_inventory(board,part,owned,request,local):
        if p['origin']==part['origin'] and p.get('angle',0)==part.get('angle',0):continue
        if any(not _compatible((p,env),q,placement['courtyard_gap_mm']) for q in other_parts):continue
        if any(not _pad_compatible(board,a,other_pads[int(j)]) for a in pads for j in tree.query(_query_window(a[1],gap+1e-5))):continue
        if any(g.distance(h)<drill_gap-1e-5 or g.intersects(h) for _,g in pads for _,h,_ in other_holes):continue
        if any(g.distance(h)<hole_gap-1e-5 or g.intersects(h) for _,g,_ in new_drills for _,h,_ in other_holes):continue
        if any(g.distance(h)<drill_gap-1e-5 or g.intersects(h) for _,g,_ in new_drills for _,h in other_pads):continue
        by_id={q['id']:q for q,_ in pads}
        ps=[p if q['id']==ref else q for q in board['parts']]
        qs=[by_id.get(q['id'],q) for q in board['pads']]
        score=_score(ps,qs,placement)
        if score is None:continue
        obstructions=_chord_conflicts(board,ref,pads,chords)
        alternatives.append(((obstructions,*score),math.dist(p['origin'],part['origin']),ref,p['origin'],p.get('angle',0),ps,qs))
    return sorted(alternatives,key=lambda a:a[:5])


def refine(board, policy, kernel=None):
    if policy.get('schema')!='pcb-placement-refine/1' or policy.get('baseline_digest')!=digest(board):
        raise ValueError('invalid or stale refinement policy')
    if ('preflight' in policy)==('board_route' in policy):
        raise ValueError('choose exactly one explicit diagnostic routing policy')
    placement=deepcopy(policy['placement'])
    if placement.get('baseline_digest') is not None:
        raise ValueError('nested placement must not specify baseline_digest')
    placement['baseline_digest']=digest(board)
    anchors=_placement_legal(board,placement)
    refs=_unique(policy['refine_refs'],placement['movable'],'refinement refs')
    if not refs:raise ValueError('no explicitly movable refinement refs')
    move_groups = policy.get('move_groups', [])
    validate_groups(move_groups, refs, [p['id'] for p in board['parts']])
    group_by_id = {g['id']: g for g in move_groups}
    budget=_integer(policy.get('max_route_trials',8),1,32,'route trial budget')
    limit=_integer(policy.get('max_local_poses',128),1,1024,'local pose budget')
    per_round=_integer(policy.get('candidates_per_round',3),1,16,'round trial budget')
    steps=policy['steps_mm'];radius=positive(policy['radius_mm'])
    pose_budget=_integer(policy.get('max_pose_evaluations',8192),1,65536,'total pose budget')
    pose_evaluations=0
    if not isinstance(steps,list) or not 1<=len(steps)<=4 or any(positive(x)>radius for x in steps) or any(a<=b for a,b in zip(steps,steps[1:])):
        raise ValueError('steps must be positive, strictly decreasing and within radius')
    kernel=kernel or load_kernel()
    current=deepcopy(board)
    control=_trial(current,policy,placement,kernel)
    if not clean(control[2]):raise ValueError('control diagnostic copper has geometry findings')
    best=control; rows=[{'id':'control','candidate_digest':digest(current),'metrics':control[5],'decision':'control'}]
    tried={digest(current)};rounds=[]
    for step in steps:
        if len(rows)>=budget:break
        # Focus unresolved endpoints first, then explicit obstacle components.
        chords=_failed_chords(current,policy,best)
        open_nets={row[0] for row in chords} or set(best[5]['open_nets'])
        counts=defaultdict(int);by_part=defaultdict(list)
        for p in current['pads']:
            if p['net'] in open_nets:counts[p['part']]+=1
            if p['part'] in refs:by_part[p['part']].append((p,shape(p['shape'])))
        blockers={ref:_chord_conflicts(current,ref,by_part[ref],chords) for ref in refs}
        # Keep one best alternative per permitted ref/orientation before
        # repeating a component, so a short-wire surrogate cannot consume all
        # expensive trials on one footprint or exclude a useful rotation.
        buckets=[]; considered=0; budget_exhausted=False
        # Coordinated candidates are explicit, rigid moves of a group. Check
        # the complete joint pose (never require a legal intermediate pose).
        for group in sorted(move_groups, key=lambda g: (-sum(blockers[r] for r in g['members']), g['id'])):
            upper = pose_count(group, radius, step)
            if upper > limit or pose_evaluations + upper > pose_budget:
                budget_exhausted = True
                continue
            pose_evaluations += upper
            options = []
            for candidate, poses in group_candidates(current, placement, group, radius, step, limit):
                try:
                    _placement_legal(candidate, {**placement, 'baseline_digest': digest(candidate)})
                except ValueError:
                    continue
                score = _score(candidate['parts'], candidate['pads'], placement)
                moved = set(poses)
                # Strict audit does not forbid every same-net pad overlap;
                # keep the placement prefilter's stricter physical policy.
                owned = [(p, shape(p['shape'])) for p in candidate['pads'] if p['part'] in moved]
                others = [(p, shape(p['shape'])) for p in candidate['pads'] if p['part'] not in moved]
                if any(not _pad_compatible(candidate, a, b) for a in owned for b in others):
                    continue
                owned_ids = {p['id'] for p, _ in owned}
                all_holes = holes(candidate)
                own_holes = [g for identifier, g, _ in all_holes if identifier in owned_ids]
                other_holes = [g for identifier, g, _ in all_holes if identifier not in owned_ids]
                drill_gap = max(candidate['rules'].get('smd_drill_clearance_mm', candidate['rules']['hole_clearance_mm']),
                                (candidate.get('constraints') or {}).get('hole_clearance_mm') or 0)
                if any(g.distance(h) < drill_gap-1e-5 or g.intersects(h) for _,g in owned for h in other_holes):
                    continue
                if any(g.distance(h) < drill_gap-1e-5 or g.intersects(h) for _,g in others for h in own_holes):
                    continue
                conflicts = sum(_chord_conflicts(candidate, r, [p for p in owned if p[0]['part']==r], chords) for r in moved)
                displacement = sum(math.dist(poses[p['id']]['origin'], p['origin']) for p in current['parts'] if p['id'] in moved)
                root_pose = poses[group['root']]
                options.append(((conflicts, *score), displacement, group['id'], root_pose['origin'], root_pose['angle'], candidate['parts'], candidate['pads']))
            considered += len(options)
            if options:
                buckets.append((group['id'], sorted(options, key=lambda a: a[:5])))
        for ref in sorted(refs,key=lambda r:(-blockers[r],-counts[r],r)):
            upper=(2*math.floor(radius/step+1e-8)+1)**2*len(placement['movable'][ref]['angles'])
            if pose_evaluations+upper>pose_budget:
                budget_exhausted=True;break
            pose_evaluations+=upper
            options=_nearby(current,placement,ref,radius,step,limit,chords);considered+=len(options)
            by_angle=defaultdict(list)
            for option in options:by_angle[option[4]].append(option)
            if by_angle:
                # Round-robin distinct orientations first, then the next
                # best pose from each orientation, to preserve diversity.
                groups=sorted(by_angle.values(),key=lambda v:v[0][:5])
                ordered=[v[i] for i in range(max(map(len,groups))) for v in groups if i<len(v)]
                buckets.append((ref,ordered))
        pool=[]
        while buckets and len(pool)<per_round:
            # Fair across refs and angle buckets; rank within the current ref.
            new=[]
            for ref,options in buckets:
                if not options:continue
                option=options.pop(0)
                score,_,_,origin,angle,ps,qs=option
                candidate={**current,'parts':ps,'pads':qs}
                key=digest(candidate)
                if key not in tried and clean(_strict_audit(candidate)) and preserves_connections(_strict_audit(current),_strict_audit(candidate)):
                    tried.add(key);pool.append((candidate,ref,origin,angle))
                new.append((ref,options))
                if len(pool)>=per_round:break
            buckets=new
        winner=current; winner_trial=best
        for candidate,ref,origin,angle in pool:
            if len(rows)>=budget:break
            trial=_trial(candidate,policy,placement,kernel)
            preserves=(preserves_connections(best[2],trial[2]) and best[3]<=trial[3] and best[4]<=trial[4])
            # Strict actual improvement; shorter ratsnest alone is not enough.
            loop_ok=loops_preserved(best[5]['critical_loops'],trial[5]['critical_loops'])
            acceptable=clean(trial[2]) and preserves and loop_ok and trial[6]<winner_trial[6]
            row={'id':f'trial-{len(rows)}','step_mm':step,'ref':ref,'origin':origin,'angle':angle,
                 'candidate_digest':digest(candidate),'metrics':trial[5],
                 'preserves_control_connections':preserves,'preserves_critical_loops':loop_ok,'decision':'better' if acceptable else 'rejected'}
            if ref in group_by_id:
                row['move_group']=ref
                row['poses']={p['id']:{'origin':p['origin'],'angle':p.get('angle',0)} for p in candidate['parts'] if p['id'] in group_by_id[ref]['members']}
            rows.append(row)
            if acceptable:winner,winner_trial=deepcopy(candidate),trial
        improved=digest(winner)!=digest(current)
        rounds.append({'step_mm':step,'legal_local_options':considered,'pose_budget_exhausted':budget_exhausted,'failed_chord_candidates':{r:n for r,n in blockers.items() if n},'improved':improved,'selected_digest':digest(winner)})
        current,best=winner,winner_trial
        if budget_exhausted:break
    _placement_legal(current,{**placement,'baseline_digest':digest(current)})
    if any(p!=next(q for q in current['parts'] if q['id']==p['id']) for p in board['parts'] if p['id'] in anchors) or any(p!=next(q for q in current['pads'] if q['id']==p['id']) for p in board['pads'] if p['part'] in anchors):
        raise ValueError('refinement changed anchor')
    identity=lambda b: [(p['id'],p['part'],p['pin'],p['net'],p['layers']) for p in b['pads']]
    if identity(board)!=identity(current) or any(current[k]!=board[k] for k in ('outline','layers','nets','rules','keepouts','tracks','vias','regions')):
        raise ValueError('refinement changed connectivity or immutable geometry')
    report={'schema':'pcb-placement-refine-report/1','baseline_digest':digest(board),'policy_digest':digest(policy),
            'candidate_digest':digest(current),'status':'improved' if digest(current)!=digest(board) else 'unchanged',
            'route_trials':len(rows),'route_trial_budget':budget,'pose_evaluations_upper_bound':pose_evaluations,'pose_budget':pose_budget,'rounds':rounds,'trials':rows,
            'control_metrics':control[5],'selected_metrics':best[5],'production_approved':False,
            'limitations':['Private trials only; candidate remains unrouted and unapproved.',
                           'Bounded single-component and explicitly authorized rigid group moves do not prove global placement feasibility.',
                           'Critical-loop center chords and convex hulls are geometry proxies, not actual copper return paths or electrical acceptance.',
                           'Route length and via count are diagnostic metrics, not RF, PI or thermal acceptance.']}
    return current,report,best[0]


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('geometry');parser.add_argument('--policy',required=True)
    parser.add_argument('--candidate',required=True);parser.add_argument('--report',required=True)
    parser.add_argument('--svg',required=True);parser.add_argument('--trial-svg')
    args=parser.parse_args(argv)
    paths=[Path(getattr(args,k)) for k in ('geometry','policy','candidate','report','svg')]
    if args.trial_svg:paths.append(Path(args.trial_svg))
    if len({p.resolve() for p in paths})!=len(paths) or any(p.exists() for p in paths[2:]):
        parser.error('inputs and new output paths must be distinct')
    board,policy=[json.loads(p.read_text(encoding='utf-8')) for p in paths[:2]]
    candidate,report,trial=refine(board,policy)
    for path,value in zip(paths[2:4],(candidate,report)):
        with path.open('x',encoding='utf-8') as stream:json.dump(value,stream,indent=2,allow_nan=False);stream.write('\n')
    svg=annotate_loops(render_svg(candidate,analyze(candidate)),candidate['pads'],policy['placement'].get('critical_loops',[]))
    paths[4].write_text(svg,encoding='utf-8')
    if args.trial_svg:
        from .checkpoint import checkpoint_state,render_review
        paths[5].write_text(render_review(trial,checkpoint_state(candidate,trial)).replace('Routing checkpoint |','Private placement refinement trial |'),encoding='utf-8')
    return 0


if __name__=='__main__':raise SystemExit(main())
