"""Read-only native schematic diagnostic identities and focused queries."""
from collections import defaultdict
from pathlib import Path
import math

from . import connectivity as conn, sexpr


def mm(p):
    return [round(float(v), 6) for v in p]


def direction(v):
    length = math.hypot(*v)
    if not length:
        return {'unit_vector': None, 'direction': 'zero-length'}
    x, y = (a / length for a in v)
    name = ('right' if x > 0 else 'left') if abs(y) < 1e-6 else (
        ('down' if y > 0 else 'up') if abs(x) < 1e-6 else 'diagonal')
    return {'unit_vector': mm((x, y)), 'direction': name}


def pin_escape(pin, arms):
    a, b = pin.meta['endpoint'], pin.meta['body_end']
    outward = direction((a[0]-b[0], a[1]-b[1]))
    return {'connection_mm': mm(a), 'body_end_mm': mm(b), 'outward': outward,
            'wire_arms': [{'item_id': w.uid, 'wire_uuid': w.uid, 'endpoints_mm': w.meta.get('points', []),
                           'from_mm': mm(a), 'toward_mm': mm((a[0]+v[0], a[1]+v[1])),
                           **direction(v)} for w,v in arms],
            'correction_direction': outward['direction']}


def intersection_details(geometry):
    if geometry.is_empty:
        return {}
    return {'intersection_bounds_mm': mm(geometry.bounds),
            'intersection_location_mm': mm(geometry.representative_point().coords[0]),
            'intersection_length_mm': round(geometry.length, 6),
            'intersection_area_mm2': round(geometry.area, 6)}


GUIDANCE = {
    'PIN_BACKWARD': 'Route the initial wire away from the body in the stated outward direction; preserve the electrical net.',
    'PIN_NO_STRAIGHT_ESCAPE': 'Add a straight outward initial segment before bending; preserve the electrical net.',
    'WIRE_BODY': 'Move or reroute the wire around the occupied body; keep orthogonal wiring and electrical connections.',
    'TEXT_OWN_BODY': 'Keep readable horizontal resistor values inside; minor outline overlap is permitted. Center the value or move it outside only if the overlap exceeds the tolerance. Keep other fields outside.',
    'TEXT_FOREIGN_BODY': 'Move the text or foreign component until their visible geometry is separate.',
    'LABEL_LABEL_COLLISION': 'Move one label to a separate clear stub without renaming its net.',
    'LABEL_WIRE_COLLISION': 'Move label text away from the wire while keeping its anchor electrically connected.',
    'VISUAL_CLEARANCE': 'Increase clearance toward the stated target without changing connectivity.',
    'FIELD_OUTSIDE_BLOCK': 'Move the field inside the frame or expand the frame while maintaining clearance.',
    'SCH-TEXT-WIRE': 'Move the text clear of the wire; preserve its electrical connection.',
    'SCH-WIRE-OVERLAP': 'Remove redundant overlapping segments while keeping all contacts and nets intact.',
    'SCH-WIRE-DANGLING': 'Inspect the endpoint; connect it to the intended terminal or remove the unused stub.',
    'SCH-TEXT-TEXT': 'Separate the two text fields; retain their association with their components.',
    'SCH-TEXT-GRAPHIC': 'Move the text clear of the graphic.',
    'SCH-TEXT-PIN': 'Move the text clear of the pin and its annotation.',
    'SCH-TEXT-SHEET': 'Move the text clear of the sheet box.',
    'SCH-SYMBOL-SYMBOL': 'Separate symbol bodies and reconnect affected wires.',
}


def guidance(code, message):
    if code in GUIDANCE:
        return GUIDANCE[code]
    if code.startswith('TERMINAL_') or code == 'WIRE_TERMINAL':
        return 'Separate power glyphs from other visible geometry; retain contact only at the electrical anchor.'
    if code.endswith('BLOCK_CLEARANCE'):
        return 'Move the object or resize the frame to achieve the required boundary clearance.'
    return message


class DiagnosticIndex:
    """Join drawing items to scoped electrical identities, never by pin index."""
    def __init__(self, root, resolved, scopes, scene):
        self.scopes = defaultdict(list)
        self.items = {}
        self.symbols = {(s.sheet, s.uuid): s for s in resolved.symbols}
        self.pins = defaultdict(list)
        self.nets = defaultdict(set)
        self.wires = defaultdict(list)
        self.native_ids = {}
        self.bodies = defaultdict(list)
        self.net_items = defaultdict(set)
        for scope, (file, tree) in scopes.items():
            sheet = file.relative_to(root.parent).as_posix()
            self.scopes[sheet].append(scope)
            if sheet not in self.native_ids:
                ids = set()
                for node in tree[1:]:
                    if not isinstance(node, list): continue
                    if uid := sexpr.value(node, "uuid", ""):
                        ids.add(uid)
                    if sexpr.tag(node) in ("symbol", "sheet"):
                        for pin in sexpr.child_all(node, "pin"):
                            if uid := sexpr.value(pin, "uuid", ""):
                                ids.add(uid)
                self.native_ids[sheet] = ids
        for p in resolved.pins:
            self.pins[p.sheet, p.symbol, p.number, p.at].append(p)
        for w in resolved.wires:
            if not w.bus:
                self.wires[w.sheet].append(w)
        for net in resolved.all_nets:
            for p in net.pins:
                self.nets[p.sheet, p.symbol, p.number, p.at].add(net.name)
                self.net_items[p.sheet, net.name].add(p.symbol)
            for obj in [*net.wires, *net.labels]:
                self.nets[obj.sheet, obj.uuid].add(net.name)
                self.net_items[obj.sheet, net.name].add(obj.uuid)
        self.docs = {Path(d.path).resolve().relative_to(root.parent).as_posix(): d for d in scene.docs}
        for sheet, doc in self.docs.items():
            self.items[sheet] = {i.uid: i for i in doc.items}
            for item in doc.items:
                if item.kind == "graphic" and item.parent:
                    self.bodies[sheet,item.parent].append(item)

    def describe(self, sheet, scope, item):
        d = {'item_id': item.uid, 'kind': item.kind, 'sheet': sheet, 'scope': scope,
             'bounds_mm': mm(item.box.rounded(6)), 'geometry_basis': 'bounding_box', 'hidden': item.hidden}
        parent = self.symbols.get((scope, item.parent or item.uid))
        if parent:
            d.update(ref=parent.reference, value=parent.value, lib_id=parent.lib_id,
                     unit=parent.unit, symbol_uuid=parent.uuid)
        if item.uid in self.native_ids[sheet]:
            d['native_uuid'] = item.uid
            d['native_uuid_kind'] = item.kind
        elif item.parent in self.native_ids[sheet]:
            d['native_uuid'] = item.parent
            d['native_uuid_kind'] = 'parent_symbol' if parent else 'parent_sheet'
        if item.kind == 'sheet':
            d['sheet_name'] = item.meta.get('name')
        if item.kind == 'graphic':
            d['shape'] = item.meta.get('shape')
        if item.text is not None:
            d.update(text=item.text, text_role=item.meta.get('field', 'annotation' if item.kind=='text' else item.kind))
        if item.kind == 'pin':
            a, b = item.meta['endpoint'], item.meta['body_end']
            d.update(pin_number=item.pin, pin_name=item.meta.get('name'), connection_mm=mm(a),
                     body_end_mm=mm(b), outward=direction((a[0]-b[0], a[1]-b[1])))
            key = (scope, item.parent, item.pin, conn.point(*a))
            candidates = self.pins.get(key, [])
            d['electrical_identity'] = 'matched' if candidates else 'unresolved'
            if candidates:
                names = sorted({p.name for p in candidates})
                if len(names)==1:
                    d['pin_name'] = names[0]
                else:
                    d['pin_names'] = names
                uuids = sorted({p.uuid for p in candidates if p.uuid in self.native_ids[sheet]})
                if len(uuids) == 1:
                    d.update(native_uuid=uuids[0], native_uuid_kind='pin')
            d['nets'] = sorted(self.nets.get(key, ()))
        elif item.kind in ('pin_name', 'pin_number'):
            pin = self.items[sheet].get(item.uid.rsplit(':', 1)[0])
            if pin is not None:
                p = self.describe(sheet, scope, pin)
                for key in ('pin_number', 'pin_name', 'nets', 'native_uuid', 'native_uuid_kind'):
                    if key in p:
                        d[key] = p[key]
        else:
            d['nets'] = sorted(self.nets.get((scope, item.uid), ()))
        if item.kind in ('wire', 'bus'):
            d['endpoints_mm'] = item.meta.get('points', [])
            d['geometry_basis'] = 'native_wire_centerline'
        if item.kind == 'symbol':
            d['body_bounds_mm'] = [mm(g.box.rounded(6)) for g in self.bodies[sheet,item.uid]]
            d['geometry_basis'] = 'symbol envelope including pins; body_bounds_mm are parsed graphic bounds'
            d['origin_mm'] = item.meta.get('origin')
        if item.kind in ('graphic', 'pin'):
            d['geometry_basis'] = 'parsed_strokes'
        if item.kind in ('junction','no_connect') and item.meta.get('at'):
            d['at_mm'] = mm(item.meta['at'])
        if item.meta.get('anchor'):
            d['anchor_mm'] = mm(item.meta['anchor'])
        return d

    def objects(self, sheet, scope, ids):
        items = self.items.get(sheet, {})
        return [self.describe(sheet, scope, items[uid]) for uid in dict.fromkeys(ids) if uid in items]

    def enrich(self, finding):
        sheet = finding['sheet']
        scopes = [finding['scope']] if finding.get('scope') else self.scopes.get(sheet, [])
        finding['instance_paths'] = scopes
        if len(scopes) == 1:
            finding.setdefault('scope', scopes[0])
        ids = finding.get('items', [])
        objects = []
        for scope in scopes:
            related = list(ids)
            if finding['code'] in ('LOCAL_LABEL_ISLAND', 'LONG_LOCAL_WIRE', 'ROOT_LABEL_ISLAND', 'ROOT_HIDDEN_INTERFACE'):
                related.extend(sorted(self.net_items.get((scope,finding.get('target')), ())))
            objects.extend(self.objects(sheet, scope, related))
        finding['objects'] = objects
        unresolved = sorted(set(ids)-{o['item_id'] for o in objects})
        if unresolved:
            finding['unresolved_item_ids'] = unresolved
        finding['guidance'] = guidance(finding['code'], finding.get('message', ''))
        if finding['code'] in ('PIN_BACKWARD', 'PIN_NO_STRAIGHT_ESCAPE') and finding.get('escape'):
            pins = [o for o in objects if o['kind']=='pin']
            if pins:
                # Same native geometry can occur in multiple instances with
                # different references and nets. Never silently choose one.
                identities = '; '.join(f"{p.get('ref', '?')} pin {p['pin_number']} ({p['pin_name']}), "
                    f"net {', '.join(p['nets']) or 'unresolved'}" for p in pins)
                out = finding['escape']['outward']['direction']
                actual = ', '.join(sorted({a['direction'] for a in finding['escape']['wire_arms']}))
                finding['message'] = (f"{identities}: expected {out}; "
                                      f"wire leaves {actual}. {finding['guidance']}")
        return finding

    def inspect(self, sheet, scope, ref=None, pin=None, net=None, uid=None, radius=5.0):
        items = self.items.get(sheet, {})
        if not any((ref,pin,net,uid)):
            return {'sheet':sheet,'scope':scope,'selected':[],'nearby':[],'nearby_total':0}
        selected = []
        for item in items.values():
            if item.hidden and item.kind != 'pin':
                continue
            d = self.describe(sheet, scope, item)
            if ref and d.get('ref') != ref: continue
            if pin and d.get('pin_number') != pin: continue
            if net and net not in d.get('nets', []): continue
            if uid and uid not in (d['item_id'], d.get('native_uuid'), d.get('symbol_uuid')): continue
            selected.append(d)
        priorities = {'symbol':0,'pin':1,'wire':2,'bus':2}
        selected.sort(key=lambda o:(priorities.get(o['kind'],3),o.get('ref',''),o.get('pin_number',''),o['item_id']))
        selected_ids = {o['item_id'] for o in selected}
        from .geom import box_gap
        from .rules import Grid
        grid=Grid([i for i in items.values() if not i.hidden])
        nearby_items={}
        for uid in sorted(selected_ids):
            box=items[uid].box
            for item in grid.query(box,radius):
                if item.uid in selected_ids: continue
                gap=box_gap(item.box,box)
                if gap <= radius and (item.uid not in nearby_items or gap < nearby_items[item.uid]):
                    nearby_items[item.uid]=gap
        nearby=[self.describe(sheet,scope,items[uid]) for uid in sorted(nearby_items,key=lambda uid:(nearby_items[uid],uid))[:100]]
        # Distinguish actual physical contact from other wires on the same net.
        for obj in selected:
            if obj['kind'] != 'pin': continue
            point = conn.point(*obj['connection_mm'])
            obj['connected_wires'] = [{'native_uuid': w.uuid, 'endpoints_mm': [[v/1e6 for v in w.a], [v/1e6 for v in w.b]]}
                                      for w in self.wires[scope] if conn.on_segment(point, w.a, w.b)]
        return {'sheet': sheet, 'scope': scope, 'selected': selected, 'nearby': nearby[:100],
                'nearby_total': len(nearby_items)}


def matches(obj, ref, pin, net, uid):
    return ((not ref or obj.get('ref') == ref) and
            (not pin or obj.get('pin_number') == pin) and
            (not net or net in obj.get('nets', [])) and
            (not uid or uid in (obj.get('item_id'), obj.get('native_uuid'), obj.get('symbol_uuid'))))


def query(report, index, *, sheet=None, scope=None, ref=None, pin=None, net=None,
          code=None, uid=None, radius=5.0, limit=30):
    contexts = [(name, path) for name, paths in index.scopes.items() for path in paths
                if (not sheet or sheet == name) and (not scope or scope == path)]
    if not contexts:
        raise ValueError('no matching native sheet or hierarchical instance')
    findings = []
    for f in [*report['findings'], *report['exceptions'], *report['clearance_warnings']]:
        if code and code != f['code']: continue
        if sheet and sheet != f['sheet']: continue
        if scope and scope not in f['instance_paths']: continue
        objects = [o for o in f['objects'] if not scope or o['scope'] == scope]
        if any((ref,pin,net,uid)) and not any(matches(o,ref,pin,net,uid) for o in objects):
            if ref or pin or uid or net != f.get('target'): continue
        if scope:
            f={**f,'objects':objects,'instance_paths':[scope],'scope':scope}
        findings.append(f)
    inspections = []
    count = 0
    for name, path in contexts:
        if count >= limit: break
        inspection = index.inspect(name,path,ref,pin,net,uid,radius)
        if not inspection['selected'] and code and not any((ref,pin,net,uid)):
            ids = {o['item_id'] for f in findings for o in f['objects']
                   if o['scope']==path and o['sheet']==name}
            inspection['selected'] = index.objects(name,path,sorted(ids))
        if not inspection['selected']: continue
        inspection['selected_total'] = len(inspection['selected'])
        inspection['selected'] = inspection['selected'][:limit-count]
        count += len(inspection['selected'])
        inspections.append(inspection)
    return {'schema':'kicad-scene-schematic-diagnostics/1', 'generated_at':report['generated_at'],
            'sources':report['sources'], 'config_sha256':report['config_sha256'],
            'references_sha256':report['references_sha256'], 'auditor':report['auditor'],
            'audit_status':report['status'], 'mode':report.get('mode','full'), 'finding_total':len(findings), 'findings':findings[:limit],
            'inspections':inspections, 'limit':limit,
            'note':'Read-only filtered inspection. Run a complete native audit and review native KiCad renders before acceptance.'}


def human_text(result):
    lines = [f"Native diagnostics: {result['finding_total']} matching findings; {result['mode']} audit status {result['audit_status']}."]
    for f in result['findings']:
        lines.append(f"{f['code']} [{f['sheet']}] {f['message']}")
        for obj in f['objects']:
            identity = ' '.join(str(obj.get(k,'')) for k in ('ref','pin_number','pin_name')).strip()
            lines.append(f"  {obj['kind']} {identity or obj.get('text','')} {obj['item_id']} {obj['bounds_mm']} mm {obj['scope']}")
        if 'escape' in f:
            e=f['escape'];lines.append(f"  connection {e['connection_mm']} mm; body {e['body_end_mm']} mm; outward {e['outward']['direction']}")
            for arm in e['wire_arms']:
                lines.append(f"  wire {arm['item_id']} {arm['endpoints_mm']} mm leaves {arm['direction']}")
        if 'clearance_mm' in f:
            lines.append(f"  Clearance {f['clearance_mm']} mm; target {f.get('target_mm','?')} mm")
            if 'minimum_clearance_mm' in f:
                lines.append(f"  Accepted minimum {f['minimum_clearance_mm']} mm (negative means outline overlap); fit tolerance {f['tolerance_mm']} mm")
        if 'intersection_location_mm' in f:
            lines.append(f"  Intersection near {f['intersection_location_mm']} mm")
        if f.get('measured'):
            lines.append(f"  Measured: {f['measured']}")
        lines.append(f"  Correction: {f['guidance']}")
    for inspection in result['inspections']:
        lines.append(f"{inspection['sheet']} {inspection['scope']}: {inspection['selected_total']} selected objects")
        for p in inspection['selected']:
            if p['kind']=='pin':
                lines.append(f"  {p.get('ref','?')} pin {p['pin_number']} ({p['pin_name']}): {p['connection_mm']} mm, outward {p['outward']['direction']}; nets {', '.join(p['nets']) or 'unresolved'}")
    lines.append('Use --json for complete structured details. '+result['note'])
    return '\n'.join(lines)


def render_svg(result, index, output):
    """Focused diagnostic drawing from parsed native primitives, not a KiCad plot."""
    from .geom import Box
    from xml.etree.ElementTree import Element, SubElement, ElementTree
    inspections = result['inspections']
    if len(inspections)!=1:
        raise ValueError('SVG requires exactly one matching sheet instance; select --sheet and --scope')
    inspection=inspections[0]; sheet=inspection['sheet']; scope=inspection['scope']
    selected={o['item_id'] for o in inspection['selected']}
    highlighted={o['item_id'] for f in result['findings'] for o in f['objects'] if o['scope']==scope}
    ids=selected|highlighted
    items=index.items[sheet]
    if not ids: raise ValueError('no geometry to visualize')
    bounds=None
    for uid in ids:
        box=items[uid].box
        bounds=box if bounds is None else bounds.union(box)
    x0,y0,x1,y1=bounds.rounded(6); x0-=4;y0-=4;x1+=4;y1+=4
    view=Box(x0,y0,x1,y1)
    svg=Element('svg',{'xmlns':'http://www.w3.org/2000/svg','viewBox':f'{x0} {y0} {x1-x0} {y1-y0}',
                       'width':'1000','height':str(round(1000*(y1-y0)/(x1-x0)))})
    SubElement(svg,'rect',{'x':str(x0),'y':str(y0),'width':str(x1-x0),'height':str(y1-y0),'fill':'white'})
    for i in items.values():
        if i.hidden or not view.intersects(i.box): continue
        color='#b91c1c' if i.uid in highlighted or i.parent in highlighted else '#166534' if i.uid in selected else '#64748b'
        for p in i.prims:
            points=list(p.points) if hasattr(p,'points') else [p.a,p.b]
            SubElement(svg,'polygon' if getattr(p,'closed',False) else 'polyline',{
                'points':' '.join(f'{x},{y}' for x,y in points),'fill':'none','stroke':color,
                'stroke-width':str(max(float(getattr(p,'width',0) or 0),.10))})
        if i.kind=='pin' and (i.uid in ids or i.parent in ids):
            a,b=i.meta['endpoint'],i.meta['body_end']; outward=direction((a[0]-b[0],a[1]-b[1]))['unit_vector']
            SubElement(svg,'circle',{'cx':str(a[0]),'cy':str(a[1]),'r':'.25','fill':'#2563eb'})
            if outward:
                x,y=outward; end=(a[0]+1.5*x,a[1]+1.5*y)
                SubElement(svg,'polyline',{'points':f'{a[0]},{a[1]} {end[0]},{end[1]}','stroke':'#2563eb','stroke-width':'.15'})
                SubElement(svg,'polyline',{'points':f'{end[0]-.4*x+.2*y},{end[1]-.4*y-.2*x} {end[0]},{end[1]} {end[0]-.4*x-.2*y},{end[1]-.4*y+.2*x}','stroke':'#2563eb','stroke-width':'.15','fill':'none'})
            SubElement(svg,'text',{'x':str(a[0]+.3),'y':str(a[1]-.4),'font-size':'.9','fill':'#1e3a8a'}).text=f"{i.pin} {i.meta.get('name','')}"
        if i.text and i.kind not in ('pin_name','pin_number'):
            x,y,_,_=i.box.rounded(6)
            SubElement(svg,'text',{'x':str(x),'y':str(y+.9),'font-size':'.9','fill':color}).text=i.text
    for f in result['findings']:
        if scope not in f['instance_paths']: continue
        if f.get('nearest_points_mm'):
            SubElement(svg,'polyline',{'points':' '.join(f'{x},{y}' for x,y in f['nearest_points_mm']), 'stroke':'#d97706','stroke-width':'.2','fill':'none','stroke-dasharray':'.3 .2'})
        if f['code'].endswith('BLOCK_CLEARANCE') or f['code']=='FIELD_OUTSIDE_BLOCK':
            for obj in f['objects']:
                if obj['scope']==scope and obj.get('shape')=='rectangle' and not obj.get('symbol_uuid'):
                    x0,y0,x1,y1=obj['bounds_mm'];target=f.get('target_mm',.635)
                    SubElement(svg,'rect',{'x':str(x0),'y':str(y0),'width':str(x1-x0),'height':str(y1-y0),'fill':'none','stroke':'#d97706','stroke-width':str(2*target),'stroke-opacity':'.15'})
        if 'intersection_location_mm' in f:
            x,y=f['intersection_location_mm'];SubElement(svg,'circle',{'cx':str(x),'cy':str(y),'r':'.4','fill':'none','stroke':'#dc2626','stroke-width':'.2'})
    path=Path(output);path.parent.mkdir(parents=True,exist_ok=True)
    ElementTree(svg).write(path,encoding='utf-8',xml_declaration=True)
