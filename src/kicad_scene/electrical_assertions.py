"""Executable M1 topology assertions against the independent native netlist.

These checks establish topology and explicit component values, not circuit
behavior. Ambiguous identities and unsupported input fail closed as unknown.
"""
from __future__ import annotations

from collections import Counter
from decimal import Decimal, InvalidOperation
from hashlib import sha256
import json
from pathlib import Path
import re

from . import netlist

SCHEMA = 'kicad-scene-electrical-assertions/1'
REPORT = 'kicad-scene-electrical-assertion-report/1'


class Unknown(ValueError):
    pass


def _fingerprint(value):
    return sha256(json.dumps(value, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _number(value, quantity):
    # Explicit SI quantity prevents interpreting e.g. capacitor 100n as ohms.
    suffixes = {'resistance_ohm': {'R': 1, 'r': 1, 'k': 1000, 'K': 1000, 'M': 1000000, 'G': 1000000000},
                'capacitance_f': {'p': '1e-12', 'n': '1e-9', 'u': '1e-6', 'µ': '1e-6', 'μ': '1e-6', 'm': '1e-3', 'F': 1}}
    units = suffixes[quantity]
    text = str(value).strip().replace('Ω', '').replace('ohm', '')
    if quantity == 'capacitance_f' and text.endswith('F') and len(text) > 1:
        text = text[:-1]
    normal = re.fullmatch(r'(\d+(?:\.\d+)?)([A-Za-zµμ]?)', text)
    embedded = re.fullmatch(r'(\d+)([A-Za-zµμ])(\d+)', text)
    if normal:
        n, prefix = normal.groups()
    elif embedded:
        a, prefix, b = embedded.groups(); n = a + '.' + b
    else:
        raise Unknown(f'unsupported component value {value!r}')
    if prefix and prefix not in units:
        raise Unknown(f'unsupported component value {value!r}')
    return Decimal(n) * Decimal(str(units.get(prefix, 1)))


class Circuit:
    def __init__(self, graph):
        self.graph = graph
        self.by_id = {c['id']: c for c in graph['components']}
        self.members = {}
        for n in graph['nets']:
            for p in n['pins']:
                self.members.setdefault((p['component'], p['pin']), []).append(n)

    def components(self, ref):
        if not isinstance(ref, dict) or not isinstance(ref.get('ref'), str) or not ref['ref']:
            raise ValueError('component selector requires ref')
        return [c for c in self.by_id.values() if c['reference'] == ref['ref'] and
                ('sheet' not in ref or c['sheet'] == ref['sheet']) and
                ('unit' not in ref or c['unit'] == ref['unit'])]

    def pin(self, ref):
        if 'pin' not in ref:
            raise ValueError('pin selector requires pin')
        hits = [(c, p) for c in self.components(ref) for p in c['pins'] if p['number'] == str(ref['pin'])]
        if len(hits) != 1:
            raise Unknown(f'pin selector resolves to {len(hits)} physical pins: {ref}')
        c, p = hits[0]
        nets = self.members.get((c['id'], p['number']), [])
        if len(nets) > 1:
            raise Unknown(f'pin maps to multiple nets: {ref}')
        return {'component': c['id'], 'ref': c['reference'], 'sheet': c['sheet'], 'unit': c['unit'],
                'pin': p['number'], 'uuid': p['uuid'], 'no_connect': p['no_connect'],
                'net': nets[0]['name'] if nets else None, 'net_id': nets[0]['id'] if nets else None}

    def named_net(self, selector):
        if isinstance(selector, str):
            selector = {'name': selector}
        if not isinstance(selector, dict) or not isinstance(selector.get('name'), str) or not selector['name']:
            raise ValueError('net selector requires name')
        name = selector['name']; scope = selector.get('sheet')
        matches = [n for n in self.graph['nets'] if (
            (scope is None and n['name'] == name) or any(a['name'] == name and
                (scope is None or a['sheet'] == scope) for a in n['aliases']))]
        if len(matches) != 1:
            raise Unknown(f'net {selector} resolves to {len(matches)} nodes')
        return matches[0]

    def two_terminal(self, selector):
        hits = self.components(selector)
        if len(hits) != 1 or len(hits[0]['pins']) != 2 or len({p['number'] for p in hits[0]['pins']}) != 2:
            raise Unknown('component must resolve to one exact two-terminal instance')
        c = hits[0]
        pins = [self.pin({'ref': c['reference'], 'sheet': c['sheet'], 'unit': c['unit'], 'pin': p['number']}) for p in c['pins']]
        return c, pins

    def check(self, check):
        kind = check['type']
        if kind in ('pin_on_net', 'pin_connected', 'no_connect'):
            p = self.pin(check['pin']); evidence = {'pin': p}
            if kind == 'no_connect':
                # A native no-connect flag is not a license to wire that pin.
                n = next((n for n in self.graph['nets'] if n['id'] == p['net_id']), None)
                ok = p['no_connect'] and (n is None or (n['unnamed'] and len(n['pins']) == 1 and not n['aliases']))
            elif kind == 'pin_connected':
                n = next((n for n in self.graph['nets'] if n['id'] == p['net_id']), None)
                ok = not p['no_connect'] and n is not None and (len(n['pins']) > 1 or bool(n['aliases']))
            else:
                n = self.named_net(check['net']); evidence['expected_net'] = n['id']; ok = not p['no_connect'] and p['net_id'] == n['id']
            return ok, evidence
        if kind in ('same_node', 'separate_nodes'):
            a, b = self.pin(check['a']), self.pin(check['b'])
            if not a['net_id'] or not b['net_id'] or a['no_connect'] or b['no_connect']:
                raise Unknown('both endpoints must resolve to connected nodes')
            return (a['net_id'] == b['net_id']) == (kind == 'same_node'), {'a': a, 'b': b}
        if kind in ('component_between', 'pull_to_net', 'decoupled_to_net'):
            c, pins = self.two_terminal(check['component'])
            a, b = self.named_net(check['a']), self.named_net(check['b'])
            evidence = {'component': c['id'], 'lib_id': c['lib_id'], 'value': c['value'], 'pins': pins, 'expected_nodes': [a['id'], b['id']]}
            ok = (a['id'] != b['id'] and not any(p['no_connect'] for p in pins) and
                  {p['net_id'] for p in pins} == {a['id'], b['id']} and not c['dnp'])
            if kind != 'component_between':
                # Only known stock resistor/capacitor families are classified;
                # custom symbols can use explicit component_between assertions.
                pattern = r'(?:^|:)R(?:_Small)?$' if kind == 'pull_to_net' else r'(?:^|:)C(?:_Small|_Polarized|_Polarized_Small)?$'
                if not re.search(pattern, c['lib_id']):
                    raise Unknown(f'unclassified passive symbol {c["lib_id"]}')
            quantity = 'resistance_ohm' if kind == 'pull_to_net' else 'capacitance_f' if kind == 'decoupled_to_net' else None
            if quantity and quantity in check:
                expected = Decimal(str(check[quantity])); tolerance = Decimal(str(check.get('relative_tolerance', 0)))
                if not expected.is_finite() or expected <= 0 or not tolerance.is_finite() or not 0 <= tolerance < 1:
                    raise ValueError('invalid expected value or tolerance')
                actual = _number(c['value'], quantity); evidence[quantity] = str(actual)
                ok = ok and abs(actual - expected) <= expected * tolerance
            return ok, evidence
        raise ValueError(f'unsupported assertion type {kind!r}')


def validate_specification(specification):
    if not isinstance(specification, dict) or specification.get('schema') != SCHEMA or not isinstance(specification.get('intent_revision'), str) or not specification['intent_revision']:
        raise ValueError('versioned assertion specification with intent_revision required')
    checks = specification.get('assertions')
    if not isinstance(checks, list) or not checks:
        raise ValueError('nonempty assertions required')
    ids = [c.get('id') for c in checks if isinstance(c, dict)]
    if len(ids) != len(checks) or any(not isinstance(i, str) or not i for i in ids) or len(set(ids)) != len(ids):
        raise ValueError('assertions require unique nonempty IDs')
    allowed = {'pin_on_net': ('pin', 'net'), 'pin_connected': ('pin',), 'no_connect': ('pin',),
               'same_node': ('a', 'b'), 'separate_nodes': ('a', 'b'),
               'component_between': ('component', 'a', 'b'), 'pull_to_net': ('component', 'a', 'b'),
               'decoupled_to_net': ('component', 'a', 'b')}
    for check in checks:
        kind = check.get('type')
        if not isinstance(kind, str) or kind not in allowed or not all(k in check for k in allowed[kind]):
            raise ValueError(f"malformed/unsupported assertion {check['id']}")
    return checks


def evaluate(graph, specification):
    checks = validate_specification(specification)
    circuit = Circuit(graph); results = []
    for check in checks:
        try:
            ok, evidence = circuit.check(check)
            status = 'pass' if ok else 'fail'
            if graph.get('unsupported'):
                status = 'unknown'; evidence['unsupported'] = graph['unsupported']
            results.append({'id': check['id'], 'type': check['type'], 'status': status, 'evidence': evidence})
        except Unknown as exc:
            results.append({'id': check['id'], 'type': check['type'], 'status': 'unknown', 'reason': str(exc)})
        except (KeyError, TypeError, InvalidOperation) as exc:
            raise ValueError(f'malformed assertion {check["id"]}: {exc}') from exc
    summary = Counter(r['status'] for r in results)
    return {'schema': REPORT, 'intent_revision': specification['intent_revision'], 'assertions_sha256': _fingerprint(specification),
            'netlist_sha256': _fingerprint(graph), 'evidence_basis': 'standalone native schematic netlist; topology only',
            'summary': {k: summary[k] for k in ('pass', 'fail', 'unknown')}, 'results': results}


def cmd(args):
    try:
        graph = netlist.build(args.input)
        report = evaluate(graph, json.loads(Path(args.assertions).read_text(encoding='utf-8')))
    except OSError as exc:
        raise ValueError(str(exc)) from exc
    text = json.dumps(report, indent=2) if args.format == 'json' else '\n'.join([
        f"Electrical assertions: {report['summary']}",
        *(f"{r['status'].upper()} {r['id']} ({r['type']})" + (f": {r['reason']}" if 'reason' in r else '') for r in report['results'])])
    if args.output:
        Path(args.output).write_text(text + '\n', encoding='utf-8')
    else:
        print(text)
    return 1 if report['summary']['fail'] else 3 if report['summary']['unknown'] else 0


def add_parsers(sub):
    p = sub.add_parser('electrical-assertions', help='verify approved topology assertions against the native schematic')
    p.add_argument('input'); p.add_argument('--assertions', required=True); p.add_argument('--format', choices=('text', 'json'), default='text'); p.add_argument('-o', '--output'); p.set_defaults(func=cmd)
