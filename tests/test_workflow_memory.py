"""Exercise persistence, scope, bounded onboarding and the optional adapter."""
import json
from pathlib import Path
import subprocess

import pytest

from kicad_scene import setup_cli, workflow_memory as wm, openviking_memory as ov, workspace_context
from kicad_scene.cli import main

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def project(tmp_path, monkeypatch):
    monkeypatch.setenv('KICAD_SCENE_MEMORY_HOME',str(tmp_path/'shared-memory'))
    return setup_cli.create_project(tmp_path/'board',ROOT)


def record(project, **kwargs):
    data = dict(kind='correction',stage='M3',text='Place U.FL on top edge',
                reason='Avoid header interference',source='Move U.FL to top edge so cable clears the headers',
                authority='user',entities=['U.FL','header','antenna'],supersedes=[])
    data.update(kwargs)
    return wm.add(project,**data)


def test_startup_context_is_compact_and_reference_first(project,monkeypatch,capsys):
    monkeypatch.chdir(project/'source')
    assert main(['workflow','instructions'])==0
    instructions=capsys.readouterr().out
    assert instructions.startswith('G0:')
    assert 'catalog reference search' in instructions
    assert 'internet' in instructions
    assert 'Each user turn' in instructions and 'memory add' in instructions
    assert 'subagents' in instructions and 'AGENT-PARALLEL.md' in instructions

    assert 'subagents whenever possible' in instructions
    assert 'parts/catalogs' in instructions and 'PCB layout' in instructions
    assert 'Delegate independent reference and manufacturing research' in instructions
    for stage in wm.STAGES:
        assert ('Delegate' in stage['instructions'] or 'actual host subagents' in stage['instructions']), stage['id']
    assert 'generate delivery' not in instructions
    assert len(instructions.encode()) < 2200
    agent_text=(project/'AGENTS.md').read_text(encoding='utf-8')
    assert 'Every user turn' in agent_text and 'even chat-only' in agent_text
    assert 'memory learn --share' in agent_text and 'Report recording failures' in agent_text
    assert 'subagents' in agent_text and 'AGENT-PARALLEL.md' in agent_text
    assert (project/'.kicad-scene/docs/AGENT-PARALLEL.md').is_file()
    assert len(agent_text.encode()) < 4000
    assert main(['workflow','instructions','--checklist'])==0
    checklist=capsys.readouterr().out
    assert '## G0.' in checklist and '## G1.' not in checklist
    assert 'reference-first research' in checklist


def test_decisions_survive_refresh_and_cross_session(project,monkeypatch,capsys):
    first=record(project)
    assert record(project)==first
    with pytest.raises(ValueError,match='cannot supersede'):
        record(project,authority='agent',supersedes=[first])
    second=record(project,text='Place U.FL on right edge',source='Use right edge instead',supersedes=[first])
    assert len(wm.decisions(project,True))==2
    assert [r['id'] for r in wm.decisions(project)]==[second]
    state=wm.load(project)
    assert main(['context',str(project),'--refresh'])==0
    assert wm.load(project)['project_id']==state['project_id']
    monkeypatch.chdir(project/'source')
    capsys.readouterr()
    assert main(['workflow','instructions'])==0
    text=capsys.readouterr().out
    assert 'right edge' in text and 'top edge' not in text
    assert main(['memory','search','U.FL'])==0
    assert json.loads(capsys.readouterr().out)[0]['id']==second


def test_generalized_knowledge_separate_from_project_corrections(project,tmp_path,monkeypatch,capsys):
    first=record(project)
    args=(project,first,'engineering','Prefer accessible board-edge U.FL placement; check cable and header clearance',
          'When compatible with RF layout and mechanical constraints',['U.FL','header'])
    with pytest.raises(ValueError,match='--share'):
        wm.learn(*args,False)
    lesson=wm.learn(*args,True)
    assert wm.learn(*args,True)==lesson
    other=setup_cli.create_project(tmp_path/'other',ROOT)
    assert wm.decisions(other)==[]
    monkeypatch.chdir(other)
    assert main(['knowledge','search','U.FL headers'])==0
    result=json.loads(capsys.readouterr().out)
    assert any(r['id']==lesson for r in result)
    stored=next(r for r in result if r['id']==lesson)
    assert stored['authority']=='advisory' and 'top edge' not in json.dumps(stored)
    (other/'requirements.md').write_text('New radio board with U.FL antenna and headers.')
    initial=wm.instruction(other)
    assert lesson in initial and 'top edge' not in initial
    assert main(['knowledge','retire',lesson,'--reason','Replaced by improved guidance'])==0
    assert not wm.lessons(other)


def test_procedure_recipe_invalidates_when_kit_changes(project):
    first=record(project,kind='decision',authority='verified',text='Used facing pins',source='docs/verified-composition.md')
    lesson=wm.learn(project,first,'procedure','Use placeFacing for aligned pins','When composing supported symbols',['placeFacing'],True)
    assert [r['id'] for r in wm.lessons(project)]==[lesson]
    # Simulate installation of a new verified kit manifest.
    path=project/'.kicad-scene/context.json'
    data=json.loads(path.read_text());data['version']='different-version';path.write_text(json.dumps(data))
    assert wm.lessons(project)==[]


def test_checkpoint_and_milestone_evidence_order(project,monkeypatch,capsys):
    monkeypatch.chdir(project)
    assert main(['workflow','checkpoint','--summary','Reviewed reference outline','--next','Compare connector positions'])==0
    assert wm.status(project)['checkpoint']['next']=='Compare connector positions'
    capsys.readouterr()
    assert main(['workflow','next'])==0
    assert 'Compare connector positions' in capsys.readouterr().out
    research=project/'docs/reference-research.md';research.write_text('Example test evidence, not real engineering approval.')
    review=project/'docs/g0.md';review.write_text('Test baseline review')
    with pytest.raises(ValueError,match='current stage'):
        wm.complete(project,'M2','test-rev',['docs/g0.md'],'approved fixture')
    with pytest.raises(ValueError,match='explicit human approval'):
        wm.complete(project,'G0','test-rev',['docs/g0.md'])
    assert wm.complete(project,'G0','test-rev',['docs/g0.md'],'approved fixture')=='M1'
    assert wm.status(project)['checkpoint'] is None
    review.write_text('modified review')
    assert wm.status(project)['stale_evidence'][0]['stage']=='G0'
    with pytest.raises(ValueError,match='reopen'):
        wm.complete(project,'M1','test-rev',['docs/g0.md'],'approved fixture')
    wm.reopen(project,'G0','fixture evidence changed')
    assert wm.status(project)['accepted_records']==[]
    assert wm.complete(project,'G0','test-rev2',['docs/g0.md'],'approved fixture')=='M1'
    for stage in ('M1','M2','M3'):
        f=project/f'docs/{stage}.md';f.write_text('fixture evidence for '+stage)
        if stage=='M2':
            from test_schematic_audit import pair_fixture, reference_fixture
            from kicad_scene import schematic_audit
            native=pair_fixture(project/'source')
            refs=reference_fixture(native,project/'docs/schematic-references.json')
            (project/'docs/schematic-audit.json').write_text(json.dumps(schematic_audit.audit(native,refs)))
            from kicad_scene import schematic_review as sr
            folder=project/'docs/schematic-render';folder.mkdir()
            plot=folder/'pair.svg';plot.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1"/></svg>')
            _,snap=sr.snapshot(native);h=schematic_audit.hash_file(plot)
            sr.write(folder/'manifest.json',{'schema':sr.RENDER,'kicad_version':'10.0.8',**snap,'plots':{'pair.svg':h}})
            sr.write(folder/'review.json',{'manifest_sha256':schematic_audit.hash_file(folder/'manifest.json'),'sheets':{'pair.svg':{'sha256':h,'observations':'Synthetic fixture review'}}})
            replay=project/'outputs/reproduced/pair.kicad_sch';replay.parent.mkdir(parents=True);replay.write_bytes(native.read_bytes())
            compose=project/'source/compose.mjs';compose.write_text('// synthetic fixture')
            sr.write(project/'docs/schematic-reproduction.json',sr.reproduction(project,native,replay,[compose]))
            wm.complete(project,stage,'test-rev2',[f'docs/{stage}.md'],'approved fixture','source/pair.kicad_sch')
        elif stage=='M3':
            from test_fanout_audit import write_evidence
            from test_placement_preflight import bundle_board
            board=bundle_board()
            with pytest.raises(ValueError,match='requires --fanout-board'):
                wm.complete(project,stage,'test-rev2',[f'docs/{stage}.md'],'approved fixture')
            args=write_evidence(project/'docs', 'm3', board)
            wm.complete(project,stage,'test-rev2',[f'docs/{stage}.md'],'approved fixture',
                        fanout_board='docs/'+args[0].name,fanout_plan='docs/'+args[1].name,
                        fanout_report='docs/'+args[2].name)
        else:
            wm.complete(project,stage,'test-rev2',[f'docs/{stage}.md'],'approved fixture')
    assert wm.status(project)['stage']=='M4'
    # Routing changes are expected, but changed placement/rules are stale.
    live=project/'docs/m3-board.json'
    old=live.read_text()
    changed=json.loads(old);changed['rules']['clearance_mm']+=.01
    live.write_text(json.dumps(changed))
    assert any(e['stage']=='M3' for e in wm.status(project)['stale_evidence'])
    live.write_text(old)
    assert not wm.status(project)['stale_evidence']
    with pytest.raises(ValueError,match='requires scoped checkpoint'):
        wm.routing_guard(project,board,checkpoint=False)
    plan,guard=wm.routing_guard(project,board,checkpoint=True)
    assert plan['schema']=='pcb-fanout-plan/1'
    guard(board)
    assert wm.fill_guard(project, board, board) == plan
    changed = json.loads(json.dumps(board))
    changed['tracks'].append({'id':'unexpected','net':'P0','layer':'upper',
                              'a':[201,302],'b':[202,302],'width_mm':.25})
    with pytest.raises(ValueError, match='fill changed authored copper inventory'):
        wm.fill_guard(project, board, changed)
    assert '### G4c.' not in wm.instruction(project,True)
    f=project/'docs/M4.md';f.write_text('fixture internal check')
    with pytest.raises(ValueError,match='internal gate'):
        wm.complete(project,'M4','test-rev2',['docs/M4.md'],'not needed')
    with pytest.raises(ValueError,match='requires --fanout-board'):
        wm.complete(project,'M4','test-rev2',['docs/M4.md'])
    args=write_evidence(project/'docs', 'm4', board)
    kwargs=dict(fanout_board='docs/'+args[0].name,fanout_plan='docs/'+args[1].name,
                fanout_report='docs/'+args[2].name)
    report=args[2].read_text()
    args[2].write_text('{}')
    with pytest.raises(ValueError,match='stale or altered'):
        wm.complete(project,'M4','test-rev2',['docs/M4.md'],**kwargs)
    args[2].write_text(report)
    assert wm.complete(project,'M4','test-rev2',['docs/M4.md'],**kwargs)=='M5'
    _,guard=wm.routing_guard(project,board,checkpoint=False)
    guard(board)
    with pytest.raises(ValueError,match='M5 requires --fanout-board'):
        wm.complete(project,'M5','test-rev2',['docs/M4.md'])
    assert '### G4c.' in wm.instruction(project,True)
    assert '### G4a.' not in wm.instruction(project,True)
    wm.reopen(project,'M2','changed circuit')
    assert wm.status(project)['accepted_records']==['G0','M1']


def test_m1_assertions_are_revision_bound_and_recorded(project):
    from kicad_scene.electrical_assertions import SCHEMA
    (project/'docs/reference-research.md').write_text('fixture research')
    (project/'docs/review.md').write_text('fixture evidence')
    wm.complete(project,'G0','g0',['docs/review.md'],'approved fixture')
    spec = project/'docs/electrical-assertions.json'
    specification = {'schema':SCHEMA,'intent_revision':'different','assertions':[
        {'id':'power','type':'pin_on_net','pin':{'ref':'U1','pin':'1'},'net':'VCC'}]}
    spec.write_text(json.dumps(specification))
    with pytest.raises(ValueError,match='exact M1 revision'):
        wm.complete(project,'M1','m1',['docs/review.md'],'approved fixture')
    specification['intent_revision']='m1'
    spec.write_text(json.dumps(specification))
    assert wm.complete(project,'M1','m1',['docs/review.md'],'approved fixture')=='M2'
    assert any(e['path']=='docs/electrical-assertions.json' for e in wm.load(project)['events'][-1]['evidence'])
    spec.write_text('{}')
    assert wm.status(project)['stale_evidence'][0]['stage']=='M1'


def test_openviking_local_opt_in_and_peer_isolation(project,tmp_path):
    peer=ov.status(project)['peer']
    assert not ov.status(project)['capture'] and not ov.status(project)['recall']
    env={'OPENVIKING_AUTO_CAPTURE':'true','OPENVIKING_PEER_ID':'wrong'}
    ov.launch_environment(project,env)
    assert env['OPENVIKING_AUTO_CAPTURE']=='false' and env['OPENVIKING_PEER_ID']==peer
    ov.configure(project,True)
    assert ov.status(project)['recall'] and not ov.status(project)['capture']
    ov.configure(project,True,True)
    ov.launch_environment(project,env)
    assert env['OPENVIKING_AUTO_CAPTURE']=='true' and env['OPENVIKING_RECALL_PEER_SCOPE']=='actor'
    assert env['OPENVIKING_RECALL_LIMIT']=='6'
    assert subprocess.run(['git','check-ignore','-q','.openviking/config.local.json'],cwd=project).returncode==0
    assert subprocess.run(['git','check-ignore','-q','.openviking/config.json'],cwd=project).returncode==1
    other=setup_cli.create_project(tmp_path/'other',ROOT)
    assert ov.status(other)['peer']!=peer
    assert not ov.status(other)['capture']
    ov.configure(project,False)
    assert not ov.status(project)['capture']


def test_openviking_sync_only_managed_public_docs(project,monkeypatch):
    (project/'docs/private.md').write_text('confidential project correction')
    (project/'.kicad-scene/private.md').write_text('not in manifest')
    with pytest.raises(ValueError,match='enable'):
        ov.sync_public(project)
    ov.configure(project,True)
    monkeypatch.setattr(ov.shutil,'which',lambda name:'/mock/ov')
    calls=[]
    def run(cmd,**kwargs):
        calls.append(cmd)
        export=Path(cmd[2]);files=list(export.rglob('*'))
        assert (export/'AUTHORING.md').is_file()
        assert not any(p.name in ('private.md','workflow.json','context.json') for p in files)
        assert all(p.suffix=='.md' for p in files if p.is_file())
        assert cmd[3]=='--to' and cmd[4].startswith('viking://~/resources/kicad-scene/')
        return subprocess.CompletedProcess(cmd,0)
    monkeypatch.setattr(ov.subprocess,'run',run)
    assert ov.sync_public(project)['status']=='import_command_succeeded'
    assert len(calls)==1
    (project/'.kicad-scene/AUTHORING.md').write_text('modified')
    with pytest.raises(ValueError,match='modified framework'):
        ov.sync_public(project)
    assert len(calls)==1


def test_exact_legacy_generated_body_migrates_without_losing_custom_rules(project):
    path=project/'AGENTS.md'
    legacy=(ROOT/'src/kicad_scene/data/project-agents-legacy.md').read_text()
    compact=(ROOT/'src/kicad_scene/data/project-agents.md').read_text()
    path.write_text(path.read_text().replace(compact,legacy)+'\nCustom rule: maintain 50 mm outline.\n')
    assert 'capabilities --format json' in path.read_text()
    workspace_context.attach_instructions(project,refresh=True)
    assert legacy not in path.read_text()
    assert compact in path.read_text()
    assert 'Custom rule: maintain 50 mm outline.' in path.read_text()


def test_managed_fill_does_not_publish_on_guard_failure(project, monkeypatch, capsys):
    from test_zone_fill import zone_board
    source = zone_board(project/'source')
    raw = json.loads(source.read_text())
    for part in raw['parts']:
        part['fixed'] = False
    source.write_text(json.dumps(raw))
    output = source.with_name('filled.json')
    original = source.read_bytes()
    calls = []
    def reject(root, before, after):
        calls.append(after)
        raise ValueError('test approval rejected')
    monkeypatch.setattr(wm, 'fill_guard', reject)
    assert main(['fill', str(source), '-o', str(output)]) == 2
    assert 'test approval rejected' in capsys.readouterr().err
    assert calls and calls[0]['regions'][0]['fill_status'] == 'generated'
    assert not list(output.parent.glob('filled*'))
    assert source.read_bytes() == original


def test_managed_fill_publishes_verified_evidence(project, monkeypatch):
    from test_zone_fill import zone_board
    from kicad_scene.routing.fanout_audit import existing_plan
    source = zone_board(project/'source')
    raw = json.loads(source.read_text())
    for part in raw['parts']:
        part['fixed'] = False
    source.write_text(json.dumps(raw))
    output = source.with_name('filled.json')
    # The stage/placement guard is tested independently. Exercise the actual
    # serializer and evidence transaction with a synthetic approved plan.
    monkeypatch.setattr(wm, 'fill_guard', lambda root, before, after: existing_plan(after))
    assert main(['fill', str(source), '-o', str(output)]) == 0
    assert json.loads(output.read_text())['regions'][0]['fill_status'] == 'generated'
    report = json.loads(output.with_suffix('.fill-report.json').read_text())
    assert report['workflow_guard_verified']
    assert json.loads(output.with_suffix('.fanout.json').read_text())['status'] == 'pass'
    assert main(['fill', str(source), '-o', str(output)]) == 2
