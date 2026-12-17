"""Specctra adapter regression and optional real Freerouting integration."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from kicad_scene.routing.freerouting import discover, export_design, import_session
from kicad_scene.routing.geometry import audit

ROOT = Path(__file__).resolve().parents[1]


def fixture():
    board = json.loads((ROOT / 'tests/fixtures/routing/generic_fixture.json').read_text())
    board['layers'] = ['F.Cu', 'B.Cu']
    board['keepouts'] = []
    for pad in board['pads']:
        pad['layers'] = ['F.Cu']
    board['rules'].update(track_width_mm=.2, min_via_diameter=.5,
                          min_via_drill=.25, min_via_annular_width=.1,
                          min_hole_to_hole=.25)
    settings = {'active_layers': board['layers'], 'width_mm': .2,
                'via_diameter_mm': .5, 'via_drill_mm': .25,
                'max_vias': 4, 'max_length_mm': 30}
    intent = {'schema': 'pcb-route-board/1', 'defaults': settings, 'max_passes': 4}
    policy = {**intent, 'nets': {net: dict(settings) for net in board['nets']}}
    return board, intent, policy


def session(tmp_path, mapping, body):
    file = tmp_path / 'test.ses'
    name = mapping['name']
    file.write_text(f'(session {name} (base_design {name}) (routes (resolution um 10) (network_out {body})))')
    return file


def test_specctra_coordinate_conversion_and_session_import(tmp_path):
    board, _, policy = fixture()
    before = copy.deepcopy(board)
    dsn, mapping = export_design(board, policy)
    assert '(resolution um 10)' in dsn
    assert '(place P0 201000 -303000 front 0)' in dsn
    assert '(rect F.Cu -300 -300 300 300)' in dsn
    path = session(tmp_path, mapping, '(net N0 (wire (path F.Cu 2000 2010000 -3030000 2090000 -3030000)))')
    candidate = import_session(board, policy, mapping, path)
    assert candidate['tracks'][0]['a'] == [201, 303]
    assert candidate['tracks'][0]['b'] == [209, 303]
    assert candidate['tracks'][0]['width_mm'] == .2
    assert audit(candidate)['joined_links'] == 1
    assert board == before


def test_session_rejects_wrong_design_unknown_net_and_protected_net(tmp_path):
    board, _, policy = fixture()
    _, mapping = export_design(board, policy)
    path = session(tmp_path, mapping, '(net UNKNOWN)')
    with pytest.raises(ValueError, match='unknown.*net'):
        import_session(board, policy, mapping, path)
    path = session(tmp_path, {**mapping, 'name': 'wrong'}, '')
    with pytest.raises(ValueError, match='does not match'):
        import_session(board, policy, mapping, path)
    policy['protected_nets'] = ['data']
    path = session(tmp_path, mapping, '(net N0 (wire (path F.Cu 2000 2010000 -3030000 2090000 -3030000)))')
    with pytest.raises(ValueError, match='protected net'):
        import_session(board, policy, mapping, path)


def test_existing_copper_must_be_preserved(tmp_path):
    board, _, policy = fixture()
    board['tracks'] = [{'id':'locked', 'net':'data', 'layer':'F.Cu', 'a':[201,303], 'b':[209,303], 'width_mm':.2}]
    _, mapping = export_design(board, policy)
    with pytest.raises(ValueError, match='omitted existing copper'):
        import_session(board, policy, mapping, session(tmp_path,mapping,''))
    result = import_session(board, policy, mapping, session(tmp_path,mapping,'(net N0 (wire (path F.Cu 2000 2090000 -3030000 2010000 -3030000)))'))
    assert result == board


def test_unsupported_policy_is_not_silently_ignored():
    board, _, policy = fixture()
    policy['groups'] = [{'id':'critical'}]
    with pytest.raises(ValueError, match='group'):
        export_design(board, policy)


def cli(tmp_path, board, intent, *args):
    source, spec, output, report = [tmp_path / n for n in ('source.json','intent.json','out.json','report.json')]
    source.write_text(json.dumps(board)); spec.write_text(json.dumps(intent))
    run = subprocess.run([sys.executable,'-m','kicad_scene','route',str(source),'--intent',str(spec),
                          '-o',str(output),'--report',str(report),*args],
                         cwd=ROOT,capture_output=True,text=True,timeout=90)
    assert json.loads(source.read_text()) == board
    return run,output,report


def test_cli_rejects_unverified_freerouting(tmp_path):
    board, intent, _ = fixture()
    run, output, _ = cli(tmp_path,board,intent,'--no-verify')
    assert run.returncode == 2 and not output.exists()
    assert 'verified batch' in run.stderr


@pytest.mark.parametrize('backend_args', [(), ('--backend', 'freerouting')])
def test_cli_missing_executable(tmp_path, backend_args):
    board, intent, _ = fixture()
    run, output, _ = cli(tmp_path,board,intent,'--freerouting',str(tmp_path/'missing'), *backend_args)
    assert run.returncode == 2 and not output.exists()
    assert 'executable unavailable' in run.stderr


@pytest.mark.parametrize('case,expected_vias', [('simple',0),('opposite',1),('barrier',2),('protected',0),('slot',0),('protected_layer',0)])
def test_real_freerouting(tmp_path,case,expected_vias):
    exe = os.environ.get('KICAD_SCENE_TEST_FREEROUTING')
    if not exe:
        pytest.skip('set KICAD_SCENE_TEST_FREEROUTING to run real binary integration')
    assert discover(exe)
    board,intent,_ = fixture()
    if case == 'opposite':
        board['pads'][1]['layers'] = ['B.Cu']
    elif case == 'barrier':
        board['keepouts'] = [{'id':'barrier','layers':['F.Cu'],'shape':{'kind':'rect','bounds':[204.8,300,205.2,306]}}]
    elif case == 'slot':
        board["rules"]["min_through_hole_diameter"] = .3
        board["pads"][0]["shape"]["bounds"] = [200.6,302.6,201.4,303.4]
        board['pads'][0].update(plated=True, layers=board['layers'], drill_mm=.3,
                                drill_slot={'size_mm':[.3,.5], 'angle_deg':90})
    elif case == 'protected_layer':
        board['layers'] = ['F.Cu','In1.Cu','B.Cu']
        intent['protected_layers'] = ['In1.Cu']
    elif case == 'protected':
        for part,pad in zip(copy.deepcopy(board['parts']),copy.deepcopy(board['pads'])):
            part['id'] += 'B'; part['origin'][1] -= 2
            part['envelope']['bounds'][1] -= 2; part['envelope']['bounds'][3] -= 2
            pad['id'] += 'B'; pad['part'] = part['id']; pad['at'][1] -= 2; pad['net'] = 'other'
            pad['shape']['bounds'][1] -= 2; pad['shape']['bounds'][3] -= 2
            board['parts'].append(part); board['pads'].append(pad)
        board['tracks'] = [{'id':'critical','net':'other','layer':'F.Cu','a':[201,301],'b':[209,301],'width_mm':.2}]
        intent['protected_nets'] = ['other']
    # A managed install should exercise the real default discovery path.
    args = () if discover() == discover(exe) else ('--freerouting', exe)
    run,out,report = cli(tmp_path,board,intent,*args)
    assert run.returncode == 0,run.stdout+run.stderr
    result=json.loads(report.read_text()); candidate=json.loads(out.read_text())
    assert result['backend']=='freerouting' and result['verification']['status']=='accepted'
    assert result['completed_links']==result['required_links']
    assert len(candidate['vias']) == expected_vias
    assert candidate['tracks'][:len(board['tracks'])] == board['tracks']
    assert candidate['parts']==board['parts'] and candidate['pads']==board['pads']


@pytest.mark.parametrize('flag', ['--checkpoint', '--fill', '--kernel-backend'])
def test_experimental_options_require_explicit_backend(tmp_path, flag):
    board, intent, _ = fixture()
    args = (flag, 'python') if flag == '--kernel-backend' else (flag,)
    run, output, _ = cli(tmp_path, board, intent, *args)
    assert run.returncode == 2 and not output.exists()
    assert '--backend bounded' in run.stderr


def test_default_rejects_branch_intent_without_fallback(tmp_path):
    board, _, _ = fixture()
    run, output, _ = cli(tmp_path, board, {'schema': 'pcb-route-branch/1'})
    assert run.returncode == 2 and not output.exists()
    assert '--backend bounded' in run.stderr


def test_default_audit_without_router(tmp_path, monkeypatch):
    board, _, _ = fixture()
    source, out = tmp_path / 'board.json', tmp_path / 'audit.json'
    source.write_text(json.dumps(board))
    monkeypatch.setenv('KICAD_SCENE_FREEROUTING', str(tmp_path / 'missing'))
    run = subprocess.run([sys.executable, '-m', 'kicad_scene', 'route', str(source),
                          '--audit', '--audit-review', '-o', str(out)],
                         cwd=ROOT, capture_output=True, text=True, timeout=30)
    assert run.returncode in (0, 1), run.stderr
    assert out.exists() and out.with_suffix('.review.svg').exists()


def test_plated_slot_exports_via_only_keepout_and_rejects_exposed_drill():
    board, _, policy = fixture()
    pad = board['pads'][0]
    pad.update(plated=True, layers=board['layers'], drill_mm=.3,
               drill_slot={'size_mm':[.3,.5], 'angle_deg':90})
    dsn, _ = export_design(board, policy)
    assert dsn.count('(via_keepout ') == 2
    assert '(shape (rect F.Cu' in dsn and '(shape (rect B.Cu' in dsn
    pad['drill_slot']['size_mm'] = [.3,1.0]
    with pytest.raises(ValueError, match='slot contained within its land'):
        export_design(board, policy)


def test_clearance_matrix_preserves_net_specific_rules():
    board, _, policy = fixture()
    board['rules']['net_clearance_mm']['other'] = .25
    pad = copy.deepcopy(board['pads'][0]); pad.update(id='extra', net='other')
    pad['at'] = [201,301]; pad['shape']['bounds'] = [200.7,300.7,201.3,301.3]
    board['pads'].append(pad)
    dsn, _ = export_design(board, policy)
    assert '(class C0 N0 ' in dsn and '(class C1 N1 ' in dsn
    assert '(class_class (classes C0 C1) (rule (clearance 250)))' in dsn
    assert '(rule (width 200) (clearance 150))' in dsn


def test_protected_plane_export_and_new_via_rejection(tmp_path):
    board, _, policy = fixture()
    board['layers'] = ['F.Cu','In1.Cu','B.Cu']
    policy['protected_layers'] = ['In1.Cu']
    dsn, mapping = export_design(board, policy)
    assert '(layer In1.Cu (type signal)' in dsn
    assert '(use_layer F.Cu B.Cu)' in dsn
    via = next(iter(mapping['vias']))
    path = session(tmp_path, mapping, f'(net N0 (via "{via}" 2050000 -3030000))')
    with pytest.raises(ValueError, match='via crosses a protected layer'):
        import_session(board, policy, mapping, path)


def filled_plane_fixture():
    board, _, policy = fixture()
    board['layers'] = ['F.Cu','In1.Cu','B.Cu']
    policy['protected_layers'] = ['In1.Cu']
    policy['protected_nets'] = ['other']
    for part,pad in zip(copy.deepcopy(board['parts']),copy.deepcopy(board['pads'])):
        part['id'] += 'G'; part['origin'][1] -= 2
        part['envelope']['bounds'][1] -= 2; part['envelope']['bounds'][3] -= 2
        pad['id'] += 'G'; pad['part'] = part['id']; pad['at'][1] -= 2; pad['net'] = 'other'
        pad['shape']['bounds'][1] -= 2; pad['shape']['bounds'][3] -= 2
        pad.update(plated=True, drill_mm=.3, layers=board['layers'])
        board['parts'].append(part); board['pads'].append(pad)
    board['regions'] = [{'id':'plane','net':'other','layer':'In1.Cu',
                         'shape':{'kind':'rect','bounds':[200.5,300.5,209.5,301.5]},
                         'fill_status':'stored', 'fills':[{'layer':'In1.Cu','shape':{
                             'kind':'polygon', 'outer':[[200.5,300.5],[209.5,300.5],[209.5,301.5],[200.5,301.5]],
                             'holes':[[[204,300.8],[204.4,300.8],[204.4,301.2],[204,301.2]]]}}]}]
    return board, policy


def test_export_actual_protected_plane_with_window():
    board, policy = filled_plane_fixture()
    dsn,_ = export_design(board,policy)
    assert '(layer In1.Cu (type power)' in dsn
    assert '(plane N1 (polygon In1.Cu 0' in dsn
    assert '(window (polygon In1.Cu 0' in dsn
    policy['protected_nets'] = []
    with pytest.raises(ValueError, match=r"filled protected planes.*region 'plane', net 'other', layer In1[.]Cu"):
        export_design(board,policy)


def add_protected_active_pour(board, policy):
    active = copy.deepcopy(board['regions'][0])
    active.update(id='power_pour', layer='F.Cu')
    active['fills'][0]['layer'] = 'F.Cu'
    board['regions'].append(active)
    policy['nets']['data']['max_vias'] = 0


def test_actual_protected_pour_does_not_disable_its_signal_layer():
    board, policy = filled_plane_fixture()
    add_protected_active_pour(board, policy)
    dsn, _ = export_design(board, policy)
    assert '(layer F.Cu (type signal)' in dsn
    assert '(plane N1 (polygon F.Cu 0' in dsn
    assert '(layer In1.Cu (type power)' in dsn
    assert '(plane N1 (polygon In1.Cu 0' in dsn
    policy['nets']['data']['max_vias'] = 1
    with pytest.raises(ValueError, match='zero-new-via policy'):
        export_design(board, policy)


@pytest.mark.parametrize('include_active_pour', [False, True])
def test_real_freerouting_filled_protected_plane(include_active_pour):
    exe = os.environ.get('KICAD_SCENE_TEST_FREEROUTING')
    if not exe:
        pytest.skip('set KICAD_SCENE_TEST_FREEROUTING to run real binary integration')
    from kicad_scene.routing.freerouting import route
    board, policy = filled_plane_fixture()
    if include_active_pour:
        add_protected_active_pour(board, policy)
    result, report = route(board, policy, executable=exe, timeout=60)
    assert report['status'] == 'accepted', report
    assert result['regions'] == board['regions']
    assert not result['vias']
    assert all(t['net']=='data' and t['layer'] in ('F.Cu','B.Cu') for t in result['tracks'])
    assert audit(result)['joined_links'] == 2


def test_session_rejects_clean_report_with_copper_on_protected_plane(tmp_path):
    board, _, policy = fixture()
    board['layers'] = ['F.Cu', 'In1.Cu', 'B.Cu']
    policy['protected_layers'] = ['In1.Cu']
    baseline = copy.deepcopy(board)
    _, mapping = export_design(board, policy)
    path = '(net N0 (wire (path {} 2000 2010000 -3030000 2090000 -3030000)))'
    with pytest.raises(ValueError, match=r"layer policy for 'data': In1\.Cu at .*allowed: B\.Cu, F\.Cu"):
        import_session(board, policy, mapping, session(tmp_path, mapping, path.format('In1.Cu')))
    assert board == baseline
    accepted = import_session(board, policy, mapping, session(tmp_path, mapping, path.format('F.Cu')))
    assert accepted['tracks'][0]['layer'] == 'F.Cu'


def test_session_identifies_net_and_width_when_router_changes_track_class(tmp_path):
    board, _, policy = fixture()
    _, mapping = export_design(board, policy)
    path = session(tmp_path, mapping,
                   '(net N0 (wire (path F.Cu 2500 2010000 -3030000 2090000 -3030000)))')
    with pytest.raises(ValueError, match=r"width policy for 'data' on F\.Cu: 0\.25 mm, expected 0\.2 mm"):
        import_session(board, policy, mapping, path)


def test_missing_protected_fill_fails_before_router_launch():
    board, _, policy = fixture()
    board['layers'] = ['F.Cu', 'In1.Cu', 'B.Cu']
    board['regions'] = [{
        'id': 'return_plane', 'net': 'data', 'layer': 'In1.Cu',
        'shape': {'kind': 'rect', 'bounds': [200.5, 300.5, 209.5, 304.5]},
        'fill_status': 'unfilled',
    }]
    # A refillable ordinary region remains supported. Labelling its layer as
    # protected makes omission incorrect even with no protected-net list.
    policy['protected_layers'] = ['In1.Cu']
    with pytest.raises(ValueError, match=r"cannot omit protected region 'return_plane'.*net 'data', layer In1[.]Cu"):
        export_design(board, policy)
    policy['protected_layers'] = []
    for settings in policy["nets"].values():
        settings["active_layers"] = board["layers"]
    dsn, _ = export_design(board, policy)
    assert '(plane ' not in dsn


def test_protected_nets_are_excluded_from_search_but_not_session_verification(tmp_path):
    board, _, policy = fixture()
    board['nets'].append('locked')
    policy['nets']['locked'] = dict(policy['nets']['data'])
    board['tracks'].extend([
        {'id':'frozen', 'net':'locked','layer':'F.Cu','a':[201,304],'b':[209,304],'width_mm':.2},
        {'id':'native-subgrid','net':'locked','layer':'F.Cu','a':[209,304],'b':[209.0001,304],'width_mm':.2},
    ])
    policy['protected_nets']=['locked']
    dsn, mapping=export_design(board,policy)
    assert len(mapping['ignored_classes'])==1
    assert f"(class {mapping['ignored_classes'][0]} N2 " in dsn
    assert mapping['collapsed_track_ids']==['native-subgrid']
    assert '(net N2) (type protect)' in dsn
    retained='(net N2 (wire (path F.Cu 2000 2010000 -3040000 2090000 -3040000)))'
    candidate=import_session(board,policy,mapping,session(tmp_path,mapping,retained))
    assert candidate==board
    with pytest.raises(ValueError,match='1 tracks, 0 vias'):
        import_session(board,policy,mapping,session(tmp_path,mapping,''))
    other='(wire (path F.Cu 2000 2090000 -3040000 2100000 -3040000))'
    with pytest.raises(ValueError,match='modified a protected net'):
        import_session(board,policy,mapping,session(tmp_path,mapping,retained[:-1]+other+')'))


def test_existing_arc_is_not_projected_as_a_chord():
    board, _, policy = fixture()
    board['tracks']=[{'id':'tuned','net':'data','layer':'F.Cu',
                      'a':[201,303],'mid':[205,302],'b':[209,303],'width_mm':.2}]
    with pytest.raises(ValueError,match='cannot project existing curved track'):
        export_design(board,policy)


def power_reservation_fixture():
    board, policy = filled_plane_fixture()
    policy["protected_layers"] = []
    board["regions"][0].update(id="intentional", layer="B.Cu", connect_clearance=.23)
    board["regions"][0]["fills"][0]["layer"] = "B.Cu"
    board["pads"][1]["layers"] = ["B.Cu"]
    policy["nets"]["data"]["max_vias"] = 1
    policy["nets"]["data"]["active_layers"] = board["layers"]
    policy["reserve_power_regions"] = ["intentional"]
    return board, policy


def test_power_reservation_projects_and_keeps_default_guard():
    board, policy = power_reservation_fixture()
    before = copy.deepcopy(board)
    dsn, mapping = export_design(board, policy)
    assert "(plane N1 (polygon B.Cu 0" in dsn
    assert "(layer B.Cu (type signal)" in dsn
    assert "(keepout (polygon B.Cu " in dsn
    assert "(keepout (polygon F.Cu " not in dsn
    assert "(via_keepout (polygon F.Cu " in dsn
    assert "(via_keepout (polygon In1.Cu " in dsn
    assert "(via_keepout (polygon B.Cu " in dsn
    assert mapping["reserved_power_regions"] == ["intentional"]
    assert board == before
    policy["reserve_power_regions"] = []
    with pytest.raises(ValueError, match="zero-new-via policy"):
        export_design(board, policy)


def test_power_reservation_never_ignores_an_unselected_protected_fill():
    board, policy = power_reservation_fixture()
    extra = copy.deepcopy(board["regions"][0])
    extra.update(id="other-power-fill", layer="In1.Cu")
    extra["fills"][0]["layer"] = "In1.Cu"
    board["regions"].append(extra)
    with pytest.raises(ValueError, match="zero-new-via policy"):
        export_design(board, policy)


@pytest.mark.parametrize("value", ["intentional", ["intentional"] * 2, ["not-declared"]])
def test_invalid_power_reservation_fails_closed(value):
    board, policy = power_reservation_fixture()
    policy["reserve_power_regions"] = value
    with pytest.raises(ValueError, match="unique region IDs|must have stored fill"):
        export_design(board, policy)


def test_power_reservation_checks_returned_wires_and_vias(tmp_path):
    board, policy = power_reservation_fixture()
    _, mapping = export_design(board, policy)
    via = next(iter(mapping["vias"]))
    inside_via = f'(net N0 (via "{via}" 2050000 -3017000))'
    with pytest.raises(ValueError, match="via enters reserved power"):
        import_session(board, policy, mapping, session(tmp_path, mapping, inside_via))
    same_layer = '(net N0 (wire (path B.Cu 2000 2030000 -3017000 2070000 -3017000)))'
    with pytest.raises(ValueError, match="track enters reserved power"):
        import_session(board, policy, mapping, session(tmp_path, mapping, same_layer))
    outside_via = f'(net N0 (via "{via}" 2050000 -3030000))'
    other_layer = same_layer.replace("B.Cu", "F.Cu")
    route = other_layer[:-1] + outside_via[len("(net N0 "):]
    candidate = import_session(board, policy, mapping, session(tmp_path, mapping, route))
    with pytest.raises(ValueError, match="projection does not match the power reservations"):
        import_session(board, {**policy, "reserve_power_regions": []}, mapping,
                       session(tmp_path, mapping, route))
    assert candidate["vias"][0]["at"] == [205,303]
    assert candidate["regions"] == board["regions"]


def test_real_freerouting_closes_opposite_layer_signal_with_a_reserved_power_region():
    exe = os.environ.get("KICAD_SCENE_TEST_FREEROUTING")
    if not exe:
        pytest.skip("set KICAD_SCENE_TEST_FREEROUTING to run real binary integration")
    from kicad_scene.routing.freerouting import route
    board, policy = power_reservation_fixture()
    result, report = route(board, policy, executable=exe, timeout=60)
    assert report["status"] == "accepted", report
    assert len(result["vias"]) == 1
    assert result["regions"] == board["regions"]
    assert report["search_projection"]["reserved_power_regions"] == ["intentional"]


def test_power_reservation_does_not_emit_keepouts_enclosing_signal_or_power_smd_pin():
    from shapely.geometry import Point
    from kicad_scene.routing.power_reservation import resolve, search_obstacles
    board, policy = power_reservation_fixture()
    for pad in board["pads"][-2:]:
        pad.update(layers=["B.Cu"], plated=False, drill_mm=0)
    reservations = list(search_obstacles(board, policy, resolve(board, policy)))
    back_tracks = [geom for geom, layers, kind in reservations
                   if layers == ["B.Cu"] and kind == "keepout"]
    assert len(back_tracks) > 1  # Pin windows have been decomposed into DSN-simple polygons.
    assert all(not g.interiors and g.is_valid for g in back_tracks)
    assert any(g.covers(Point(205,301)) for g in back_tracks)
    assert all(not g.covers(Point(*pad["at"]))
               for g in back_tracks for pad in board["pads"][-2:])


def test_preserve_fill_option_requires_prepare(tmp_path):
    board, intent, _ = fixture()
    run, output, _ = cli(tmp_path, board, intent, "--preserve-fill")
    assert run.returncode == 2 and not output.exists()
    assert "requires --prepare" in run.stderr

def test_freerouting_arguments_disable_native_automatic_width_reduction(monkeypatch):
    from types import SimpleNamespace
    from kicad_scene.routing import freerouting

    board, _, policy = fixture()
    monkeypatch.setattr(freerouting, 'discover', lambda _: __file__)
    captured = []

    def fake_run(args, **kwargs):
        captured.extend(args)
        return SimpleNamespace(returncode=2, stderr='synthetic stop', stdout='')

    monkeypatch.setattr(freerouting.subprocess, 'run', fake_run)
    with pytest.raises(ValueError, match='synthetic stop'):
        freerouting.route(board, policy)
    assert '--router.automatic_neckdown=false' in captured
    fallback = next(a for a in captured if a.startswith('--router.autorouter.fallback_strategies='))
    assert 'direct-first' in fallback and 'continue-auto-neck' not in fallback
    assert '--router.autorouter.explore_fallback_strategies=none' in captured


def test_import_width_policy_rejects_implicit_fallback_neckdown(tmp_path):
    board, _, policy = fixture()
    policy['nets']['data']['width_mm'] = .23
    _, mapping = export_design(board, policy)
    path = session(tmp_path, mapping, '(net N0 (wire (path F.Cu 1500 2010000 -3030000 2090000 -3030000)))')
    with pytest.raises(ValueError, match='violated track width policy'):
        import_session(board, policy, mapping, path)
