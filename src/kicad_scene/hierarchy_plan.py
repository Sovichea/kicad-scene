"""Explicit reviewed root hierarchy, using the existing native scene and resolver.

No automatic schematic design, native editor or second validation engine.
The same persistent geometry produces a planning SVG, deterministic native
sheets, or (for the qualified subset) headless backend commands.
"""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
import json
from pathlib import Path
import re
from uuid import uuid5, NAMESPACE_URL

from . import connectivity, sch, sexpr
from .schematic_audit import geometry_findings
from .schematic_plan import (SchematicPlan, PlanError, GRID, _xy, _add, _q,
                             _dump, _node_point, _effects, _digest)

SCHEMA = 'kicad-scene-python-hierarchy/1'


class HierarchyPlan:
    """One explicit root with distinct child files; coordinates are in mm.

    Child ``ports`` maps each local port to ``net``, ``side`` (L/R), and
    ``offset`` (vertical distance from sheet top in mm). Directions come
    from the child plan. A net name shared by two *local* child circuits does
    not connect them: only explicitly mapped ports or real global aliases do.
    """

    def __init__(self, project, *, intent_revision, catalog_revision, title=None, paper='A4'):
        if not isinstance(project, str) or not re.fullmatch(r'[A-Za-z0-9_-]+', project):
            raise PlanError('invalid project name')
        if not intent_revision or not catalog_revision or paper not in ('A4', 'A3', 'A2'):
            raise PlanError('pinned revisions and supported paper required')
        self.project, self.title, self.paper = project, title or project, paper
        self.intent_revision, self.catalog_revision = intent_revision, catalog_revision
        self.children = {}
        self.wires, self.labels, self.junctions, self.notes = [], [], [], []
        self.root = Path('/__kicad_scene_hierarchy__') / (project+'.kicad_sch')
        self.root_id = self._uuid('root')

    def _uuid(self, *keys):
        return str(uuid5(NAMESPACE_URL, json.dumps([SCHEMA, self.project, self.intent_revision, *keys], separators=(',', ':'), ensure_ascii=False)))

    def add_sheet(self, plan, *, at, size, ports):
        if not isinstance(plan, SchematicPlan) or plan.name in self.children or plan.name == self.project:
            raise PlanError('child sheets must be distinct native files')
        if (plan.project, plan.intent_revision, plan.catalog_revision) != (self.project, self.intent_revision, self.catalog_revision):
            raise PlanError('child project or approved revision mismatch')
        if plan.inspect_geometry()['status'] != 'clear':
            raise PlanError(f'child plan is not clear: {plan.name}')
        if not plan.placements:
            raise PlanError('empty child plan')
        at, size = _xy(at), _xy(size)
        if min(size) <= 0 or set(ports) != set(plan.ports):
            raise PlanError('invalid sheet size or incomplete port mapping')
        if any(set(plan.parts) & set(c['plan'].parts) for c in self.children.values()):
            raise PlanError('duplicate physical reference/unit across children')
        if any(c['plan'].title == plan.title for c in self.children.values()) or plan.title == self.project:
            raise PlanError('distinct root and child display names required')
        pins = {}
        sites = set()
        for name, mapping in sorted(ports.items()):
            if set(mapping) != {'net', 'side', 'offset'}:
                raise PlanError('explicit port net, side and offset required')
            net, side = mapping['net'], mapping['side']
            offset = _xy((0, mapping['offset']))[1]
            directions = {t['direction'] for t in plan.labels if t['kind']=='port' and t['net']==name}
            if (not isinstance(net, str) or not net or side not in ('L','R') or
                    not 0 < offset < size[1] or len(directions)!=1 or (side,offset) in sites):
                raise PlanError(f'invalid or ambiguous root port {plan.name}.{name}')
            sites.add((side,offset))
            pins[name] = dict(net=net, side=side, offset=offset, direction=directions.pop(),
                              at=_add(at,[size[0] if side=='R' else 0,offset]))
        # Retain the reviewed child state, not a live mutable placement object.
        child = SchematicPlan.from_snapshot(plan.snapshot(), **plan._options())
        self.children[plan.name] = dict(plan=child,at=at,size=size,ports=pins)
        return self

    def pin(self, sheet, name):
        return copy.deepcopy(self.children[sheet]['ports'][name])

    def wire(self, net, *points):
        if not isinstance(net,str) or not net or len(points)<2:
            raise PlanError('invalid root wire')
        points = [_xy(p) for p in points]
        segments = []
        for a,b in zip(points,points[1:]):
            if a==b: continue
            if a[0]!=b[0] and a[1]!=b[1]:
                raise PlanError('root wires must be orthogonal')
            segments.append(dict(net=net,a=a,b=b))
        self.wires.extend(segments)
        return self

    def connect(self, a, b):
        a,b = self.pin(*a), self.pin(*b)
        if a['net']!=b['net'] or a['at']==b['at']:
            raise PlanError('root connection requires distinct matching ports')
        return self.wire(a['net'],a['at'],b['at'])

    def label(self, net, at, *, side='R'):
        if not isinstance(net,str) or not net or side not in ('L','R'):
            raise PlanError('invalid root label')
        self.labels.append(dict(net=net,at=_xy(at),side=side))
        return self

    def junction(self, net, at):
        if not isinstance(net,str) or not net:
            raise PlanError('invalid root junction')
        self.junctions.append(dict(net=net,at=_xy(at)))
        return self

    def note(self, text, at, *, size=1.27, anchor='start'):
        if not isinstance(text,str) or not text or '\n' in text or anchor not in ('start','middle','end'):
            raise PlanError('invalid root note')
        import math
        if not math.isfinite(size) or size<=0: raise PlanError('invalid note size')
        self.notes.append(dict(text=text,at=_xy(at,GRID/4),size=size,anchor=anchor))
        return self

    def _edges(self):
        # Split at actual endpoints and terminals, not at bare interior crossings.
        points={connectivity.point(*w[k]) for w in self.wires for k in ('a','b')}
        points.update(connectivity.point(*p['at']) for c in self.children.values() for p in c['ports'].values())
        points.update(connectivity.point(*p['at']) for p in self.labels+self.junctions)
        edges={}
        for w in self.wires:
            a,b=(connectivity.point(*w[k]) for k in ('a','b'))
            sites=sorted(p for p in points if connectivity.on_segment(p,a,b))
            for x,y in zip(sites,sites[1:]):
                edge=(x,y)
                if edge in edges and edges[edge]!=w['net']:
                    raise PlanError('different root nets share a wire segment')
                edges[edge]=w['net']
        arms=defaultdict(list)
        for (a,b),net in edges.items():
            arms[a].append(net);arms[b].append(net)
        joints={p for p,nets in arms.items() if len(nets)>=3 and len(set(nets))==1}
        for j in self.junctions:
            p=connectivity.point(*j['at'])
            if len(arms[p])<3 or set(arms[p])!={j['net']}:
                raise PlanError('explicit root junction requires three matching wire arms')
            joints.add(p)
        mm=lambda p:tuple(v/1_000_000 for v in p)
        return {(mm(a),mm(b)):n for (a,b),n in edges.items()},sorted(map(mm,joints))

    def _trees(self):
        def uid(*keys): return ['uuid',_q(self._uuid(*keys))]
        root=['kicad_sch',['version','20260306'],['generator',_q('kicad_scene_python')],
              ['generator_version',_q('0.2')],['uuid',_q(self.root_id)],['paper',_q(self.paper)],
              ['title_block',['title',_q(self.title)]],['lib_symbols']]
        trees={self.root:root}
        for i,(name,c) in enumerate(sorted(self.children.items()),2):
            p=c['plan'];x,y=c['at'];w,h=c['size'];filename=name+'.kicad_sch'
            sheet_id=self._uuid('sheet',name)
            sheet=['sheet',_node_point('at',c['at']),_node_point('size',c['size']),
                   ['stroke',['width','0.254'],['type','default']],['fill',['color','0','0','0','0']],
                   ['uuid',_q(sheet_id)],
                   ['property',_q('Sheetname'),_q(p.title),_node_point('at',[x+2*GRID,y-GRID],0),_effects(1.27,('left','bottom'))],
                   ['property',_q('Sheetfile'),_q(filename),_node_point('at',[x+2*GRID,y+h+GRID],0),_effects(1.27,('left','top'))]]
            for port,v in sorted(c['ports'].items()):
                left=v['side']=='L'
                sheet.append(['pin',_q(port),v['direction'],_node_point('at',v['at'],180 if left else 0),
                              _effects(1.27,('left' if left else 'right',)),uid('sheetpin',name,port)])
            sheet.append(['instances',['project',_q(self.project),['path',_q('/'+self.root_id),['page',_q(str(i))]]]])
            root.append(sheet)
            trees[self.root.parent/filename]=p._tree(instance_scope='/'+self.root_id+'/'+sheet_id)
        edges,joints=self._edges()
        for a,b in sorted(edges):
            root.append(['wire',['pts',_node_point('xy',a),_node_point('xy',b)],['stroke',['width','0'],['type','default']],uid('wire',a,b)])
        for p in joints:
            root.append(['junction',_node_point('at',p),['diameter','0'],['color','0','0','0','0'],uid('junction',p)])
        for i,t in enumerate(self.labels):
            root.append(['label',_q(t['net']),_node_point('at',t['at'],0),_effects(1,('right' if t['side']=='L' else 'left','bottom')),uid('label',i)])
        for i,n in enumerate(self.notes):
            just={'start':('left',),'middle':(),'end':('right',)}[n['anchor']]
            root.append(['text',_q(n['text']),_node_point('at',n['at'],0),_effects(n['size'],just),uid('note',i)])
        root.extend([['sheet_instances',['path',_q('/'),['page',_q('1')]]],['embedded_fonts','no']])
        return trees

    def _reader(self,trees):
        return lambda path:trees[Path(path).resolve()]

    def scene(self):
        return sch.SchematicLoader(self.root,read_tree=self._reader(self._trees())).load()

    def _expected(self):
        """Intended pin partitions and scoped root interfaces, independent of root geometry."""
        expected={};port_intent={};global_names=set();root_names=set()
        for name,c in self.children.items():
            p=c['plan'];scope='/'+self.root_id+'/'+self._uuid('sheet',name)
            local=connectivity.Resolver(p._virtual_path,p.project,read_tree=p._reader(p._tree())).run()
            globals_here={a.name for n in local.all_nets for a in n.aliases if a.kind in ('global','power')}
            global_names.update(globals_here)
            for port,v in c['ports'].items():
                port_intent[scope,port]=('root',v['net']);root_names.add(v['net'])
            if set(c['ports']) & globals_here:
                raise PlanError('global signal must not also be a hierarchical port')
            for (ref,unit),part in p.parts.items():
                for pin,net in part['pins'].items():
                    key=(scope,ref,unit,pin)
                    expected[key]=(None if net is None else port_intent[scope,net] if net in c['ports'] else
                                   ('global',net) if net in globals_here else ('local',scope,net))
        if global_names & root_names:
            raise PlanError('global net also mapped as a root port')
        return expected,port_intent

    def _electrical(self,resolved):
        expected,ports=self._expected();errors=list(resolved.unsupported)
        seen=Counter();groups=defaultdict(set);seen_ports=Counter()
        root_scope='/'+self.root_id
        wires={self._uuid('wire',a,b):('root',net) for (a,b),net in self._edges()[0].items()}
        for n in resolved.all_nets:
            keys=[(p.sheet,p.reference,p.unit,p.number) for p in n.pins];seen.update(keys)
            if any(k not in expected for k in keys): errors.append(f'unexpected native pins: {keys}')
            names={expected[k] for k in keys if k in expected}
            sheet_ports=[(t.child_sheet,t.name) for t in n.labels if t.sheet==root_scope and t.kind=='sheet']
            seen_ports.update(sheet_ports)
            if any(k not in ports for k in sheet_ports): errors.append(f'unexpected root ports: {sheet_ports}')
            names.update(ports[k] for k in sheet_ports if k in ports)
            if len(names)>1: errors.append(f'short between distinct intended nets: {keys}, {sheet_ports}')
            root_wires={wires.get(w.uuid) for w in n.wires if w.sheet==root_scope}
            root_labels={('root',t.name) for t in n.labels if t.sheet==root_scope and t.kind=='local'}
            if (root_wires and root_wires!=names) or (root_labels and root_labels!=names):
                errors.append(f'root wire/label intent mismatch: {sheet_ports}')
            if sheet_ports and (not root_wires or (len(sheet_ports)<2 and not root_labels)):
                errors.append(f'root port lacks an explicit wired connection or named external stub: {sheet_ports}')
            if not keys and (n.wires or n.labels or n.no_connects): errors.append(f'floating hierarchy island: {n.name}')
            for k in keys:
                if k not in expected: continue
                intent=expected[k]
                if intent is None:
                    if len(keys)!=1 or len(n.no_connects)!=1 or n.wires or n.labels:
                        errors.append(f'invalid intentional no-connect: {k}')
                elif n.no_connects:
                    errors.append(f'unexpected no-connect on {k}')
                else:
                    groups[intent].add(n.root)
        if seen!=Counter(expected.keys()): errors.append('native pin inventory mismatch')
        if seen_ports!=Counter(ports.keys()): errors.append('native root port inventory mismatch')
        for name,roots in groups.items():
            if len(roots)!=1: errors.append(f'fragmented hierarchy net: {name}')
        return errors

    def inspect_geometry(self):
        trees=self._trees();reader=self._reader(trees)
        scene=sch.SchematicLoader(self.root,read_tree=reader).load()
        findings=[];warnings=[]
        def add(code,sheet,message,**kw): findings.append(dict(code=code,sheet=sheet,message=message,**kw))
        geometry_findings(scene,self.root,[],add,warnings)
        # Root sheet boxes are occupied areas, unlike ordinary dashed block frames.
        # The common auditor already checks text and page bounds; check only
        # root interconnect topology against box interiors here.
        from shapely.geometry import box, LineString
        root_boxes={name:box(*c['at'],*_add(c['at'],c['size'])) for name,c in self.children.items()}
        for i,(name,shape) in enumerate(root_boxes.items()):
            for other,b in list(root_boxes.items())[i+1:]:
                if shape.intersects(b): add('ROOT_SHEET_OVERLAP',self.root.name,f'{name} overlaps {other}',sheets=[name,other])
            for a,b in self._edges()[0]:
                if shape.buffer(-.04).intersection(LineString([a,b])).length>.04:
                    add('ROOT_WIRE_BODY',self.root.name,f'Wire traverses child sheet {name}',wire=[a,b])
        resolved=connectivity.Resolver(self.root,self.project,read_tree=reader).run()
        errors=self._electrical(resolved)
        if not self.children: errors.append('empty hierarchy')
        return dict(planning_only=True,status='review' if findings or errors or scene.errors else 'clear',
                    findings=findings,clearance_warnings=warnings,electrical_errors=errors,loader_errors=scene.errors)

    def render_svg(self,path=None):
        from .viewer import _schematic_svg
        svg=_schematic_svg(self.scene().docs[0])
        if path is not None: Path(path).write_text(svg,encoding='utf-8')
        return svg

    def snapshot(self):
        return copy.deepcopy(dict(schema=SCHEMA,units='mm',project=self.project,title=self.title,paper=self.paper,
                   intent_revision=self.intent_revision,catalog_revision=self.catalog_revision,
                   children=[dict(name=name,child_sha256=_digest(c['plan'].snapshot()),at=c['at'],size=c['size'],ports=c['ports']) for name,c in sorted(self.children.items())],
                   wires=self.wires,labels=self.labels,junctions=self.junctions,notes=self.notes))

    @classmethod
    def from_snapshot(cls,record,children):
        if record.get('schema')!=SCHEMA or record.get('units')!='mm': raise PlanError('invalid hierarchy snapshot')
        p=cls(**{k:record[k] for k in ('project','title','paper','intent_revision','catalog_revision')})
        if set(children)!={c['name'] for c in record['children']}: raise PlanError('child inventory mismatch')
        for c in record['children']:
            child=children[c['name']]
            if _digest(child.snapshot())!=c['child_sha256']: raise PlanError('stale child snapshot: '+c['name'])
            p.add_sheet(child,at=c['at'],size=c['size'],ports={name:{k:v[k] for k in ('net','side','offset')} for name,v in c['ports'].items()})
        for w in record['wires']: p.wire(w['net'],w['a'],w['b'])
        for t in record['labels']: p.label(**t)
        for j in record['junctions']: p.junction(**j)
        for n in record['notes']: p.note(**n)
        if p.snapshot()!=record: raise PlanError('hierarchy snapshot geometry differs')
        return p

    def save(self,path):
        Path(path).write_text(json.dumps(self.snapshot(),ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

    def native_files(self):
        """Exact deterministic reviewed schematic texts; not M2 qualification."""
        report=self.inspect_geometry()
        if report['status']!='clear': raise PlanError(f'hierarchy not clear: {report}')
        files={}
        for path,tree in self._trees().items():
            raw=('(kicad_sch\n'+'\n'.join(_dump(n) for n in tree[1:])+'\n)\n' if path==self.root else self.children[path.stem]['plan']._serialize(tree))
            if sexpr.parse(raw)!=tree: raise PlanError('native hierarchy serialization mismatch')
            files[path.name]=raw
        return files

    def export_native(self,destination):
        files=self.native_files();dest=Path(destination)
        dest.mkdir(parents=True,exist_ok=False)
        for name,raw in files.items(): (dest/name).write_bytes(raw.encode('utf-8'))
        resolved=connectivity.Resolver(dest/(self.project+'.kicad_sch'),self.project).run()
        if self._electrical(resolved): raise PlanError('serialized hierarchy connectivity mismatch')
        return dest/(self.project+'.kicad_sch')
