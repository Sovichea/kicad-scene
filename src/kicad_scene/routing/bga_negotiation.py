"""Bounded congestion recovery of whole timing groups and authorized nets.

Trial launch geometry identifies blockers. Every proposed replacement is
transactional: no disconnected intermediate board is committed. A legal
launch is not proof of a routable trunk; exhaustion is not infeasibility.
"""
from copy import deepcopy
from itertools import product
from .geometry import audit
from .placement import clean, preserves_connections


def group_nets(request):
    return {m['net'] for p in request['timing']['pairs'] for m in p['group']['members']}


def object_owners(board, requests, reports, ordinary):
    """Map movable copper to atomic units; shared return vias need all owners.

    Unreported, unrelated ground/power copper is immutable.
    """
    owner={n:k for k,q in requests.items() if reports[k]['status']=='accepted' for n in group_nets(q)}
    owner.update({n:n for n in ordinary})
    returns={}
    for k,r in reports.items():
        if r['status']=='accepted':
            for v in r.get('return_vias',[]):
                if v.get('via'):returns.setdefault(v['via'],set()).add(k)
    # Only generated ground vias with explicit report provenance are movable.
    # A via attached to an existing same-net trace is not a stitching-only via.
    return {t['id']:({owner[t['net']]} if t['net'] in owner else
                     returns.get(t['id'],set()) if t['id'].startswith('return:') and not any(q['net']==t['net'] and t.get('at') in (q['a'],q['b']) for q in board['tracks']) else set())
            for kind in ('tracks','vias') for t in board[kind]}


def launch_blockers(board, request, owners, *, pitch=.8,width=.1,diameter=.48,drill=.25):
    """Enumerate actual collision evidence at both banks for uniform offsets.

    Requires an unfilled clean board. Fixed conflicts disqualify a candidate.
    Candidate combinations still require an independent complete-board audit.
    """
    if board.get('regions') or not clean(audit(board)):raise ValueError('expected clean unfilled checkpoint')
    pads={p['id']:p for p in board['pads']};members=[m for p in request['timing']['pairs'] for m in p['group']['members']];banks=[]
    for side in ('from','to'):
        options=[]
        for dx,dy in product((pitch/2,-pitch/2),repeat=2):
            c=deepcopy(board);trial=set()
            for m in members:
                pid=m[side];p=pads[pid];at=[round(p['at'][0]+dx,6),round(p['at'][1]+dy,6)]
                tid='__negotiation:t:'+pid;vid='__negotiation:v:'+pid;trial.update((tid,vid))
                c['tracks'].append({'id':tid,'net':p['net'],'a':p['at'],'b':at,'width_mm':width,'layer':'F.Cu'})
                c['vias'].append({'id':vid,'net':p['net'],'at':at,'diameter_mm':diameter,'drill_mm':drill,'layers':list(board['layers'])})
            a=audit(c);blockers=set();fixed=[]
            for finding in a['findings']:
                keys=[x for x in finding if isinstance(x,str) and x in owners]
                units=set().union(*(owners[k] for k in keys))
                if not units or any(not owners[k] for k in keys):fixed.append(finding)
                else:blockers.update(units)
            if a['baseline_pad_findings'] or a['fixed_overlap']:fixed.extend(a['baseline_pad_findings']+a['fixed_overlap'])
            options.append({'shift':[dx,dy],'blockers':sorted(blockers),'fixed':fixed})
        banks.append(options)
    options=sorted([{'shifts':[a['shift'],z['shift']],'blockers':sorted(set(a['blockers']+z['blockers']))} for a,z in product(*banks) if not a['fixed'] and not z['fixed']],key=lambda x:(len(x['blockers']),x['blockers'],x['shifts']))
    return {'options':options,'banks':banks}


def ripup_units(board, units, owners, requests):
    """Remove only authorized complete units, including owned reservations."""
    units=set(units);nets=set().union(*(group_nets(requests[k]) if k in requests else {k} for k in units));c=deepcopy(board)
    for kind in ('tracks','vias'):
        c[kind]=[t for t in c[kind] if not owners.get(t['id']) or not owners[t['id']]<=units]
    c['tuning_windows']=[w for w in c.get('tuning_windows',[]) if not ({w['net'],w.get('partner_net')}&nets)]
    return c


def commit_if_improved(original,candidate,*,before=None):
    """Independent final gate: keep every previous terminal partition joined."""
    before=audit(original) if before is None else before;after=audit(candidate)
    # Congestion negotiation may change only generated copper, tuning proposals
    # and region fills. Fixed inputs and the authorized region outlines stay.
    static=lambda b:{k:v for k,v in b.items() if k not in ('tracks','vias','tuning_windows','regions')}
    outlines=lambda b:[{k:v for k,v in z.items() if k not in ('fills','fill_status')} for z in b.get('regions',[])]
    same_inputs=static(original)==static(candidate) and outlines(original)==outlines(candidate)
    preserved=preserves_connections(before,after)
    ok=same_inputs and clean(after) and preserved and after['joined_links']>before['joined_links']
    return (candidate if ok else original),{'status':'accepted' if ok else 'blocked','rolled_back':not ok,'previous_links':before['joined_links'],'candidate_links':after['joined_links'],'preserves_previous':preserved,'preserves_fixed_inputs':same_inputs,'findings':after['findings']}


def negotiation_plans(diagnostics, reports, ordinary, *, max_blockers=7):
    """Enumerate distinct authorized conflict sets, not individual trace edits.

    Retain alternative sets even when supersets of another: extra removals can
    enable a usable trunk, not merely a launch. Interleave targets at equal
    blocker count so one target cannot monopolize a small budget.
    """
    if type(max_blockers) is not int or not 0<=max_blockers<=16:
        raise ValueError('invalid blocker budget')
    allowed=set(ordinary)|{k for k,r in reports.items() if r['status']=='accepted'}
    by_size={}
    for target,d in sorted(diagnostics.items()):
        if reports.get(target,{}).get('status')!='blocked':continue
        seen=set()
        for option in d['options']:
            units=tuple(sorted(set(option['blockers'])))
            if units in seen or target in units or not set(units)<=allowed or len(units)>max_blockers:continue
            seen.add(units)
            by_size.setdefault(len(units),{}).setdefault(target,[]).append(units)
    for size,targets in sorted(by_size.items()):
        for i in range(max(map(len,targets.values()))):
            for target,choices in sorted(targets.items()):
                if i<len(choices):yield {'target':target,'blockers':list(choices[i])}


def negotiation_orders(target, blockers, reports, *, max_orders=4):
    """Bounded deterministic orders of whole timing units, ordinary nets later."""
    if type(max_orders) is not int or not 1<=max_orders<=64:raise ValueError('invalid order budget')
    from itertools import permutations, islice
    timing=tuple(sorted(k for k in set(blockers) if k in reports))
    seen=set()
    for order in ((target,*timing),(*timing,target),*islice(permutations((target,*timing)),max_orders)):
        if order in seen:continue
        seen.add(order);yield order
        if len(seen)>=max_orders:return
