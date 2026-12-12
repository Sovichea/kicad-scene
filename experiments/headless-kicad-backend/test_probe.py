"""Local tests of the experiment itself, not of upstream KiCad execution."""
import copy
import json
import sys

import pytest

import probe


def test_fixture_and_exact_geometry(tmp_path):
    expected,native,commands=probe.prepare_schematic(tmp_path/'sch')
    assert all(p.inspect_geometry()['status']=='clear' for p in probe.plans())
    assert len(probe.geometry(expected/'left.kicad_sch')['junctions'])==1
    assert len(probe.geometry(expected/'left.kicad_sch')['no_connects'])==2
    assert all(c['params']['snapToPins'] is False for c in commands if c['command']=='add_schematic_wire')
    assert not list(native.glob('*.kicad_sch'))
    changed=tmp_path/'changed.kicad_sch'; original=expected/'left.kicad_sch'
    changed.write_text(original.read_text().replace('(at 50.8 48.26 90)','(at 50.8 46.99 90)',1))
    assert probe.geometry(original)!=probe.geometry(changed)


def test_board_target(tmp_path):
    candidate=probe.board_pose(tmp_path);target=probe.board_pose(tmp_path,True)
    assert probe.compare_board(target,target)['qualified']
    assert not probe.compare_board(target,candidate)['qualified']


def test_jsonl_protocol(tmp_path,monkeypatch):
    # This intentionally synthetic echo process verifies framing only.
    mock=tmp_path/'echo.py';mock.write_text('import json,sys,os\nassert os.environ["KICAD_BACKEND"]=="swig"\nassert "DISPLAY" not in os.environ and "TEST_SECRET" not in os.environ\nprint(json.dumps({"type":"ready"}),flush=True)\nfor line in sys.stdin:\n r=json.loads(line); print(json.dumps({"success": True, "_requestId":r["requestId"]}),flush=True)\n')
    monkeypatch.setenv('DISPLAY',':100');monkeypatch.setenv('TEST_SECRET','never-send')
    result=probe.call_worker(sys.executable,mock,[probe.cmd('first'),probe.cmd('second')],tmp_path/'good')
    assert not result['failed'] and len(result['responses'])==2
    mock.write_text('import json,sys\nprint(json.dumps({"type":"ready"}))\nfor line in sys.stdin: print(json.dumps({"success": True, "_requestId":"wrong"}))\n')
    with pytest.raises(RuntimeError,match='unexpected or duplicate'):probe.call_worker(sys.executable,mock,[probe.cmd('first')],tmp_path/'wrong')
    mock.write_text('import time\ntime.sleep(10)\n')
    with pytest.raises(RuntimeError,match='uncertain; no replay'):probe.call_worker(sys.executable,mock,[probe.cmd('first')],tmp_path/'timeout',timeout=.1)


@pytest.mark.parametrize(('messages','error'), [
    ([{'success': False, 'message': 'import failed'}], 'did not announce readiness'),
    ([{'type': 'ready'}, {'type': 'ready'}], 'unexpected or duplicate'),
    ([{'type': 'ready'}, {'success': True}], 'unexpected or duplicate'),
    ([{'type': 'ready'}, {'success': True, '_requestId': []}], 'unexpected or duplicate'),
    ([{'type': 'ready'}, {'success': True, '_requestId': 'poc-0000'},
      {'success': True, '_requestId': 'poc-0000'}], 'unexpected or duplicate'),
    ([{'type': 'ready'}], 'responses=0/1'),
    ([], 'ready=False'),
])
def test_worker_rejects_protocol_errors(tmp_path, messages, error):
    mock=tmp_path/'echo.py'
    mock.write_text('import json,sys\nmessages='+repr(messages)+'\nif messages:\n print(json.dumps(messages[0]),flush=True)\n if messages[0]=={"type":"ready"}:\n  sys.stdin.readline()\n  for r in messages[1:]: print(json.dumps(r),flush=True)\n')
    with pytest.raises(RuntimeError,match=error):
        probe.call_worker(sys.executable,mock,[probe.cmd('first')],tmp_path/'bad')


def test_label_adapter_preserves_native_bytes(tmp_path):
    expected, native, _ = probe.prepare_schematic(tmp_path/'sch')
    for name in ('left','right'):
        path = expected/(name+'.kicad_sch')
        raw = path.read_text()
        at = raw.index('(hierarchical_label')
        altered = raw[:at]+raw[at:].replace('(size 1 1)','(size 1.27 1.27)',1)
        (native/path.name).write_text(altered)
    before = {p.name:p.read_bytes() for p in native.glob('*.kicad_sch')}
    hybrid = tmp_path/'hybrid'
    changes = probe.adapt_label_effects(expected,native,hybrid)
    assert len(changes)==2
    for name in ('left','right'):
        file = name+'.kicad_sch'
        assert (native/file).read_bytes()==before[file]
        assert (hybrid/file).read_bytes()==(expected/file).read_bytes()
    assert (hybrid/'probe.kicad_pro').is_file()
    assert (hybrid/'fp-lib-table').is_file()
    assert (hybrid/'Test.pretty/R.kicad_mod').is_file()


@pytest.mark.parametrize('defect', ['anchor','wire','label_name','duplicate'])
def test_label_adapter_rejects_unrelated_changes(tmp_path,defect):
    expected,native,_=probe.prepare_schematic(tmp_path/'sch')
    for name in ('left','right'):
        raw=(expected/(name+'.kicad_sch')).read_text()
        if name=='left':
            if defect=='anchor': raw=raw.replace('(at 62.23 57.15 180)','(at 63.5 57.15 180)')
            elif defect=='wire': raw=raw.replace('(wire (pts','(wire_changed (pts',1)
            elif defect=='label_name': raw=raw.replace('(hierarchical_label "LINK"','(hierarchical_label "OTHER"',1)
            else:
                node=next(raw[a:b] for a,b in probe.pcb_export._direct_children(raw,raw.index('(')) if raw[a:b].startswith('(hierarchical_label'))
                raw=raw.rstrip()[:-1]+node+'\n)\n'
        (native/(name+'.kicad_sch')).write_text(raw)
    hybrid=tmp_path/'hybrid'
    with pytest.raises(ValueError):probe.adapt_label_effects(expected,native,hybrid)
    assert not hybrid.exists()
