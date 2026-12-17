"""Safety regressions for the external-autorouter lab experiment."""
import importlib.util
from pathlib import Path

import pytest

from test_freerouting import fixture, session
from kicad_scene.routing.freerouting import export_design, import_session


def _experiment():
    root = Path(__file__).resolve().parents[1]
    path = root/'experiments/external-autorouter/scoped_echo.py'
    spec=importlib.util.spec_from_file_location('scoped_echo', path)
    result=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


def _setup(tmp_path):
    board, _, policy = fixture()
    locked='locked'
    board['nets'].append(locked)
    policy['nets'][locked]=dict(policy['nets']['data'])
    policy['protected_nets']=[locked]
    board['tracks'].append(dict(net=locked, id='fixed', layer='F.Cu',
                                width_mm=.2,a=[201,304],b=[202,304]))
    _, mapping=export_design(board,policy)
    retained='(wire (path F.Cu 2000 2010000 -3040000 2020000 -3040000))'
    echo_extra='(wire (path F.Cu 2000 2020000 -3040000 2030000 -3040000))'
    protected=f'(net N2 {retained} {echo_extra})'
    selected='(net N0 (wire (path F.Cu 2000 2010000 -3030000 2090000 -3030000)))'
    control=tmp_path/'control.ses'
    session(tmp_path,mapping,protected).replace(control)
    return board,policy,mapping,retained,echo_extra,selected,control


def test_experiment_discards_only_echoed_non_source_items_and_keeps_original(tmp_path):
    board,policy,mapping,old,extra,selected,control=_setup(tmp_path)
    routed=session(tmp_path,mapping,f'(net N2 {old} {extra}) '+selected)
    with pytest.raises(ValueError,match='modified a protected net'):
        import_session(board,policy,mapping,routed)
    b,r=_experiment().import_scoped_echo(board,policy,mapping,control,routed)
    assert r=={'echo_items':2,'routed_items':3,'delta_items':1}
    assert b['tracks'][:1]==board['tracks']
    assert len(b['tracks'])==2 and b['tracks'][-1]['net']=='data'
    assert not b['vias'] and len(board['tracks'])==1


@pytest.mark.parametrize('alteration,error',[
    ('foreign','unmatched protected'),('removed','omitted or changed'),
    ('duplicate','duplicated'),('same-missing','omitted existing copper'),
])
def test_experiment_never_hides_unexplained_or_missing_copper(tmp_path,alteration,error):
    board,p,m,old,extra,selected,control=_setup(tmp_path)
    if alteration=='same-missing':
        session(tmp_path,m,f'(net N2 {extra})').replace(control)
        contents=f'(net N2 {extra})'
    elif alteration=='removed':
        contents=f'(net N2 {extra})'
    elif alteration=='duplicate':
        contents=f'(net N2 {old} {extra} {extra})'
    else:
        contents=f'(net N2 {old} {extra} (wire (path F.Cu 2000 2030000 -3040000 2040000 -3040000)))'
    trial=session(tmp_path,m,contents+' '+selected)
    with pytest.raises(ValueError,match=error):
        _experiment().import_scoped_echo(board,p,m,control,trial)
