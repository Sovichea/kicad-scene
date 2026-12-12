import copy
import json
import pytest

from kicad_scene.native_corrections import capture_native_corrections, replay_native_corrections, write_replayed_files, read_native_files
from test_hierarchy_plan import compose


def test_exact_native_correction_replay(tmp_path):
    p,_,_=compose(tmp_path)
    before=p.native_files();after=before.copy()
    after['left.kicad_sch']=after['left.kicad_sch'].replace('(at 50.8 48.26 90)','(at 50.8 46.99 90)',1).replace('\n','\r\n')
    assert before!=after
    args=dict(root='fixture.kicad_sch',project='fixture',intent_revision=p.intent_revision)
    record=capture_native_corrections(before,after,**args)
    assert any('node' in chunk for sheet in record['sheets'].values() for chunk in sheet['chunks'])
    record=json.loads(json.dumps(record))
    assert replay_native_corrections(before,record,intent_revision=p.intent_revision)==after
    root=write_replayed_files(tmp_path/'replayed',before,record,intent_revision=p.intent_revision)
    assert read_native_files(root.parent)==after
    with pytest.raises(FileExistsError):write_replayed_files(root.parent,before,record,intent_revision=p.intent_revision)
    stale=before.copy();stale['left.kicad_sch']+='\n'
    with pytest.raises(ValueError,match='stale compose baseline'):replay_native_corrections(stale,record,intent_revision=p.intent_revision)
    with pytest.raises(ValueError,match='stale native correction'):replay_native_corrections(before,record,intent_revision='different')
    broken=copy.deepcopy(record);broken['sheets']['left.kicad_sch']['chunks'][0]={'text':'wrong'}
    with pytest.raises(ValueError,match='hash mismatch'):replay_native_corrections(before,broken,intent_revision=p.intent_revision)


@pytest.mark.parametrize('defect',['value','net','library','marker','missing','root_wire'])
def test_native_corrections_reject_functional_changes(tmp_path,defect):
    p,_,_=compose(tmp_path);before=p.native_files();after=before.copy()
    if defect=='value':after['left.kicad_sch']=after['left.kicad_sch'].replace('"Value" "100R"','"Value" "10k"')
    elif defect=='net':after['left.kicad_sch']=after['left.kicad_sch'].replace('(hierarchical_label "FROM"','(hierarchical_label "OTHER"')
    elif defect=='library':after['left.kicad_sch']=after['left.kicad_sch'].replace('(pin passive line','(pin output line',1)
    elif defect=='marker':after['left.kicad_sch']=after['left.kicad_sch'].replace('(no_connect ','(text ',1)
    elif defect=='missing':del after['right.kicad_sch']
    else:after['fixture.kicad_sch']=after['fixture.kicad_sch'].replace('(wire ','(text ',1)
    assert before!=after
    with pytest.raises(ValueError):capture_native_corrections(before,after,root='fixture.kicad_sch',project='fixture',intent_revision=p.intent_revision)
