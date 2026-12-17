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


def test_atomic_group_uses_physical_connectivity_and_keeps_default(tmp_path):
    import copy
    board, policy, mapping, old, extra, selected, control = _setup(tmp_path)
    baseline = copy.deepcopy(board)
    experiment = _experiment()
    protected = f'(net N2 {old} {extra})'
    complete = session(tmp_path, mapping, protected + selected)
    _, report = experiment.import_scoped_echo(
        board, policy, mapping, control, complete, required_connected_nets=["data"])
    assert report["required_connected_nets"] == ["data"]
    dangling = selected.replace("2090000 -3030000", "2040000 -3030000")
    partial = session(tmp_path, mapping, protected + dangling)
    # A session can contain a record for the member without connecting it.
    with pytest.raises(ValueError, match="incomplete required routing group: open data"):
        experiment.import_scoped_echo(
            board, policy, mapping, control, partial, required_connected_nets=["data"])
    candidate, report = experiment.import_scoped_echo(board, policy, mapping, control, partial)
    assert report["delta_items"] == 1
    assert "required_connected_nets" not in report
    assert len(candidate["tracks"]) == 2
    assert board == baseline


@pytest.mark.parametrize("required", ["data", [], ["data", "data"], ["locked"], ["absent"]])
def test_atomic_group_rejects_invalid_scope(tmp_path, required):
    board, policy, mapping, old, extra, selected, control = _setup(tmp_path)
    routed = session(tmp_path, mapping, f'(net N2 {old} {extra}) ' + selected)
    with pytest.raises(ValueError, match="required connected nets"):
        _experiment().import_scoped_echo(
            board, policy, mapping, control, routed, required_connected_nets=required)


@pytest.mark.parametrize("case", ["closed", "open", "mutated"])
def test_staged_group_requires_preclosed_protected_siblings(tmp_path, case):
    board, _, policy = fixture()
    policy["protected_nets"] = ["other"]
    pads = [
        {**p, "id": p["part"] + ":other", "pin": "B", "net": "other",
         "at": [p["at"][0], 304], "shape": {"kind": "rect",
         "bounds": [p["at"][0] - .3, 303.7, p["at"][0] + .3, 304.3]}}
        for p in board["pads"]
    ]
    board["pads"].extend(pads)
    scope = ["data", "other"]
    old = ""
    if case != "open":
        board["tracks"].append(dict(id="fixed", net="other", layer="F.Cu",
                                    width_mm=.2, a=[201, 304], b=[209, 304]))
        old = "(wire (path F.Cu 2000 2010000 -3040000 2090000 -3040000))"
    # The exporter already refuses an open protected net. Deliberately use
    # an unprotected export for that invalid caller input to test the import gate.
    export_policy = {**policy, "protected_nets": []} if case == "open" else policy
    _, mapping = export_design(board, export_policy)
    source = f"(net N1 {old})"
    control = tmp_path / "control.ses"
    session(tmp_path, mapping, source).replace(control)
    if case == "mutated":
        source = source[:-1] + " (wire (path F.Cu 2000 2040000 -3040000 2040000 -3050000)))"
    routed = session(tmp_path, mapping, source +
                     "(net N0 (wire (path F.Cu 2000 2010000 -3030000 2090000 -3030000)))")
    experiment = _experiment()
    if case == "closed":
        candidate, report = experiment.import_scoped_echo(
            board, policy, mapping, control, routed, required_connected_nets=scope)
        assert candidate["tracks"][:1] == board["tracks"]
        assert report["required_connected_nets"] == scope
        assert report["delta_items"] == 1
    else:
        message = "required protected nets must be connected in the input" if case == "open" else "unmatched protected"
        with pytest.raises(ValueError, match=message):
            experiment.import_scoped_echo(
                board, policy, mapping, control, routed, required_connected_nets=scope)
