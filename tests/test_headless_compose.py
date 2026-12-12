"""The compiler must not invent any placement or wire geometry."""
import pytest
from kicad_scene.headless_backend import BackendError, scoped_commands
from kicad_scene.headless_compose import sheet_commands
from test_schematic_plan_python import options, compose


def test_compile_exact_reviewed_plan(tmp_path):
    p=compose(options(tmp_path)); before=p.snapshot()
    commands=sheet_commands(p,'sheets'); assert p.snapshot()==before
    assert commands[0]['params']['path']=='sheets'
    parts=commands[1]['params']['components']
    for row in parts:
        pose=p.placements[row['reference'],row['unit']]
        assert [row['position']['x'],row['position']['y']]==pose['at']
        assert row['rotation']==pose['angle']
    wires=[c['params'] for c in commands if c['command']=='add_schematic_wire']
    assert [w['waypoints'] for w in wires]==[[list(a),list(b)] for a,b in sorted(p._edges()[0])]
    assert all(w['snapToPins'] is False for w in wires)
    assert len([c for c in commands if c['command']=='add_no_connect'])==2
    assert len(scoped_commands(commands,tmp_path))==len(commands)


@pytest.mark.parametrize('kind',['incomplete','custom_title','metadata','format'])
def test_compile_rejects_unsupported(tmp_path,kind):
    p=compose(options(tmp_path))
    if kind=='incomplete':p.placements.pop(('R2',1))
    elif kind=='custom_title':p.title='custom title'
    elif kind=='metadata':p.parts['R1',1]['datasheet']='test.pdf'
    else:p.placements['R1',1]['fields']['Reference']['size']=1.0
    with pytest.raises(BackendError):sheet_commands(p)
