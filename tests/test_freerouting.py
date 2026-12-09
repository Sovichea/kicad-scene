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


@pytest.mark.parametrize('case,expected_vias', [('simple',0),('opposite',1),('barrier',2),('protected',0)])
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
