"""Bounded, atomic multi-terminal branch search for ordinary signal nets.

The independent physical audit remains authoritative. A failed nearest branch
is not evidence that the complete net is impossible. No partial branch is
committed; caller may retry with a different resource allocation.
"""
from copy import deepcopy
from math import dist
from .geometry import audit, digest
from .placement import clean, preserves_connections
from .timing_bundle import _angular
from .transaction import route_two_terminal


def route_ordinary_tree(board, intent, *, max_trials=12, branch_router=route_two_terminal):
    """Search alternative component pairs and backtrack whole-tree candidates.

    `intent` contains normal branch rules, all terminal access reservations,
    and the baseline digest. The branch router can impose a per-trial timeout.
    Bounds count actual branch calls; an exhausted search is not infeasibility.
    """
    if type(max_trials) is not int or not 1 <= max_trials <= 128:
        raise ValueError('invalid ordinary tree budget')
    if intent.get('baseline_digest') != digest(board):
        raise ValueError('stale ordinary tree intent')
    if intent.get('schema') != 'pcb-route-branch/1':
        raise ValueError('ordinary tree requires branch policy')
    net = intent['net']
    pads = {p['id']: p for p in board['pads'] if p['net'] == net}
    if len(pads) < 2 or net in intent['protected_nets']:
        raise ValueError('invalid ordinary tree net')
    for key in ('access_tracks', 'access_vias'):
        if not set(intent.get(key, {})) <= set(pads):
            raise ValueError('foreign ordinary tree access')
    before = audit(board)
    if not clean(before):
        raise ValueError('unclean ordinary tree baseline')
    attempts = []
    seen = set()

    def visit(base, state, history):
        groups = state['nets'][net]['groups']
        if len(groups) == 1:
            return base, history
        fingerprint = digest(base)
        if fingerprint in seen:
            return None
        seen.add(fingerprint)
        pairs = sorted({tuple(sorted((a, z))) for i, g in enumerate(groups)
                        for h in groups[i+1:] for a in g for z in h},
                       key=lambda x: (dist(pads[x[0]]['at'], pads[x[1]]['at']), x))
        for pair in pairs:
            if len(attempts) >= max_trials:
                return None
            q = deepcopy(intent)
            q.update(baseline_digest=fingerprint, terminals=list(pair), connected_access=True, max_turn_deg=45)
            for key in ('access_tracks', 'access_vias'):
                q[key] = {p: v for p, v in intent.get(key, {}).items() if p in pair}
            candidate, report = branch_router(base, q)
            step = {'terminals': list(pair), 'status': report.get('status'), 'reason': report.get('reason')}
            attempts.append(step)
            if report.get('status') != 'accepted':
                continue
            after = audit(candidate)
            unchanged = ({k:v for k,v in candidate.items() if k not in ('tracks','vias')}
                         == {k:v for k,v in base.items() if k not in ('tracks','vias')})
            # No pre-existing copper may be removed and no unrelated copper may change.
            for kind in ('tracks', 'vias'):
                unchanged = unchanged and all(t in candidate[kind] for t in base[kind]) and all(t['net'] == net for t in candidate[kind] if t not in base[kind])
            if (not unchanged or not clean(after) or not preserves_connections(state, after)
                    or after['nets'][net]['components'] >= state['nets'][net]['components']
                    or _angular(candidate, {net})['violations']):
                step.update(status='rejected', reason='independent ordinary tree gate')
                continue
            result = visit(candidate, after, history + [step.copy()])
            if result is not None:
                return result
        return None

    result = visit(board, before, [])
    if result is None:
        return board, {'status': 'blocked', 'rolled_back': True, 'reason': 'no complete net within branch search budget', 'attempts': attempts, 'budget_exhausted': len(attempts) >= max_trials}
    candidate, history = result
    return candidate, {'status': 'accepted', 'rolled_back': False, 'attempts': attempts, 'branches': history, 'components': 1, 'candidate_digest': digest(candidate)}
