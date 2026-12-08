"""Atomic geometric timing groups of coplanar differential pairs.

Length, not electrical delay. Each pair retains its own skew, width, gap and
reference constraints. Coupled accordion offsets preserve tangent arcs.
"""
from __future__ import annotations

import math
from copy import deepcopy

from shapely.geometry import LineString
from shapely.ops import unary_union

from ..track_geometry import (accordion_amplitude, accordion_train_dimensions,
                              arc_meander, arc_parameters, track_copper,
                              track_length, track_tangent)
from .geometry import audit, digest, positive, validate
from .group import audit_group, group_nets, route_group, validate_group
from .placement import clean, preserves_connections
from .tuning_windows import group_windows


def timing_nets(spec):
    return {n for pair in spec['pairs'] for n in group_nets(pair['group'])}


def _policy(board, request):
    validate(board)
    if request.get('schema') != 'pcb-route-timing/1' or request.get('baseline_digest') != digest(board):
        raise ValueError('unsupported or stale timing intent')
    if request.get('constraints_fingerprint') not in (None, board.get('constraints_fingerprint')):
        raise ValueError('stale timing constraints')
    spec = request['timing']
    if set(spec)-{'id','pairs','max_inter_skew_mm','target_length_mm','max_search_states'}:
        raise ValueError('unsupported timing constraint')
    if not isinstance(spec.get('id'),str) or not spec['id'].strip():
        raise ValueError('timing id required')
    pairs=spec['pairs']
    if not isinstance(pairs,list) or not 2<=len(pairs)<=8:
        raise ValueError('timing group requires 2 to 8 pairs')
    tolerance=positive(spec['max_inter_skew_mm'],True)
    target=spec.get('target_length_mm')
    if target is not None: positive(target)
    budget=spec.get('max_search_states',64)
    if type(budget) is not int or not 1<=budget<=256:
        raise ValueError('invalid timing search budget')
    pn,pl=set(request.get('protected_nets',[])),set(request.get('protected_layers',[]))
    if not pn<=set(board['nets']) or not pl<=set(board['layers']):
        raise ValueError('unknown protected scope')
    seen=set(); ids=set(); layers=set(); used_windows=set()
    for pair in pairs:
        if set(pair)-{'group','offset_mm'}: raise ValueError('unsupported timing pair constraint')
        g=pair['group']; nets=group_nets(g); off=pair.get('offset_mm',0)
        if type(off) not in (int,float) or not math.isfinite(off): raise ValueError('invalid timing offset')
        if len(g["members"])!=2 or len(nets)!=2 or nets&seen or g['id'] in ids or len(g['allowed_layers'])!=1 or g.get('transitions') or any(m.get('auxiliary') for m in g['members']):
            raise ValueError('timing requires distinct coplanar two-terminal pairs without transitions or branches')
        if any(s['layer']!=g['allowed_layers'][0] for s in g.get('sections',[])):
            raise ValueError('timing pair sections must share one layer')
        if not g.get('pair_spacing'): raise ValueError('timing requires explicit pair spacing limits')
        if g.get('tuning') and not g['tuning'].get('reservation_ids'): raise ValueError('timing requires explicit tuning reservations')
        validate_group(board,g,pn,pl)
        for w,_ in group_windows(board,g):
            if w['id'] in used_windows: raise ValueError('repeated timing reservation')
            used_windows.add(w['id'])
        if any(sum(p['net']==n for p in board['pads'])!=2 for n in nets):
            raise ValueError('timing pair net must have exactly two physical pads')
        seen |= nets; ids.add(g['id']); layers.update(g['allowed_layers'])
    if len(layers)!=1: raise ValueError('geometric timing pairs must use a common signal layer')
    # This first implementation is add-only from unrouted pairs.
    if any(row['net'] in seen for key in ('tracks','vias','regions') for row in board[key]):
        raise ValueError('timing requires unrouted member nets')
    return spec,pn,pl,budget,tolerance,target


def _offset_piece(piece, distance):
    """True circular offset, with signed normal and native coordinate precision."""
    if 'mid' not in piece:
        x,y=track_tangent(piece); shift=(-y*distance,x*distance)
        return {k:[round(v[i]+shift[i],6) for i in range(2)] for k,v in piece.items()}
    c,r,_,sweep=arc_parameters(piece['a'],piece['mid'],piece['b'])
    new_r=r-math.copysign(1.,sweep)*distance
    if new_r<=0: raise ValueError('coupled arc radius collapses')
    return {k:[round(c[i]+(v[i]-c[i])*new_r/r,6) for i in range(2)] for k,v in piece.items()}


def _mean(report):
    return sum(report['lengths_mm'].values())/2


def _adjusted(spec,reports):
    return {p['group']['id']:_mean(reports[p['group']['id']])-p.get('offset_mm',0) for p in spec['pairs']}


def audit_timing(board,spec,reports,*,require_final=False):
    """Remeasure each physical path, rather than accepting reported lengths."""
    ids={p['group']['id'] for p in spec['pairs']}
    if set(reports)!=ids: raise ValueError('timing report pair inventory differs')
    for p in spec['pairs']:
        g=p['group']; r=reports[g['id']]
        if not isinstance(r.get('tracks'),dict) or set(r['tracks'])!=group_nets(g) or any(not ids for ids in r['tracks'].values()):
            return {'status':'blocked','reason':'missing pair track inventory'}
    measured={p['group']['id']:audit_group(board,p['group'],reports[p['group']['id']],require_final=require_final) for p in spec['pairs']}
    if any('lengths_mm' not in r for r in measured.values()):
        return {'status':'blocked','pairs':measured,'reason':'missing pair path evidence'}
    adjusted=_adjusted(spec,measured)
    target=spec.get('target_length_mm',max(adjusted.values()))
    skew=max(adjusted.values())-min(adjusted.values())
    tol=spec['max_inter_skew_mm']
    ok=skew<=tol+1e-5 and all(abs(v-target)<=tol+1e-5 for v in adjusted.values())
    if not ok or any(r['status']=='blocked' for r in measured.values()): status='blocked'
    elif any(r['status']!='accepted' for r in measured.values()): status='incomplete'
    else: status='accepted'
    return {'status':status,'pairs':measured,'adjusted_lengths_mm':adjusted,
            'target_length_mm':target,'inter_skew_mm':skew,
            'scope':'common-layer planar geometric lengths; no impedance or electrical delay qualification'}


def _parallel_runs(board, group, report, window, region):
    if window['axis'] not in ('x','y'): return  # oriented reservations are bundle-only
    by_id={t['id']:t for t in board['tracks']}
    n,m=(p['net'] for p in group['members']); half=(group['width_mm']+group['gap_mm'])/2
    axis=0 if window['axis']=='x' else 1; other=1-axis
    usable=region.buffer(-window['guard_mm']); inner=usable.buffer(-group['width_mm']/2-half-.00001)
    if inner.is_empty: return
    for a in sorted(report['tracks'][n]):
        ta=by_id[a]
        if 'mid' in ta or (':tune:' in a and a.rsplit(':',1)[-1] not in ('lead-in','lead-out')) or a in report.get('escape_tracks',[]) or ta['layer']!=window['layer'] or abs(ta['a'][other]-ta['b'][other])>1e-7: continue
        for b in sorted(report['tracks'][m]):
            tb=by_id[b]
            if 'mid' in tb or (':tune:' in b and b.rsplit(':',1)[-1] not in ('lead-in','lead-out')) or b in report.get('escape_tracks',[]) or tb['layer']!=ta['layer'] or abs(tb['a'][other]-tb['b'][other])>1e-7: continue
            if abs(abs(ta['a'][other]-tb['a'][other])-2*half)>1e-6 or any(abs(t['width_mm']-group['width_mm'])>1e-9 for t in (ta,tb)): continue
            mid=(ta['a'][other]+tb['a'][other])/2
            lo=max(min(ta['a'][axis],ta['b'][axis]),min(tb['a'][axis],tb['b'][axis]),inner.bounds[axis])+window['min_leg_mm']
            hi=min(max(ta['a'][axis],ta['b'][axis]),max(tb['a'][axis],tb['b'][axis]),inner.bounds[axis+2])-window['min_leg_mm']
            if lo<hi and inner.bounds[other]<=mid<=inner.bounds[other+2]:
                yield (ta,tb),axis,mid,lo,hi,usable,half


def _alternatives(board,pair,report,delta,budget):
    g=pair['group']; options=g.get('tuning') or {}; width=g['width_mm']
    for window,region in group_windows(board,g):
        if 'partner_net' not in window or 'sweep_radius_mm' in window: continue
        for records,axis,mid,lo,hi,usable,half in _parallel_runs(board,g,report,window,region):
            direction=[1,0] if axis==0 else [0,1]
            normal=[-direction[1],direction[0]]
            separation=window.get('leg_separation_mm');ratio=window.get('corner_radius_ratio',1.)
            limit=min(window['amplitude_mm'],options['max_amplitude_mm'])
            minimum=max(width/2,window.get('min_radius_mm',0),options.get('min_radius_mm',0),(width+window['self_gap_mm'])/2)
            for count in range(1,min(64,options.get('max_attempts',24))+1):
                amp=accordion_amplitude(delta/count,limit,separation,ratio)
                radius,span,extra=accordion_train_dimensions(amp,separation,ratio,count)
                if abs(extra-delta)>1e-6 or radius<half+minimum-1e-9 or hi-lo<span: continue
                for fraction in (.5,0.,1.):
                    at=lo+(hi-lo-span)*fraction
                    first=[at,mid] if axis==0 else [mid,at]
                    for sign in (-1,1):
                        if budget[0]<=0: return
                        budget[0]-=1
                        center=arc_meander(first,direction,sign,amp,separation,ratio,count)
                        candidate=deepcopy(board); updated=deepcopy(report); added={}
                        good=True
                        for t in records:
                            offset=sum((t['a'][i]-first[i])*normal[i] for i in range(2))
                            pieces=[{**_offset_piece(p,offset),'width_mm':width} for p in center]
                            # Eliminate native rounding disagreements at tangent joins.
                            for a,b in zip(pieces,pieces[1:]): b['a']=a['b']
                            copper = unary_union([track_copper(p) for p in pieces])
                            if not usable.covers(copper): good=False; break
                            # Preserve spacing from any other existing copper of this net;
                            # the replaced straight run itself is the only exception.
                            if any(q['id']!=t['id'] and q['net']==t['net'] and q['layer']==t['layer']
                                   and copper.distance(track_copper(q))<window['self_gap_mm']-1e-6 for q in board['tracks']):
                                good=False; break
                            start,end=sorted((t['a'],t['b']),key=lambda p:p[axis])
                            pieces=[{'a':start,'b':pieces[0]['a'],'width_mm':width},*pieces,
                                    {'a':pieces[-1]['b'],'b':end,'width_mm':width}]
                            candidate['tracks']=[p for p in candidate['tracks'] if p['id']!=t['id']]
                            new=[{**p,'net':t['net'],'layer':t['layer'],'id':f"{t['id']}:coupled:{i}"} for i,p in enumerate(pieces)]
                            candidate['tracks'].extend(new)
                            updated['tracks'][t['net']]=[i for i in updated['tracks'][t['net']] if i!=t['id']]+[p['id'] for p in new]
                            added[t['net']]=sum(map(track_length,new))-track_length(t)
                        if not good or abs(added[records[0]['net']]-added[records[1]['net']])>1e-5: continue
                        if not clean(audit(candidate)): continue
                        checked=audit_group(candidate,g,updated)
                        if checked['status']=='blocked': continue
                        checked['coupled_tuning']={'reservation_id':window['id'],'cells':count,'amplitude_mm':amp,'center_radius_mm':radius,'span_mm':span,'added_mm':added}
                        yield candidate,checked


def route_timing(board,request,kernel=None):
    spec,pn,pl,limit,tol,target=_policy(board,request)
    before=audit(board)
    if not clean(before): raise ValueError('timing requires clean baseline geometry')
    working=deepcopy(board); reports={}; budget=[limit]
    def blocked(reason):
        return board,{'schema':'pcb-route-report/1','status':'blocked','reason':reason,'rolled_back':True,'candidate_digest':digest(board),'baseline_digest':digest(board),'search_states':limit-budget[0]}
    for pair in spec['pairs']:
        g=pair['group']; working,r=route_group(working,g,kernel,pn,pl)
        if r['status']!='accepted': return blocked(f"{g['id']}: {r.get('reason','initial pair failed')}")
        r=audit_group(working,g,r)
        if r['status']=='blocked': return blocked(f"{g['id']}: initial pair audit failed")
        reports[g['id']]=r
    adjusted=_adjusted(spec,reports)
    target=max(adjusted.values()) if target is None else target
    if any(v>target+tol+1e-6 for v in adjusted.values()): return blocked('target shorter than existing pair')
    # Search complete allocations, backtracking earlier coupled choices.
    order=sorted(spec['pairs'],key=lambda p:(adjusted[p['group']['id']],p['group']['id']))
    def search(current,rs,index):
        if index==len(order):
            checked=audit_timing(current,{**spec,'target_length_mm':target},rs)
            return (current,checked) if checked['status']!='blocked' else None
        p=order[index];identifier=p['group']['id'];delta=target-adjusted[identifier]
        if abs(delta)<=tol+1e-6:
            result=search(current,rs,index+1)
            if result is not None: return result
        if delta<=1e-6:return None
        for candidate,r in _alternatives(current,p,rs[identifier],delta,budget):
            result=search(candidate,{**rs,identifier:r},index+1)
            if result is not None:return result
        return None
    result=search(working,reports,0)
    if result is None:return blocked('no complete timing allocation within authorized windows and budget')
    candidate,report=result;after=audit(candidate)
    if not clean(after) or not preserves_connections(before,after) or any(before['nets'][n]!=after['nets'][n] for n in set(board['nets'])-timing_nets(spec)):
        return blocked('independent timing geometry or connectivity audit failed')
    report.update(schema='pcb-route-report/1',baseline_digest=digest(board),candidate_digest=digest(candidate),rolled_back=False,search_states=limit-budget[0],intent_digest=digest(request))
    return candidate,report


def main(argv=None):
    """Reaudit an immutable timing checkpoint after later routing/plane fill."""
    import argparse
    import json
    from pathlib import Path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('board',help='current pcb-geometry/1 snapshot (original track IDs retained)')
    parser.add_argument('--intent',required=True)
    parser.add_argument('--report',required=True)
    parser.add_argument('--output',required=True)
    parser.add_argument('--allow-provisional-reference',action='store_true')
    args=parser.parse_args(argv)
    try:
        b,i,r=(json.loads(Path(path).read_text(encoding='utf-8')) for path in (args.board,args.intent,args.report))
        validate(b)
        if i.get('schema')!='pcb-route-timing/1' or r.get('rolled_back') or r.get('status') not in ('accepted','incomplete','checkpoint-accepted'):
            raise ValueError('timing audit requires a routed timing checkpoint')
        if 'target_length_mm' in i['timing'] and abs(i['timing']['target_length_mm']-r['target_length_mm'])>1e-6:
            raise ValueError('timing report differs from explicit target')
        spec={**i['timing'],'target_length_mm':r['target_length_mm']}
        result=audit_timing(b,spec,r['pairs'],require_final=not args.allow_provisional_reference)
        geometry=audit(b)
        if not clean(geometry):
            result.update(status='blocked',reason='board geometry audit has findings')
        result.update(board_digest=digest(b),audit=geometry)
    except (ValueError,KeyError,TypeError,OSError) as e:
        result={'status':'blocked','reason':str(e)}
    Path(args.output).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    return 0 if result['status']=='accepted' else 2


if __name__=='__main__':
    raise SystemExit(main())
