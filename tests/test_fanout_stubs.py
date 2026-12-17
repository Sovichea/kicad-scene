import copy

import pytest

from kicad_scene.routing.fanout_stubs import classify
from test_fanout_audit import fixture


def _case():
    board, _ = fixture()
    board['constraints_fingerprint'] = 'fixture-rules'
    def track(key, net='A'):
        return {'id': key, 'net': net, 'layer': 'F.Cu',
                'a': [2, 2], 'b': [3, 2] if key == 'frozen' else [3.1, 2], 'width_mm': .2}
    frozen, staged, routed = (copy.deepcopy(board) for _ in range(3))
    frozen['tracks'] = [track('frozen')]
    staged['tracks'] = [track(k) for k in ('frozen', 'temp', 'locked', 'stale', 'other')] + [track('protected-net', 'B')]
    routed['tracks'] = copy.deepcopy(staged['tracks'])
    next(t for t in routed['tracks'] if t['id'] == 'stale')['b'] = [4, 2]
    report = {'violations': [{'type': 'track_dangling', 'items': [{'uuid': k}]}
                             for k in ('frozen', 'temp', 'locked', 'stale', 'other', 'protected-net', 'unknown')],
              'unconnected_items': [], 'schematic_parity': []}
    return (frozen, staged, routed, report)


def test_only_explicit_staged_unprotected_matching_segments_are_candidates():
    case = _case()
    before = copy.deepcopy(case)
    result = classify(*case, temporary=['frozen', 'temp', 'locked', 'stale', 'protected-net'],
                      protected_nets=['B'], protected_layers=[], locked=['locked'])
    assert case == before
    assert result['candidates'] == 1
    assert {v['uuid']: v['status'] for v in result['findings']} == {
        'frozen': 'protected', 'temp': 'review-candidate', 'locked': 'protected',
        'stale': 'unmatched-or-changed', 'other': 'not-declared-temporary',
        'protected-net': 'protected', 'unknown': 'unmatched-or-changed'}
    assert 'No track is authorized' in result['scope']


def test_candidate_cannot_be_selected_on_protected_layer():
    result = classify(*_case(), temporary=['temp'], protected_nets=[], protected_layers=['F.Cu'])
    assert result['candidates'] == 0


def test_rejects_stale_rules_and_incomplete_reports():
    case = _case()
    opts = dict(temporary=['temp'], protected_nets=[], protected_layers=[])
    case[2]['constraints_fingerprint'] = 'stale'
    with pytest.raises(ValueError, match='placements/rules'):
        classify(*case, **opts)
    case = _case()
    del case[3]['schematic_parity']
    with pytest.raises(ValueError, match='incomplete'):
        classify(*case, **opts)
    with pytest.raises(ValueError, match='distinct'):
        classify(*_case(), **{**opts, 'temporary':['temp', 'temp']})

def test_restamping_frozen_copper_or_declaring_a_duplicate_cannot_create_candidate():
    frozen, staged, routed, report = _case()
    opts = dict(temporary=['temp'], protected_nets=[], protected_layers=[])
    for board in (staged, routed):
        t = next(t for t in board['tracks'] if t['id'] == 'temp')
        t['a'], t['b'] = frozen['tracks'][0]['b'], frozen['tracks'][0]['a']
    verdict = classify(frozen, staged, routed, report, **opts)
    assert verdict['candidates'] == 0
    assert next(r for r in verdict['findings'] if r['uuid'] == 'temp')['status'] == 'protected'
    for board in (staged, routed):
        board['tracks'] = [t for t in board['tracks'] if t['id'] != 'frozen']
    with pytest.raises(ValueError, match='restamped'):
        classify(frozen, staged, routed, report, **opts)
