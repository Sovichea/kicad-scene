"""Atomic mixed-dimension bundle routing in an explicit common search corridor.

The branch kernel explores authorized layer alternatives and member ordering on
private copies. Unlike coupled centerline routing, this does not guarantee
parallelism, matched length, impedance or reference continuity.
"""
from __future__ import annotations

from ..track_geometry import track_copper, track_length

from copy import deepcopy
import math

from shapely.geometry import LineString, Point

from .geometry import audit, digest, positive, shape, validate
from .intent import DEFAULT_COSTS
from .kernel import load_kernel
from .placement import clean, preserves_connections
from .transaction import prepare, route_two_terminal


def bundle_nets(spec):
    return {m['net'] for m in spec['members']}


def _bounded_int(value, lo, hi, label):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(f'invalid {label}')
    return value


def _scope(values, allowed, label):
    if not isinstance(values, list) or len(set(values)) != len(values) or not set(values) <= set(allowed):
        raise ValueError(f'invalid {label}')
    return set(values)


def _intents(board, request):
    validate(board)
    if request.get('schema') != 'pcb-route-bundle/1' or request.get('baseline_digest') != digest(board):
        raise ValueError('unsupported or stale bundle intent')
    if request.get('constraints_fingerprint') not in (None, board.get('constraints_fingerprint')):
        raise ValueError('stale bundle constraints')
    protected_nets = _scope(request.get('protected_nets', []), board['nets'], 'protected nets')
    protected_layers = _scope(request.get('protected_layers', []), board['layers'], 'protected layers')
    spec = request['bundle']
    if set(spec) - {'id','members','allowed_layers','region_mm','max_search_states','max_added_vias','grid_mm','max_cells'}:
        raise ValueError('unsupported bundle constraint; use coupled group routing for SI requirements')
    if not isinstance(spec.get('id'), str) or not spec['id'].strip():
        raise ValueError('bundle id required')
    members = spec['members']
    if not isinstance(members, list) or not 2 <= len(members) <= 16:
        raise ValueError('bundle requires 2 to 16 members')
    nets = bundle_nets(spec)
    if len(nets) != len(members) or not nets <= set(board['nets']) or nets & protected_nets:
        raise ValueError('duplicate, unknown or protected bundle net')
    layers = _scope(spec['allowed_layers'], board['layers'], 'bundle layers')
    if not layers or layers & protected_layers:
        raise ValueError('bundle layers overlap protected layers')
    region = shape({'kind':'rect','bounds':spec['region_mm']})
    budget = _bounded_int(spec['max_search_states'], 1, 128, 'bundle search budget')
    total_vias = _bounded_int(spec['max_added_vias'], 0, 128, 'bundle via budget')
    grid = positive(spec['grid_mm'])
    cells = _bounded_int(spec['max_cells'], 4, 500000, 'bundle grid budget')
    if grid > .25:
        raise ValueError('bundle grid exceeds 0.25 mm')
    c = board.get('constraints') or {}
    by_branch = {}
    for member in members:
        if set(member) - {'net','terminals','layer_options','max_vias','max_length_mm','access_vias','costs','width_mm','via_diameter_mm','via_drill_mm','auxiliary'}:
            raise ValueError('unsupported bundle member constraint')
        net = member['net']
        nominal = c.get('net_nominal', {}).get(net, {})
        dims = {}
        for key, field in [('width_mm','track_width'), ('via_diameter_mm','via_diameter'), ('via_drill_mm','via_drill')]:
            value = member.get(key, nominal.get(field))
            if value is None:
                raise ValueError(f'missing approved {field}: {net}')
            dims[key] = positive(value)
        if dims['width_mm'] < (c.get('track_width_mm') or 0) - 1e-9:
            raise ValueError('bundle width below effective minimum')
        options = member['layer_options']
        if not isinstance(options, list) or not 1 <= len(options) <= 6 or len({tuple(o) for o in options}) != len(options):
            raise ValueError('invalid bundle layer options')
        max_vias = _bounded_int(member['max_vias'], 0, 16, 'member via budget')
        length = positive(member['max_length_mm'])
        auxiliary = member.get('auxiliary', [])
        if not isinstance(auxiliary, list) or len(auxiliary) > 15:
            raise ValueError('invalid auxiliary branch count')
        pairs = [member['terminals'], *auxiliary]
        pad_ids = {p['id'] for p in board['pads'] if p['net'] == net}
        if any(not isinstance(pair, list) or len(pair) != 2 or len(set(pair)) != 2
               or not set(pair) <= pad_ids for pair in pairs):
            raise ValueError('invalid bundle terminal pair')
        if len({frozenset(pair) for pair in pairs}) != len(pairs):
            raise ValueError('duplicate bundle terminal pair')
        terminal_ids = set().union(*map(set, pairs))
        if auxiliary:
            # An explicit multi-terminal member must span all its real pads.
            reached = set(pairs[0])
            for _ in pairs:
                for pair in pairs:
                    if reached & set(pair):
                        reached.update(pair)
            if reached != terminal_ids or terminal_ids != pad_ids:
                raise ValueError('auxiliary branches must connect every member terminal')
        access = member.get('access_vias', {})
        if not isinstance(access, dict) or not set(access) <= terminal_ids:
            raise ValueError('invalid member access vias')
        for index, pair in enumerate(pairs):
            intents = []
            for active in options:
                if not 1 <= len(active) <= 3 or not _scope(active, layers, 'member layers'):
                    raise ValueError('invalid member layer selection')
                costs = {**DEFAULT_COSTS, 'layer_weights':DEFAULT_COSTS['layer_weights'][:len(active)]}
                costs.update(member.get('costs', {}))
                intent = {'schema':'pcb-route-branch/1', 'baseline_digest':digest(board),
                          'constraints_fingerprint':board.get('constraints_fingerprint'),
                          'net':net,'terminals':pair,'active_layers':active,
                          'protected_nets':sorted(protected_nets),'protected_layers':sorted(protected_layers),
                          'region_mm':spec['region_mm'],'grid_mm':grid,'max_cells':cells,
                          'max_vias':max_vias,'max_length_mm':length,'costs':costs,
                          'connected_access':True,'access_vias':{k:v for k,v in access.items() if k in pair},**dims}
                prepare(board, intent)
                intents.append(intent)
            by_branch[(net, index)] = intents
    if len(by_branch) > 32:
        raise ValueError('bundle exceeds 32 total terminal pairs')
    return by_branch, region, budget, total_vias


def _inside(region, tracks, vias):
    # Bound complete new copper, not just the grid center points.
    return (all(region.covers(track_copper(t)) for t in tracks)
            and all(region.covers(Point(*v['at']).buffer(v['diameter_mm']/2)) for v in vias))


def route_bundle(board, request, kernel=None):
    """Search one complete group; no existing copper is removed or rebuilt."""
    intents, region, budget, total_vias = _intents(board, request)
    before = audit({**board, 'rules': {**board['rules'], 'strict_pad_checks':True}})
    if not clean(before):
        raise ValueError('bundle requires clean baseline geometry')
    kernel = kernel or load_kernel()
    attempts, path = [], []
    best_depth = best_members = 0
    nets = bundle_nets(request['bundle'])
    # A cache avoids repeating an identical branch on identical private copper.
    visited = set()
    def search(current, remaining):
        nonlocal best_depth, best_members
        best_depth = max(best_depth, len(path))
        best_members = max(best_members, len(nets - {net for net, _ in remaining}))
        if not remaining:
            return current
        if len(attempts) >= budget:
            return None
        for branch in remaining:
            net, branch_index = branch
            for template in intents[branch]:
                if len(attempts) >= budget:
                    return None
                intent = {**template, 'baseline_digest':digest(current)}
                key = (digest(intent), tuple(sorted(remaining)))
                if key in visited:
                    continue
                visited.add(key)
                candidate, result = route_two_terminal(current, intent, kernel)
                row = {'net':net,'branch_index':branch_index,'active_layers':intent['active_layers'], 'depth':len(path),
                       'status':result['status'],'reason':result.get('reason')}
                attempts.append(row)
                if result['status'] != 'accepted':
                    continue
                ts = candidate['tracks'][len(current['tracks']):]
                vs = candidate['vias'][len(current['vias']):]
                if (not _inside(region, ts, vs) or len(candidate['vias'])-len(board['vias']) > total_vias
                        or candidate['tracks'][:len(current['tracks'])] != current['tracks']
                        or candidate['vias'][:len(current['vias'])] != current['vias']):
                    row.update(status='blocked',reason='shared corridor, aggregate via budget or add-only gate')
                    continue
                length = sum(track_length(t) for t in ts)
                previous = [p for p in path if p['net'] == net]
                if (length + sum(p['added_length_mm'] for p in previous) > intent['max_length_mm'] + 1e-9
                        or len(vs) + sum(len(p['added_via_ids']) for p in previous) > intent['max_vias']):
                    row.update(status='blocked',reason='aggregate member length or via budget')
                    continue
                path.append({**row,'terminals':intent['terminals'], 'width_mm':intent['width_mm'],
                             'via_diameter_mm':intent['via_diameter_mm'],'via_drill_mm':intent['via_drill_mm'],
                             'added_track_ids':[t['id'] for t in ts],'added_via_ids':[v['id'] for v in vs],
                             'added_length_mm':length})
                complete = search(candidate, [k for k in remaining if k != branch])
                if complete is not None:
                    return complete
                path.pop()
                row['backtracked'] = True
        return None
    candidate = search(deepcopy(board), list(intents))
    result = {'schema':'pcb-route-report/1','bundle_id':request['bundle']['id'],
              'baseline_digest':digest(board),'intent_digest':digest(request),
              'constraints_fingerprint':board.get('constraints_fingerprint'),
              'status':'blocked','candidate_digest':digest(board),'attempts':attempts,
              'search_states':len(attempts),'search_state_budget':budget,
              'maximum_completed_members':best_members,'maximum_completed_branches':best_depth,'rolled_back':True,
              'scope':'atomic add-only ordinary signal bundle; shared search region, not coupled SI routing'}
    if candidate is None:
        result['reason'] = 'bundle search budget exhausted' if len(attempts)>=budget else 'no complete allocation within authorized alternatives'
        return board, result
    after = audit({**candidate, 'rules': {**candidate['rules'], 'strict_pad_checks':True}})
    if (not clean(after) or not preserves_connections(before, after)
            or any(not any(set(rows[0]['terminals'])<=set(g) for g in after['nets'][n]['groups']) for (n, _),rows in intents.items())
            or any(before['nets'][n]!=after['nets'][n] for n in set(board['nets'])-nets)
            or any(board[k]!=candidate[k] for k in board if k not in ('tracks','vias'))):
        result['reason']='independent bundle geometry or connectivity audit failed'
        return board,result
    result.update(status='accepted',candidate_digest=digest(candidate),members=path,completed_nets=sorted(nets),
                  rolled_back=False,added_vias=len(candidate['vias'])-len(board['vias']),
                  joined_links_before=before['joined_links'],joined_links_after=after['joined_links'])
    return candidate,result
