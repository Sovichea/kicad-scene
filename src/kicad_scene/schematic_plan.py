"""Python schematic planning on the native geometry and connectivity model.

Positions are millimetres in native sheet coordinates. Electrical points are
on the 1.27 mm grid. A draft builds an in-memory native-shaped tree, not a
file, and runs the same loader and geometry rules as the native auditor.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
import re
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from . import connectivity, sch, sexpr
from .schematic_audit import geometry_findings

GRID = 1.27
SCHEMA = 'kicad-scene-python-plan/1'


class PlanError(ValueError):
    pass


class _Quoted(str):
    pass


def _q(value):
    return _Quoted(str(value))


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False,
                                     separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def _xy(value, step=GRID):
    if len(value) != 2 or any(isinstance(x, bool) or not isinstance(x, (int, float))
                              or not math.isfinite(x) for x in value):
        raise PlanError('expected a finite coordinate pair in mm')
    if any(abs(x / step - round(x / step)) > 1e-6 for x in value):
        raise PlanError(f'point {value} is not on the {step} mm grid')
    return [round(round(x / step) * step, 6) for x in value]


def _add(a, b):
    return [round(x + y, 6) for x, y in zip(a, b)]


def _sub(a, b):
    return [round(x - y, 6) for x, y in zip(a, b)]


def _fmt(value):
    return f'{value:.6f}'.rstrip('0').rstrip('.') or '0'


def _node_point(tag, at, angle=None):
    return [tag, *map(_fmt, at), *([] if angle is None else [str(angle)])]


def _effects(size=1.27, justify=(), hidden=False):
    result = ['effects', ['font', ['size', _fmt(size), _fmt(size)]]]
    if justify:
        result.append(['justify', *justify])
    if hidden:
        result.append(['hide', 'yes'])
    return result


def _dump(node):
    if isinstance(node, list):
        return '(' + ' '.join(map(_dump, node)) + ')'
    if isinstance(node, _Quoted):
        return json.dumps(str(node), ensure_ascii=False)
    return str(node)


def _pin_id(ref, unit, number):
    return ref, int(unit), str(number)


class SchematicPlan:
    """A persistent, deterministic plan for a single sheet of approved parts.

    ``parts`` records: ref, unit (default 1), lib_id, value, footprint,
    pins (physical number -> approved net or None). ``definitions`` maps
    lib_id to the resolved exact native symbol definition (not a placeholder).
    """

    def __init__(self, parts, definitions, *, intent_revision, catalog_revision,
                 name='main', title=None, paper='A4', ports=(), project=None):
        if not intent_revision or not catalog_revision:
            raise PlanError('pinned intent and catalog revisions required')
        if not re.fullmatch(r'[A-Za-z0-9_-]+', name):
            raise PlanError('invalid sheet name')
        if paper not in ('A4', 'A3', 'A2'):
            raise PlanError('supported planning paper: A4, A3, A2')
        self.name, self.title, self.paper = name, title or name, paper
        self.project = project or name
        self.intent_revision, self.catalog_revision = intent_revision, catalog_revision
        self.ports = tuple(sorted(set(ports)))
        self.parts = {}
        for part in copy.deepcopy(parts):
            part.setdefault('unit', 1)
            part.setdefault('footprint', '')
            part.setdefault('value', '')
            key = (part['ref'], part['unit'])
            if key in self.parts or not isinstance(part['pins'], dict):
                raise PlanError('duplicate unit or invalid pin map')
            if any(not isinstance(n, str) or not n or (net is not None and
                   (not isinstance(net, str) or not net)) for n, net in part['pins'].items()):
                raise PlanError('invalid physical pin/net identity')
            self.parts[key] = part
        self.definitions = dict(definitions)
        self.library = {}
        for key, text in self.definitions.items():
            node = sexpr.parse(text)
            if node[:2] != ['symbol', key] or sexpr.has(node, 'extends'):
                raise PlanError(f'unresolved or mismatched symbol definition {key}')
            self.library[key] = node
        for part in self.parts.values():
            if part['lib_id'] not in self.library:
                raise PlanError(f'missing definition {part["lib_id"]}')
        for part in self.parts.values():
            pseudo = part["ref"].startswith(("#PWR", "#FLG"))
            is_power = sexpr.child(self.library[part["lib_id"]], "power") is not None
            if pseudo != is_power or (pseudo and part["footprint"]):
                raise PlanError("power symbols/flags require approved #PWR/#FLG identity and no footprint")
        self.placements = {}
        self.wires, self.labels, self.markers, self.frames, self.notes = [], [], [], [], []
        self.junctions, self.directives = [], []
        self._virtual_path = Path('/__kicad_scene_plan__') / (name + '.kicad_sch')
        self._root_id = self._uuid('root')

    def _uuid(self, *keys):
        return str(uuid5(NAMESPACE_URL, json.dumps([self.project, self.name,
                    self.intent_revision, *keys], ensure_ascii=False, separators=(',', ':'))))

    def _options(self):
        return dict(parts=list(self.parts.values()), definitions=self.definitions,
                    intent_revision=self.intent_revision, catalog_revision=self.catalog_revision,
                    name=self.name, title=self.title, paper=self.paper, ports=self.ports,
                    project=self.project)

    def _pose_pins(self, part, at, angle, mirror, style):
        if angle not in (0, 90, 180, 270) or mirror not in (None, 'x', 'y') or not isinstance(style, int) or style < 1:
            raise PlanError('invalid cardinal native pose')
        resolver = connectivity.Resolver(self._virtual_path, self.project)
        defs, _, _ = resolver.pin_definitions(self.library[part['lib_id']], part['unit'], style)
        pins = {}
        for node in defs:
            number = str(sexpr.value(node, 'number', ''))
            if number in pins or number not in part['pins']:
                raise PlanError(f'unsupported stacked or unmapped pin {part["ref"]}.{number}')
            x, y, direction = sexpr.floats(node, 'at')
            endpoint = _xy(connectivity.symbol_point((x, y), at, angle, mirror))
            a = math.radians(direction)
            body = connectivity.symbol_point((x + math.cos(a), y + math.sin(a)), at, angle, mirror)
            outward = [round(endpoint[i] - body[i]) for i in range(2)]
            pins[number] = {'at': endpoint, 'outward': outward, 'net': part['pins'][number],
                            'hidden': sexpr.flag(node, 'hide'), 'length_mm': float(sexpr.value(node, 'length', 0))}
        if resolver.unsupported or set(pins) != set(part['pins']):
            raise PlanError(f'pin coverage mismatch for {part["ref"]}')
        return pins

    def place(self, ref, at, *, angle=0, unit=1, mirror=None, style=1):
        key = (ref, unit)
        if key in self.placements or key not in self.parts:
            raise PlanError(f'duplicate or unknown approved unit {key}')
        at = _xy(at)
        self._pose_pins(self.parts[key], at, angle, mirror, style)
        self.placements[key] = {'at': at, 'angle': angle, 'mirror': mirror, 'style': style, 'fields': {}}
        return self

    def place_power(self, ref, at, *, angle=0):
        """Place an approved, exact catalog power symbol or flag, not a label."""
        key = (ref, 1)
        part = self.parts.get(key)
        if not part or not ref.startswith(("#PWR", "#FLG")):
            raise PlanError("power symbol must be present in the approved parts")
        resolver = connectivity.Resolver(self._virtual_path, self.project)
        definitions, _, _ = resolver.pin_definitions(self.library[part["lib_id"]], 1, 1)
        if len(definitions) != 1 or len(part["pins"]) != 1:
            raise PlanError("power symbol must have one explicitly mapped pin")
        typ = definitions[0][1]
        net = next(iter(part["pins"].values()))
        if not net or (ref.startswith("#PWR") and (typ != "power_in" or part["value"] != net)) or (
                ref.startswith("#FLG") and typ != "power_out"):
            raise PlanError("power symbol value or flag pin does not match approved intent")
        return self.place(ref, at, angle=angle)

    def _required_fields(self, key):
        return ("Value",) if key[0].startswith(("#PWR", "#FLG")) else ("Reference", "Value")

    def pin(self, ref, number, unit=1):
        key = (ref, unit)
        pose = self.placements[key]
        return self._pose_pins(self.parts[key], pose['at'], pose['angle'], pose['mirror'], pose['style'])[str(number)]

    def align_pins(self, anchor, target, *, direction, gap=2*GRID, angle=0, mirror=None, style=1):
        a = self.pin(*anchor)
        ref, number, *units = target
        unit = units[0] if units else 1
        if direction not in ('left', 'right', 'up', 'down') or gap < 0:
            raise PlanError('invalid alignment direction/gap')
        _xy((gap, 0))
        d = {'left': (-1, 0), 'right': (1, 0), 'up': (0, -1), 'down': (0, 1)}[direction]
        b = self._pose_pins(self.parts[ref, unit], [0, 0], angle, mirror, style)[str(number)]
        if a['hidden'] or b['hidden']:
            raise PlanError('cannot align hidden pins')
        return self.place(ref, _sub(_add(a['at'], [d[0]*gap, d[1]*gap]), b['at']),
                          angle=angle, unit=unit, mirror=mirror, style=style)

    def place_facing(self, anchor, target, *, gap=2*GRID, angles=(0, 90, 180, 270), mirror=None, style=1):
        a = self.pin(*anchor)
        ref, number, *units = target
        unit = units[0] if units else 1
        if gap <= 0:
            raise PlanError('facing gap must be positive')
        _xy((gap, 0))
        for angle in angles:
            b = self._pose_pins(self.parts[ref, unit], [0, 0], angle, mirror, style)[str(number)]
            if (a['hidden'] or b['hidden'] or not a['length_mm'] or not b['length_mm'] or
                    a['net'] is None or a['net'] != b['net'] or a['outward'] != [-v for v in b['outward']]):
                continue
            at = _sub(_add(a['at'], [v*gap for v in a['outward']]), b['at'])
            return self.place(ref, at, angle=angle, unit=unit, mirror=mirror, style=style)
        raise PlanError('no matching facing pin pose')

    def place_relative(self, ref, anchor, *, offset, angle=0, unit=1, anchor_unit=1, mirror=None, style=1):
        return self.place(ref, _add(self.placements[anchor, anchor_unit]['at'], _xy(offset)),
                          angle=angle, unit=unit, mirror=mirror, style=style)

    def field(self, ref, name, at, *, unit=1, anchor='middle', size=1.27):
        if name not in ('Reference', 'Value') or anchor not in ('start', 'middle', 'end') or size <= 0 or not math.isfinite(size):
            raise PlanError('invalid field')
        self.placements[ref, unit]['fields'][name] = {'at': _xy(at, GRID/4), 'anchor': anchor, 'size': size}
        return self

    def wire(self, net, *points):
        if not isinstance(net, str) or not net or len(points) < 2:
            raise PlanError('invalid wire')
        points = [_xy(p) for p in points]
        new = []
        for a, b in zip(points, points[1:]):
            if a == b:
                continue
            if a[0] != b[0] and a[1] != b[1]:
                raise PlanError('only orthogonal planning wires are supported')
            new.append({'net': net, 'a': a, 'b': b})
        self.wires.extend(new)
        return self

    def connect(self, a, b):
        a, b = self.pin(*a), self.pin(*b)
        if a['net'] is None or a['net'] != b['net'] or a['at'] == b['at']:
            raise PlanError('expected distinct matching connected pins')
        return self.wire(a['net'], a['at'], b['at'])

    def label(self, net, at, *, side='R', kind='local', direction='bidirectional'):
        if not net or side not in ('L', 'R') or kind not in ('local', 'global', 'port'):
            raise PlanError('invalid label')
        if kind == 'port' and (net not in self.ports or direction not in ('input', 'output', 'bidirectional', 'tri_state', 'passive')):
            raise PlanError('undeclared or invalid hierarchical port')
        self.labels.append(dict(net=net, at=_xy(at), side=side, kind=kind, direction=direction))
        return self

    def net_class(self, net, class_name, at, *, text_at, angle=90):
        """Explicit native round net-class directive and reviewed field anchor."""
        if (not isinstance(net,str) or not net or not isinstance(class_name,str) or not class_name.strip()
                or angle not in (0,90,180,270)):
            raise PlanError("invalid net class directive")
        row = dict(net=net, class_name=class_name, at=_xy(at),
                   text_at=_xy(text_at, GRID/4), angle=angle)
        if any(d["at"] == row["at"] and d["class_name"] == class_name for d in self.directives):
            raise PlanError("duplicate net class directive")
        self.directives.append(row)
        return self

    def no_connect(self, ref, number, unit=1):
        p = self.pin(ref, number, unit)
        key = list(_pin_id(ref, unit, number))
        if p['net'] is not None or key in self.markers:
            raise PlanError('no-connect must identify a unique approved unused pin')
        self.markers.append(key)
        return self

    def block(self, title, a, b):
        a, b = _xy(a), _xy(b)
        if not title or any(x >= y for x, y in zip(a, b)) or any(f['title'] == title for f in self.frames):
            raise PlanError('invalid or duplicate block')
        self.frames.append(dict(title=title, a=a, b=b))
        return self

    def note(self, text, at, *, size=1.27, anchor='start'):
        if not text or size <= 0 or not math.isfinite(size) or anchor not in ('start', 'middle', 'end') or '\n' in text:
            raise PlanError('invalid single-line note')
        self.notes.append(dict(text=text, at=_xy(at, GRID/4), size=size, anchor=anchor))
        return self

    def junction(self, net, at):
        self.junctions.append(dict(net=net, at=_xy(at)))
        return self

    def _edges(self):
        # The native writer splits at actual terminals and T-junctions. Bare
        # interior crossings are not joined. Wrong-net contacts are detected by
        # the independent resolver, not silently made separate by net strings.
        sites = {tuple(w[k]) for w in self.wires for k in ('a', 'b')}
        sites.update(tuple(t['at']) for t in self.labels + self.junctions + self.directives)
        for key in self.placements:
            sites.update(tuple(self.pin(key[0], n, key[1])['at']) for n in self.parts[key]['pins'])
        edges = {}
        for w in self.wires:
            a, b = map(tuple, (w['a'], w['b']))
            pts = sorted(p for p in sites if connectivity.on_segment(p, a, b))
            for x, y in zip(pts, pts[1:]):
                key = (x, y)
                if key in edges and edges[key] != w['net']:
                    raise PlanError('different nets share a wire segment')
                edges[key] = w['net']
        arms = {}
        for (a, b), net in edges.items():
            arms.setdefault(a, set()).add((b, net))
            arms.setdefault(b, set()).add((a, net))
        junctions = {p for p, v in arms.items() if len(v) >= 3 and len({n for _, n in v}) == 1}
        junctions.update(tuple(j['at']) for j in self.junctions)
        return edges, sorted(junctions)

    def _tree(self, *, instance_scope=None):
        tree = ['kicad_sch', ['version', '20260306'], ['generator', _q('kicad_scene_python')],
                ['generator_version', _q('0.2')], ['uuid', _q(self._root_id)], ['paper', _q(self.paper)],
                ['title_block', ['title', _q(self.title)]],
                ['lib_symbols', *(self.library[k] for k in sorted({self.parts[k]['lib_id'] for k in self.placements}))]]
        def uid(*keys):
            return ['uuid', _q(self._uuid(*keys))]
        def prop(name, value, p, f=None, hidden=False):
            f = f or {'at': p['at'], 'anchor': 'middle', 'size': 1.27}
            just = {'start': ('left',), 'middle': (), 'end': ('right',)}[f['anchor']]
            return ['property', _q(name), _q(value), _node_point('at', f['at'], 90 if p['angle'] % 180 else 0),
                    *([['hide', 'yes']] if hidden else []), _effects(f['size'], just)]
        for key in sorted(self.placements):
            p, part = self.placements[key], self.parts[key]
            ref, unit = key
            n = ['symbol', ['lib_id', _q(part['lib_id'])], _node_point('at', p['at'], p['angle']), ['unit', str(unit)]]
            if p['style'] != 1:
                n.append(['body_style', str(p['style'])])
            if p['mirror']:
                n.append(['mirror', p['mirror']])
            pseudo = ref.startswith(("#PWR", "#FLG"))
            n.extend([['in_bom', 'no' if pseudo else 'yes'], ['on_board', 'no' if pseudo else 'yes'],
                      ['dnp', 'no'], uid('symbol', *key)])
            for name, value in [('Reference', ref), ('Value', part['value'])]:
                n.append(prop(name, value, p, p['fields'].get(name),
                              hidden=name not in p['fields'] or (pseudo and name == "Reference")))
            for name in ('Footprint', 'Datasheet'):
                n.append(prop(name, part.get(name.lower(), ''), p, hidden=True))
            n.extend(['pin', _q(number), uid('pin', *key, number)] for number in sorted(part['pins']))
            n.append(['instances', ['project', _q(self.project), ['path', _q(instance_scope or '/' + self._root_id), ['reference', _q(ref)], ['unit', str(unit)]]]])
            tree.append(n)
        edges, joints = self._edges()
        for a, b in sorted(edges):
            tree.append(['wire', ['pts', _node_point('xy', a), _node_point('xy', b)], ['stroke', ['width', '0'], ['type', 'default']], uid('wire', a, b)])
        for p in joints:
            tree.append(['junction', _node_point('at', p), ['diameter', '0'], ['color', '0', '0', '0', '0'], uid('junction', p)])
        for ref, unit, number in self.markers:
            tree.append(['no_connect', _node_point('at', self.pin(ref, number, unit)['at']), uid('nc', ref, unit, number)])
        for i, t in enumerate(self.labels):
            left = t['side'] == 'L'
            if t['kind'] == 'local':
                n = ['label', _q(t['net']), _node_point('at', t['at'], 0), _effects(1, ('right' if left else 'left', 'bottom'))]
            else:
                tag = 'hierarchical_label' if t['kind'] == 'port' else 'global_label'
                n = [tag, _q(t['net']), ['shape', t['direction'] if t['kind'] == 'port' else 'passive'],
                     _node_point('at', t['at'], 0 if left else 180), _effects(1, ('right' if left else 'left',))]
            n.append(uid('label', i)); tree.append(n)
        for i, d in enumerate(self.directives):
            tree.append(["directive_label", _q(""), ["shape","round"],
                         _node_point("at",d["at"],d["angle"]), ["length",_fmt(GRID)],
                         uid("netclass",i), ["property",_q("Net Class"),_q(d["class_name"]),
                         _node_point("at",d["text_at"],0),_effects(1.27,("left",))]])
        for i, f in enumerate(self.frames):
            tree.append(['rectangle', _node_point('start', f['a']), _node_point('end', f['b']), ['stroke', ['width', '.15'], ['type', 'dash']], ['fill', ['type', 'none']], uid('frame', i)])
            tree.append(['text', _q(f['title']), _node_point('at', _add(f['a'], [2*GRID, 2*GRID]), 0), _effects(1.5, ('left',)), uid('frame_title', i)])
        for i, n in enumerate(self.notes):
            just = {'start': ('left',), 'middle': (), 'end': ('right',)}[n['anchor']]
            tree.append(['text', _q(n['text']), _node_point('at', n['at'], 0), _effects(n['size'], just), uid('note', i)])
        tree.append(['embedded_fonts', 'no'])
        return tree

    def _reader(self, tree):
        def read(path):
            if Path(path).resolve() != self._virtual_path.resolve():
                raise ValueError('unresolved virtual child sheet')
            return tree
        return read

    def scene(self):
        return sch.SchematicLoader(self._virtual_path, read_tree=self._reader(self._tree())).load()

    def _electrical(self, tree):
        resolved = connectivity.Resolver(self._virtual_path, self.project, read_tree=self._reader(tree)).run()
        errors = list(resolved.unsupported)
        expected = {_pin_id(ref, unit, n): net for (ref, unit), p in self.parts.items() for n, net in p['pins'].items() if (ref, unit) in self.placements}
        seen, groups = set(), {}
        expected_classes = {}
        for d in self.directives:
            expected_classes.setdefault(d["net"], set()).add(d["class_name"])
        actual_classes = {}
        edges, _ = self._edges()
        wire_nets = {self._uuid('wire', a, b): n for (a,b), n in edges.items()}
        for net in resolved.all_nets:
            keys = [_pin_id(p.reference, p.unit, p.number) for p in net.pins]
            seen.update(keys)
            names = {expected.get(k) for k in keys}
            if len(names) == 1 and None not in names:
                name = next(iter(names))
                actual_classes.setdefault(name,set()).update(net.netclasses)
            if any(k not in expected for k in keys):
                errors.append(f'unexpected native pin: {keys}')
            if not keys and (net.wires or net.labels or net.no_connects):
                errors.append(f'floating wire/label island {net.name}')
            wire_intent = {wire_nets.get(w.uuid) for w in net.wires}
            if wire_intent and (wire_intent != names or None in wire_intent):
                errors.append(f'wire intent mismatch: {keys} on {sorted(str(n) for n in wire_intent)}')
            if len(names) > 1:
                errors.append(f'short: {keys} resolve to distinct intended nets')
            for pin, k in zip(net.pins, keys):
                intended = expected.get(k)
                if intended is None:
                    # KiCad catalog definitions may represent package NC pads with
                    # a hidden, intrinsic no_connect pin (e.g. AP2112K pin 4).
                    # It is isolated by KiCad and has no visible pin to mark.
                    marker_count = 0 if pin.hidden and pin.type == 'no_connect' else 1
                    if len(keys) != 1 or len(net.no_connects) != marker_count or net.wires or net.labels:
                        errors.append(f'invalid no-connect: {k}')
                else:
                    if net.no_connects or (len(keys) == 1 and not net.labels):
                        errors.append(f'unconnected or marked pin: {k}')
                    if net.driver_names and net.driver_names != [intended]:
                        errors.append(f'wrong net name for {k}: {net.driver_names}')
                    groups.setdefault(intended, set()).add(net.root)
        if seen != set(expected):
            errors.append('native pin inventory mismatch')
        for n, roots in groups.items():
            if len(roots) != 1:
                errors.append(f'fragmented intended net {n}')
        for name in set(expected_classes) | set(actual_classes):
            if expected_classes.get(name,set()) != actual_classes.get(name,set()):
                errors.append(f"net class intent mismatch: {name}")
        for p in self.ports:
            if not any(t['net'] == p and t['kind'] == 'port' for t in self.labels):
                errors.append(f'missing port {p}')
        return errors

    def _inspect_drafting(self):
        scene = self.scene()
        findings, warnings = [], []
        def add(code, sheet, message, **kw):
            findings.append(dict(code=code, sheet=sheet, message=message, **kw))
        geometry_findings(scene, self._virtual_path, [], add, warnings)
        return scene, findings, warnings

    def inspect_geometry(self):
        scene, findings, warnings = self._inspect_drafting()
        missing = [list(k) for k in self.parts if k not in self.placements]
        fields = [[*k, n] for k, p in self.placements.items() for n in self._required_fields(k) if n not in p['fields']]
        errors = self._electrical(self._tree())
        return {'planning_only': True, 'findings': findings, 'clearance_warnings': warnings,
                'loader_errors': scene.errors, 'unplaced': missing, 'missing_fields': fields,
                'electrical_errors': errors, 'status': 'review' if findings or scene.errors or missing or fields or errors else 'clear'}

    def auto_fields(self, ref, *, unit=1, report=False):
        """Fill absent Ref/Value fields using candidates checked by the Python audit.

        Never replace explicit fields, resize text, or waive a finding. Return
        unresolved names so the agent can refine the local arrangement. With
        report=True, also return attempts and rejection counts by finding code.
        """
        from collections import Counter
        from .font import layout_text
        key = (ref, unit)
        pose = self.placements[key]
        attempts = {}
        symbol = next(i for i in self.scene().items if i.uid == self._uuid('symbol', *key))
        b = symbol.box
        step = GRID / 4
        snap = lambda a: [round(round(v/step)*step, 6) for v in a]
        for name in self._required_fields(key):
            if name in pose['fields']:
                continue
            text = ref if name == 'Reference' else self.parts[key]['value']
            ink = layout_text(text, (0,0), 1.27).box
            x, y = b.center
            sites = []
            if name == 'Value' and pose['angle'] % 180 and re.search(r'(?:^|:)R(?:_Small)?$',self.parts[key]['lib_id']):
                sites.append((x,y))
            rings = [
                [(x,b.y0-d), (x,b.y1+d), (b.x0-ink.x1-d,y), (b.x1-ink.x0+d,y)]
                for d in (GRID, 2*GRID, 3*GRID)
            ]
            sites.extend(point for ring in rings for point in ring)
            # Keep the existing centered candidates first. If an aligned
            # wire or field occupies the centerline, try bounded offsets
            # along each edge rather than making the text smaller.
            for shift in (GRID, 2*GRID):
                for ring in rings:
                    for i, (cx, cy) in enumerate(ring):
                        for sign in (-1, 1):
                            sites.append((cx + sign*shift*(i < 2),
                                          cy + sign*shift*(i >= 2)))
            def signatures():
                # Field placement changes no electrical objects. The guarded
                # export still reruns the complete electrical resolver.
                _, findings, _ = self._inspect_drafting()
                return Counter((f['code'], tuple(sorted(f.get('items', ())))) for f in findings)
            before = signatures()
            tried = 0
            rejected = Counter()
            for site in sites:
                self.field(ref,name,snap(site),unit=unit)
                if report:
                    tried += 1
                new = signatures() - before
                if not new:
                    break
                if report:
                    rejected.update({code for code, _ in new})
                del pose['fields'][name]
            if report:
                attempts[name] = {'candidates_checked': tried, 'rejected_by_code': dict(sorted(rejected.items()))}
        unresolved = [n for n in self._required_fields(key) if n not in pose['fields']]
        if not report:
            return unresolved
        return {'ref': ref, 'unit': unit, 'unresolved': unresolved, 'attempts': attempts,
                'next_action': 'Reflow the cited local geometry or place the field explicitly, then rerun the audit.' if unresolved else None}

    def move(self, ref, *, dx=0, dy=0, angle=None, unit=1):
        """Atomic connected move/rotate of a clear, complete local circuit.

        Single-arm pins only. Preserve stationary anchors and reject any new
        geometry or electrical finding using the same Python auditor.
        """
        if self.inspect_geometry()['status'] != 'clear':
            raise PlanError('connected move requires a clear complete local plan')
        key=(ref,unit); old=self.placements[key]
        candidate=self.from_snapshot(self.snapshot(), **self._options())
        new=candidate.placements[key]
        new['at']=_add(old['at'],_xy((dx,dy)))
        new['angle']=old['angle'] if angle is None else angle
        old_pins={n:self.pin(ref,n,unit) for n in self.parts[key]['pins']}
        new_pins={n:candidate.pin(ref,n,unit) for n in old_pins}
        mapping={tuple(p['at']): (p,new_pins[n]) for n,p in old_pins.items()}
        stationary={tuple(self.pin(r,n,u)['at']):self.pin(r,n,u) for r,u in self.placements if (r,u)!=key for n in self.parts[r,u]['pins']}
        if len(mapping)!=len(old_pins) or set(mapping)&set(stationary):
            raise PlanError('shared pin anchor requires explicit geometry refinement')
        if any(tuple(j['at']) in mapping for j in self.junctions + self.directives):
            raise PlanError('shared junction or net-class anchor requires explicit refinement')
        edges,_=self._edges(); affected={}
        for at,(p,q) in mapping.items():
            arms=[e for e in edges if at in e]
            if p['net'] is not None and len(arms)!=1:
                raise PlanError('connected move requires a single wire arm per connected pin')
            for e in arms:
                if e in affected: raise PlanError('wire joins two moved pins')
                affected[e]=(p,q)
        candidate.wires=[]
        for edge,net in edges.items():
            if edge not in affected:
                candidate.wire(net,*edge);continue
            p,q=affected[edge]; at=q['at']; out=q['outward']
            far=list(edge[1] if edge[0]==tuple(p['at']) else edge[0])
            if at==far: raise PlanError('move collapses wire onto stationary anchor')
            d=_sub(far,at)
            if sum(a*b for a,b in zip(d,out))>0 and (d[0]==0 or d[1]==0) and d[0]*out[1]==d[1]*out[0]:
                candidate.wire(net,at,far);continue
            stub=_add(at,[v*GRID for v in out])
            fixed=stationary.get(tuple(far)); end=_add(far,[v*GRID for v in fixed['outward']]) if fixed else far
            elbow=[end[0],stub[1]] if out[0] else [stub[0],end[1]]
            candidate.wire(net,at,stub,elbow,end,far)
        for t in candidate.labels:
            if tuple(t['at']) in mapping:
                t['at']=mapping[tuple(t['at'])][1]['at'][:]
        for f in new['fields'].values():
            f['at']=_add(f['at'],[dx,dy])
        report=candidate.inspect_geometry()
        if report['status']!='clear':
            raise PlanError(f'connected move rejected: {report}')
        self._adopt(candidate)
        return self

    def rotate(self, ref, angle, *, unit=1):
        return self.move(ref,angle=angle,unit=unit)

    def bounds(self):
        boxes = [i.box for i in self.scene().items if not i.hidden]
        if not boxes:
            return None
        return [min(b.x0 for b in boxes), min(b.y0 for b in boxes), max(b.x1 for b in boxes), max(b.y1 for b in boxes)]

    def render_svg(self, path=None, *, crop=True):
        from .viewer import _schematic_svg
        svg = _schematic_svg(self.scene().docs[0])
        if crop:
            b = self.bounds()
            if b:
                x, y, w, h = b[0]-2, b[1]-2, b[2]-b[0]+4, b[3]-b[1]+4
                svg = re.sub(r'viewBox="[^"]+"', f'viewBox="{x:.3f} {y:.3f} {w:.3f} {h:.3f}"', svg, count=1)
        if path is not None:
            Path(path).write_text(svg, encoding='utf-8')
        return svg

    def snapshot(self):
        return copy.deepcopy({'schema': SCHEMA, 'units': 'mm', 'name': self.name, 'title': self.title,
                'paper': self.paper, 'project': self.project, 'ports': list(self.ports),
                'intent_revision': self.intent_revision, 'catalog_revision': self.catalog_revision,
                'part_digests': {f'{r}:{u}': _digest([p, self.definitions[p['lib_id']]]) for (r,u),p in self.parts.items()},
                'placements': [dict(ref=r, unit=u, **p) for (r,u),p in sorted(self.placements.items())],
                'wires': self.wires, 'labels': self.labels, 'markers': self.markers, 'frames': self.frames,
                'notes': self.notes, 'junctions': self.junctions,
                **({"directives":self.directives} if self.directives else {})})

    @classmethod
    def from_snapshot(cls, record, **options):
        plan = cls(**options)
        expected = plan.snapshot()
        for k in ('schema', 'units', 'name', 'title', 'paper', 'project', 'ports', 'intent_revision', 'catalog_revision', 'part_digests'):
            if expected[k] != record.get(k):
                raise PlanError(f'stale/incompatible plan {k}')
        plan._append(record, [0, 0])
        return plan

    def _append(self, record, offset):
        for p in record['placements']:
            self.place(p['ref'], _add(p['at'], offset), unit=p['unit'], angle=p['angle'], mirror=p['mirror'], style=p['style'])
            for name, f in p['fields'].items():
                self.field(p['ref'], name, _add(f['at'], offset), unit=p['unit'], anchor=f['anchor'], size=f['size'])
        for w in record['wires']:
            self.wire(w['net'], _add(w['a'], offset), _add(w['b'], offset))
        for t in record['labels']:
            self.label(t['net'], _add(t['at'], offset), side=t['side'], kind=t['kind'], direction=t['direction'])
        for r,u,n in record['markers']:
            self.no_connect(r,n,u)
        for f in record['frames']:
            self.block(f['title'], _add(f['a'], offset), _add(f['b'], offset))
        for n in record['notes']:
            self.note(n['text'], _add(n['at'], offset), size=n['size'], anchor=n['anchor'])
        for j in record['junctions']:
            self.junction(j['net'], _add(j['at'], offset))
        for d in record.get("directives", []):
            self.net_class(d["net"],d["class_name"],_add(d["at"],offset),
                           text_at=_add(d["text_at"],offset),angle=d["angle"])

    def append_block(self, record, *, offset=(0,0)):
        base = self.snapshot()
        for key in ('schema', 'units', 'intent_revision', 'catalog_revision'):
            if record.get(key) != base[key]:
                raise PlanError(f'incompatible block {key}')
        digests = record['part_digests']
        if any(base['part_digests'].get(k) != v for k,v in digests.items()) or any(f'{p["ref"]}:{p["unit"]}' not in digests for p in record['placements']):
            raise PlanError('block approved part identity mismatch')
        candidate = self.from_snapshot(base, **self._options())
        candidate._append(record, _xy(offset))
        self._adopt(candidate)
        return self

    def _adopt(self, candidate):
        for k in ('placements', 'wires', 'labels', 'markers', 'frames', 'notes', 'junctions', 'directives'):
            setattr(self, k, getattr(candidate, k))

    def save(self, path):
        Path(path).write_text(json.dumps(self.snapshot(), ensure_ascii=False, indent=2) + '\n', encoding='utf-8')

    def export_native(self, path):
        report = self.inspect_geometry()
        if report['status'] != 'clear':
            raise PlanError(f'plan not clear: {report}')
        raw = self._serialize(self._tree())
        with Path(path).open('x', encoding='utf-8', newline='\n') as f:
            f.write(raw)
        return report

    def _serialize(self, tree):
        # Exact resolved definitions are preserved byte-for-byte, rather than
        # losing native quoting through the read-only parser.
        text = ['(kicad_sch']
        for n in tree[1:]:
            if n[0] == 'lib_symbols':
                text.append('(lib_symbols ' + '\n'.join(self.definitions[x[1]] for x in n[1:]) + ')')
            else:
                text.append(_dump(n))
        text.append(')')
        raw = '\n'.join(text) + '\n'
        # Compare native parsed semantics before creating any file.
        if sexpr.parse(raw) != tree:
            raise PlanError('serialized tree differs from reviewed geometry')
        return raw
