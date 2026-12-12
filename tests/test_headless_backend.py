"""Transaction and transport regressions; actual CAD is exercised by branch CI."""
import json
import sys

import pytest

from kicad_scene import headless_backend as hb


@pytest.fixture
def worker(tmp_path):
    p=tmp_path/'worker.py'
    p.write_text('''import json, os, sys, time
from pathlib import Path
assert os.environ['KICAD_BACKEND']=='swig'
assert 'DISPLAY' not in os.environ and 'TEST_SECRET' not in os.environ
print(json.dumps({'type':'ready'}),flush=True)
for line in sys.stdin:
    r=json.loads(line); p=r['params']; name=r['command']
    if name=='stall': time.sleep(10)
    if name=='bad_id': print(json.dumps({'success':True,'_requestId':'bad'}),flush=True); continue
    if name=='duplicate':
        print(json.dumps({'success':True,'_requestId':r['requestId']}),flush=True)
        print(json.dumps({'success':True,'_requestId':r['requestId']}),flush=True); continue
    if name=='null': print('null',flush=True); continue
    if name=='create_schematic': (Path(p['path'])/(p['name']+'.kicad_sch')).write_text('new candidate')
    print(json.dumps({'success':name!='fail','_requestId':r['requestId'], 'errors':['partial'] if name=='partial' else []}),flush=True)
''')
    return p


def cmd(command,**params): return dict(command=command,params=params)


def test_worker_sequential_and_filtered(worker,tmp_path,monkeypatch):
    monkeypatch.setenv('DISPLAY',':0');monkeypatch.setenv('TEST_SECRET','secret')
    r=hb.run_worker(sys.executable,worker,[cmd('first'),cmd('second')],tmp_path/'log')
    assert r['status']=='executed' and r['sent']==2 and len(r['responses'])==2


@pytest.mark.parametrize('failure',['fail','partial'])
def test_worker_stops_after_failed_reply(worker,tmp_path,failure):
    r=hb.run_worker(sys.executable,worker,[cmd('first'),cmd(failure),cmd('must_not_execute')],tmp_path/'log')
    assert r['status']=='failed' and r['sent']==2 and len(r['responses'])==2
    assert r['failed'][0]['request']['command']==failure


@pytest.mark.parametrize('name,pattern',[('bad_id','unexpected or duplicate'),('duplicate','unexpected or duplicate'),('null','unexpected or duplicate'),('stall','uncertain; no replay')])
def test_worker_rejects_uncertain_results(worker,tmp_path,name,pattern):
    with pytest.raises(hb.BackendError,match=pattern):
        hb.run_worker(sys.executable,worker,[cmd(name)],tmp_path/'log',timeout=.4 if name=='stall' else 10)
    assert json.loads((tmp_path/'log/worker-report.json').read_text())['status']=='uncertain'


@pytest.fixture
def transaction(tmp_path,worker,monkeypatch):
    monkeypatch.setattr(hb.HeadlessBackend,'entry',lambda self: worker)
    src=tmp_path/'source';src.mkdir();(src/'original.kicad_sch').write_text('immutable')
    return hb.HeadlessBackend(tmp_path),src,tmp_path/'candidate-run',hb.manifest(src)


def test_transaction_independent_verification(transaction):
    b,src,out,base=transaction
    def verify(candidate,evidence):
        assert (candidate/'new.kicad_sch').read_text()=='new candidate'
        (evidence/'proof.txt').write_text('independent test')
        return {'qualified':True}
    r=b.execute(src,out,[cmd('create_schematic',path='.',name='new')],expected_baseline=base,verify=verify)
    assert r['qualified'] and r['status']=='qualified' and hb.manifest(src)==base
    assert r['candidate']==hb.manifest(out/'candidate')
    assert (out/'transaction.json').is_file()


@pytest.mark.parametrize('case',['rejected','mutating_verifier','stale_source'])
def test_transaction_fails_closed(transaction,case):
    b,src,out,base=transaction
    def verify(candidate,evidence):
        if case=='mutating_verifier': (candidate/'new.kicad_sch').write_text('bad')
        if case=='stale_source': (src/'original.kicad_sch').write_text('external edit')
        return {'qualified':case!='rejected'}
    r=b.execute(src,out,[cmd('create_schematic',path='.',name='new')],expected_baseline=base,verify=verify)
    assert not r['qualified'] and r['status'] in ('verification_failed','uncertain')
    assert (out/'transaction.json').is_file()


def test_transaction_stale_baseline_and_existing_output(transaction):
    b,src,out,base=transaction
    with pytest.raises(hb.BackendError,match='stale source'):
        b.execute(src,out,[],expected_baseline={},verify=lambda *_: {'qualified':True})
    assert not out.exists()
    out.mkdir()
    with pytest.raises(FileExistsError): b.execute(src,out,[],expected_baseline=base,verify=lambda *_: {'qualified':True})


@pytest.mark.parametrize('command',[cmd('create_schematic',path='../outside',name='new'),cmd('create_schematic',path='.',name='../outside'),cmd('create_schematic',path='/tmp',name='new'),cmd('add_schematic_wire',schematicPath='a.kicad_sch',waypoints=[[1,1],[2,1]]),cmd('batch_add_components',schematicPath='a.kicad_sch',components=[]),cmd('save_project'),cmd('save_board',boardPath='foo.kicad_pro')])
def test_path_and_command_contract(tmp_path,command):
    with pytest.raises(hb.BackendError):hb.scoped_commands([command],tmp_path)


def test_no_symlink_or_nested_output(transaction,tmp_path):
    b,src,out,base=transaction
    with pytest.raises(hb.BackendError,match='separate'):
        b.execute(src,src/'out',[],expected_baseline=base,verify=lambda *_: {'qualified':True})
    (src/'link').symlink_to(tmp_path/'absent')
    with pytest.raises(hb.BackendError,match='symlink'):hb.manifest(src)

def test_offline_backend_discovery(tmp_path, monkeypatch):
    monkeypatch.delenv("KICAD_SCENE_HEADLESS_UPSTREAM", raising=False)
    monkeypatch.delenv("KICAD_SCENE_HEADLESS_PYTHON", raising=False)
    assert hb.discover()["status"]=="not_configured"
    assert hb.discover(tmp_path)["status"]=="unavailable"
    entry=tmp_path/"python/kicad_interface.py";entry.parent.mkdir();entry.write_text("")
    assert hb.discover(tmp_path,sys.executable)["status"]=="discoverable"
    def fake_entry(self): return entry
    monkeypatch.setattr(hb.HeadlessBackend,"entry",fake_entry)
    from subprocess import CompletedProcess
    monkeypatch.setattr(hb.subprocess,"run",lambda *a,**k: CompletedProcess(a[0],0,'{"pcbnew":"10.0.8"}',''))
    assert hb.discover(tmp_path,sys.executable,probe=True)["status"]=="ready"
    monkeypatch.setattr(hb.subprocess,"run",lambda *a,**k: CompletedProcess(a[0],0,'{"pcbnew":"9.0.0"}',''))
    assert hb.discover(tmp_path,sys.executable,probe=True)["status"]=="unavailable"
