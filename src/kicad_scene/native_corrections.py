"""Exact, hash-bound replay of reviewed native schematic corrections.

Reconcile geometry-only native edits with deterministic Python compose inputs.
Do not regenerate random backend UUIDs or substitute a native file snapshot for
M1 intent. The caller supplies a reviewed, deterministic baseline, its intent
revision and the original project name. Native review/audit/ERC remain separate.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from . import connectivity, sexpr
from .pcb_export import _direct_children

SCHEMA = 'kicad-scene-python-native-corrections/1'


def _hash(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def _check_files(files, root):
    if not isinstance(files, dict) or root not in files or not files:
        raise ValueError('missing schematic root')
    trees = {}
    for name, text in files.items():
        if (not isinstance(name, str) or Path(name).name != name or '\\' in name
                or ':' in name or not name.endswith('.kicad_sch') or not isinstance(text, str)):
            raise ValueError('only explicit flat native schematic files supported')
        tree = sexpr.parse(text)
        if sexpr.tag(tree) != 'kicad_sch':
            raise ValueError('not a native schematic: '+name)
        trees[name] = tree
    visited = set()
    def visit(name, ancestors):
        if name in ancestors or name not in trees:
            raise ValueError('missing or recursive native child: '+name)
        visited.add(name)
        for child in sexpr.child_all(trees[name], 'sheet'):
            visit(connectivity.prop(child, 'Sheetfile'), (*ancestors, name))
    visit(root, ())
    if visited != trees.keys():
        raise ValueError('native hierarchy inventory differs from reachable sheets')
    return trees


def _ordered(rows):
    return sorted(rows, key=lambda row: json.dumps(row, sort_keys=True, ensure_ascii=False))


def _electrical(files, root, project):
    trees = _check_files(files, root)
    base = Path('/__kicad_scene_corrections__')
    def read(path):
        p = Path(path).resolve()
        if p.parent != base or p.name not in trees:
            raise ValueError('sheet outside native correction inventory')
        return trees[p.name]
    result = connectivity.Resolver(base/root, project, read_tree=read).run()
    if result.unsupported or result.variable_issues or result.bus_alias_conflicts:
        raise ValueError('incomplete native electrical evidence; cannot replay corrections')
    # Scope, reference, unit and physical pin identity, not the position or UUID
    # of a drawn wire. Retain label/alias association, net classes and NCs.
    def pin(p):
        return [p.sheet,p.reference,p.unit,p.number,p.name,p.type,p.hidden,p.power,p.on_board,list(p.stacked_numbers)]
    symbols = _ordered([s.sheet,s.reference,s.unit,s.lib_id,s.value,s.footprint,s.on_board,s.dnp,s.in_bom,s.power_mode,
                        s.properties,list(s.all_pin_numbers),list(s.jumper_groups)] for s in result.symbols)
    nets = []
    for n in result.all_nets:
        if not n.pins and (n.wires or n.labels or n.no_connects):
            # This scoped replay expects a valid reviewed native baseline, not
            # a repair of broken electrical geometry.
            raise ValueError('floating native island; reconcile electrical composition first')
        nets.append(dict(pins=_ordered(pin(p) for p in n.pins),
                         labels=_ordered([t.sheet,t.kind,t.name,t.shape,t.child_sheet,t.bus] for t in n.labels),
                         aliases=_ordered([a.sheet,a.kind,a.name,a.implicit] for a in n.aliases),
                         netclasses=sorted(n.netclasses),no_connects=len(n.no_connects)))
    # Embedded symbol definitions, hierarchy instances, and non-visual native
    # attributes must not silently change during a geometry correction.
    libraries = {name: _ordered(sexpr.child_all(sexpr.child(t,'lib_symbols'),'symbol')) for name,t in trees.items()}
    instances = {name: _ordered([sexpr.value(s,'uuid'),connectivity.prop(s,'Sheetfile'),connectivity.prop(s,'Sheetname'),
                                sexpr.child(s,'instances'),_ordered([p[1:3] for p in sexpr.child_all(s,'pin')])]
                               for s in sexpr.child_all(t,'sheet')) for name,t in trees.items()}
    native_attributes = {name: _ordered([connectivity.prop(s,'Reference'),sexpr.value(s,'unit','1'),
                                       _ordered([x for x in s[1:] if isinstance(x,list) and sexpr.tag(x) not in
                                                 ('at','mirror','property','pin','fields_autoplaced')])]
                                       for s in sexpr.child_all(t,'symbol')) for name,t in trees.items()}
    return dict(symbols=symbols,nets=_ordered(nets),libraries=libraries,instances=instances,
                native_attributes=native_attributes,sheets=result.sheets,root_scope=result.root_scope)


def _chunks(text):
    # Retain whitespace, exact native node text, and UTF-8 content, including
    # unknown graphical properties. Unchanged nodes can be referenced by hash.
    pos = 0
    for a,b in _direct_children(text,text.index('(')):
        if a>pos: yield False,text[pos:a]
        yield True,text[a:b]
        pos=b
    if pos<len(text): yield False,text[pos:]


def capture_native_corrections(baseline, finalized, *, root, project, intent_revision):
    if not isinstance(intent_revision,str) or not intent_revision or not isinstance(project,str) or not project:
        raise ValueError('approved intent and project identity required')
    if baseline.keys()!=finalized.keys():
        raise ValueError('native hierarchy inventory changed; reconcile composition first')
    if _electrical(baseline,root,project)!=_electrical(finalized,root,project):
        raise ValueError('native correction changes electrical intent or symbol definitions')
    sheets={}
    for name,old in sorted(baseline.items()):
        new=finalized[name]
        known={_hash(text) for node,text in _chunks(old) if node}
        chunks=[{'node':_hash(text)} if node and _hash(text) in known else {'text':text} for node,text in _chunks(new)]
        sheets[name]=dict(baseline=_hash(old),finalized=_hash(new),chunks=chunks)
    record=dict(schema=SCHEMA,root=root,project=project,intent_revision=intent_revision,sheets=sheets)
    if replay_native_corrections(baseline,record,intent_revision=intent_revision)!=finalized:
        raise ValueError('native correction replay differs from finalized files')
    return record


def replay_native_corrections(baseline, record, *, intent_revision):
    if (record.get('schema')!=SCHEMA or record.get('intent_revision')!=intent_revision
            or not isinstance(record.get('sheets'),dict) or baseline.keys()!=record['sheets'].keys()):
        raise ValueError('invalid or stale native correction record')
    root,project=record['root'],record['project']
    before=_electrical(baseline,root,project)
    result={}
    for name,old in baseline.items():
        sheet=record['sheets'][name]
        if _hash(old)!=sheet['baseline']:
            raise ValueError('stale compose baseline: '+name)
        known={_hash(text):text for node,text in _chunks(old) if node}
        parts=[]
        for chunk in sheet['chunks']:
            if set(chunk)=={'text'} and isinstance(chunk['text'],str):
                parts.append(chunk['text'])
            elif set(chunk)=={'node'} and isinstance(chunk['node'],str) and chunk['node'] in known:
                parts.append(known[chunk['node']])
            else:
                raise ValueError('invalid native correction chunk: '+name)
        new=''.join(parts)
        if _hash(new)!=sheet['finalized']:
            raise ValueError('native correction replay hash mismatch: '+name)
        result[name]=new
    if _electrical(result,root,project)!=before:
        raise ValueError('native correction changes electrical intent or symbol definitions')
    return result


def read_native_files(directory):
    """Read flat schematic source bytes without universal-newline conversion."""
    directory=Path(directory)
    files={}
    for path in sorted(directory.glob('*.kicad_sch')):
        if path.is_symlink() or not path.is_file():
            raise ValueError('invalid native source entry')
        files[path.name]=path.read_bytes().decode('utf-8')
    return files


def write_replayed_files(destination, baseline, record, *, intent_revision):
    """Never overwrite authoritative native source or write invalid replay."""
    result=replay_native_corrections(baseline,record,intent_revision=intent_revision)
    dest=Path(destination)
    dest.mkdir(parents=True,exist_ok=False)
    for name,text in result.items():
        (dest/name).write_bytes(text.encode('utf-8'))
    return dest/record['root']
