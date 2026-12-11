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
    mock.write_text('import json,sys\nsys.stdin.read()\nfor r in '+repr(messages)+': print(json.dumps(r))\n')
    with pytest.raises(RuntimeError,match=error):
        probe.call_worker(sys.executable,mock,[probe.cmd('first')],tmp_path/'bad')
