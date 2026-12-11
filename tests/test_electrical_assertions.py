import json

from kicad_scene import netlist
from kicad_scene.electrical_assertions import SCHEMA, evaluate
from kicad_scene.cli import main
from test_erc_connectivity import lib, pin, label, symbol, make, nc


def fixture(tmp_path):
    resistor = lib('Device:R', [pin('passive', '1'), pin('passive', '2', 5)])
    cap = lib('Device:C', [pin('passive', '1'), pin('passive', '2', 5)])
    body = symbol('Device:R', 'R1', 0, pins=('1', '2'), value='4k7') + label('RESET', 0, uid='reset') + label('+3V3', 5, uid='pwr')
    body += symbol('Device:C', 'C1', 20, pins=('1', '2'), value='100n') + label('+3V3', 20, uid='pwr2') + label('GND', 25, uid='gnd')
    body += symbol('P', 'J1', 30) + nc(30, 0, 'nc1')
    return make(tmp_path, body, [resistor, cap, lib('P', [pin('passive', '1')])])


def spec():
    return {'schema': SCHEMA, 'intent_revision': 'M1-approved', 'assertions': [
        {'id': 'pull', 'type': 'pull_to_net', 'component': {'ref': 'R1'}, 'a': 'RESET', 'b': '+3V3', 'resistance_ohm': 4700},
        {'id': 'decap', 'type': 'decoupled_to_net', 'component': {'ref': 'C1'}, 'a': '+3V3', 'b': 'GND', 'capacitance_f': 1e-7},
        {'id': 'same', 'type': 'same_node', 'a': {'ref': 'R1', 'pin': '2'}, 'b': {'ref': 'C1', 'pin': '1'}},
        {'id': 'pin', 'type': 'pin_on_net', 'pin': {'ref': 'R1', 'pin': '1'}, 'net': 'RESET'},
        {'id': 'nc', 'type': 'no_connect', 'pin': {'ref': 'J1', 'pin': '1'}},
    ]}


def test_electrical_assertions_topology_value_and_independent_netlist(tmp_path):
    path = fixture(tmp_path)
    graph = netlist.build(path)
    result = evaluate(graph, spec())
    assert result['summary'] == {'pass': 5, 'fail': 0, 'unknown': 0}, result
    assert result == evaluate(graph, spec())
    broken = path.read_text().replace('"4k7"', '"47k"').replace('(label "RESET"', '(label "GND"')
    path.write_text(broken)
    result = evaluate(netlist.build(path), spec())
    assert result['summary']['unknown'] == 2  # required RESET node absent
    assert result['summary']['pass'] == 3
    path.write_text(broken.replace('(label "GND" (at 0 0', '(label "RESET" (at 0 0'))
    assert evaluate(netlist.build(path), spec())['summary']['fail'] == 1


def test_assertion_cli_status_and_unknown(tmp_path, capsys):
    path = fixture(tmp_path); plan = spec(); checks = tmp_path / 'assertions.json'
    checks.write_text(json.dumps(plan))
    assert main(['electrical-assertions', str(path), '--assertions', str(checks), '--format', 'json']) == 0
    assert json.loads(capsys.readouterr().out)['summary']['pass'] == 5
    plan['assertions'][0]['component']['ref'] = 'R99'; checks.write_text(json.dumps(plan))
    assert main(['electrical-assertions', str(path), '--assertions', str(checks)]) == 3
    graph = netlist.build(path); graph['unsupported'].append('unsupported test input')
    assert evaluate(graph, spec())['summary']['unknown'] == 5


def test_repeated_reference_requires_exact_scope(tmp_path):
    graph = netlist.build(fixture(tmp_path)); c = dict(graph['components'][0]); c['id'] += ':other'; c['sheet'] += '/other'; graph['components'].append(c)
    plan = {'schema': SCHEMA, 'intent_revision': 'm1', 'assertions': [{'id': 'x', 'type': 'pin_connected', 'pin': {'ref': c['reference'], 'pin': '1'}}]}
    assert evaluate(graph, plan)['summary']['unknown'] == 1


def test_full_audit_checks_assertions_and_freshness(tmp_path):
    from kicad_scene import schematic_audit
    from test_schematic_audit import pair_fixture, reference_fixture
    root = pair_fixture(tmp_path / 'source'); refs = reference_fixture(root, tmp_path / 'docs/schematic-references.json')
    assertions = refs.with_name('electrical-assertions.json')
    check = {'schema': SCHEMA, 'intent_revision': 'approved', 'assertions': [{'id': 'parallel', 'type': 'same_node', 'a': {'ref': 'R1', 'pin': '1'}, 'b': {'ref': 'R2', 'pin': '1'}}]}
    assertions.write_text(json.dumps(check))
    report = schematic_audit.audit(root, refs)
    assert report['status'] == 'pass', report['findings']
    assert report['electrical_assertions']['summary']['pass'] == 1
    check['assertions'][0]['type'] = 'separate_nodes'; assertions.write_text(json.dumps(check))
    assert 'assertions_sha256' in schematic_audit.freshness(root, refs, report)['changed']
    report = schematic_audit.audit(root, refs)
    assert report['status'] == 'fail'
    assert any(f['code'] == 'ELECTRICAL_ASSERTION_FAILED' for f in report['findings'])
