"""Native schematic composition qualification, independent of authoring scripts.

Electrical nets include named aliases. Drawing islands intentionally do not:
only actual same-sheet wire contacts and explicit junctions connect islands.
Reference records are attestations, not a claim that an external source was
verified by this program. The audit is conservative and never repairs a circuit.
"""
from __future__ import annotations

from collections import defaultdict
from hashlib import sha256
import json
import math
import re
from pathlib import Path
from urllib.parse import urlparse

from . import connectivity as conn, erc, project, rules, sch, sexpr

SCHEMA = 'kicad-scene-schematic-references/1'
REPORT = 'kicad-scene-schematic-audit/1'
EXCEPTIONS = {'LOCAL_LABEL_ISLAND', 'ROOT_LABEL_ISLAND', 'ROOT_HIDDEN_INTERFACE', 'ROOT_NO_PORTS', 'LONG_LOCAL_WIRE'}


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def nonempty(value):
    return isinstance(value, str) and bool(value.strip())


def native(input_path):
    path = Path(input_path).resolve()
    if not path.is_file():
        raise ValueError(f'missing schematic input: {path}')
    if path.suffix == '.kicad_pro':
        resolution = project.resolve(path)
        if resolution.schematic is None:
            raise ValueError('project has no schematic')
        root = resolution.schematic.resolve()
        config_path = path
    elif path.suffix == '.kicad_sch':
        root = path
        config_path = path.with_suffix('.kicad_pro')
        if not config_path.is_file():
            config_path = path
        else:
            candidate = project.resolve(config_path).schematic
            if candidate is None or candidate.resolve() != root:
                raise ValueError('input is not the native project root; audit the .kicad_pro instead')
    else:
        raise ValueError('schematic audit requires native .kicad_pro or .kicad_sch')
    config = erc.config_for(config_path, config_path.stem)
    resolved = conn.resolve(root, config_path.stem, config.variables)
    scopes = {}
    base = root.parent

    def visit(file, scope, ancestors):
        file = file.resolve()
        if file in ancestors or not file.is_relative_to(base):
            raise ValueError(f'recursive or non-local schematic reference: {file.name}')
        tree = sexpr.parse_file(file)
        scopes[scope] = (file, tree)
        for child in sexpr.child_all(tree, 'sheet'):
            uid = sexpr.value(child, 'uuid', '')
            name = conn.prop(child, 'Sheetfile')
            if not uid or not name or '${' in name:
                raise ValueError('unresolved schematic child path; use explicit local sheet filenames')
            visit(file.parent / name, f'{scope}/{uid}', (*ancestors, file))
    visit(root, resolved.root_scope, ())
    return root, config_path, resolved, scopes


def physical_graph(resolved):
    """Rebuild geometry-only contact graph without aliases or hierarchy joins.

    A plain interior crossing is not a contact. An explicit junction or an
    endpoint on another wire is. Bus entries are recorded separately rather
    than shorting different bus members together.
    """
    graph = conn.Graph()
    anchors = defaultdict(list)
    wires = defaultdict(list)
    def add(scope, point, node):
        anchors[scope].append((point, node))
        graph.add(node)
    for p in resolved.pins:
        if p.type != 'no_connect':
            add(p.sheet, p.at, p.node)
    for label in resolved.labels:
        if not label.bus:
            add(label.sheet, label.at, label.node)
    for scope, point, node in resolved.junctions:
        add(scope, point, node)
    for entry in resolved.bus_entries:
        if entry.wire_node is not None and entry.wire_point is not None:
            add(entry.sheet, entry.wire_point, entry.wire_node)
    for wire in resolved.wires:
        wires[wire.sheet].append(wire)
        graph.add(wire.node)
        # Endpoint anchors establish T contacts and collinear continuation.
        add(wire.sheet, wire.a, wire.node)
        add(wire.sheet, wire.b, wire.node)
    for sheet, points in anchors.items():
        coincident = defaultdict(list)
        for at, node in points:
            coincident[at].append(node)
        for nodes in coincident.values():
            for node in nodes[1:]:
                graph.join(nodes[0], node)
        for wire in wires[sheet]:
            for at, node in points:
                if conn.on_segment(at, wire.a, wire.b):
                    graph.join(wire.node, node)
    return graph


def ordinary(symbol):
    return not symbol.power_mode and not symbol.reference.startswith('#')


def inventories(root, resolved, scopes):
    inv = defaultdict(dict)
    for symbol in resolved.symbols:
        if ordinary(symbol):
            file = scopes[symbol.sheet][0].relative_to(root.parent).as_posix()
            inv[file].setdefault(symbol.reference, set()).update(symbol.all_pin_numbers)
    return inv


def template(input_path):
    root, _, resolved, scopes = native(input_path)
    inv = inventories(root, resolved, scopes)
    result={'schema': SCHEMA, 'blocks': [
        {'sheet': file, 'title': '', 'refs': sorted(refs), 'basis': '',
         'sources': [], 'applicability': '', 'symbol_arrangement': '',
         'schematic_arrangement': '', 'pcb_arrangement': '', 'deviations': []}
        for file, refs in sorted(inv.items())], 'exceptions': []}
    if sexpr.child_all(scopes[resolved.root_scope][1],'sheet'):
        result['root_overview']={'description':'','specifications':[],'paper':'A4','paper_reason':'','paper_evidence':''}
    return result


def valid_source(source):
    if not isinstance(source, dict) or not all(nonempty(source.get(k)) for k in ('uri','locator','revision')):
        return False
    if source.get('kind') not in ('manufacturer', 'native-reference', 'other', 'datasheet', 'search'):
        return False
    # Record a source locator, not network access or a claim of verification.
    uri = source['uri']
    return ((urlparse(uri).scheme in ('http','https') and bool(urlparse(uri).netloc))
            or uri.startswith(('catalog:', 'file:')))


def validate_references(data, inv, add):
    """Check coverage and structure; never treat this as source-content proof."""
    if not isinstance(data, dict) or data.get('schema') != SCHEMA or not isinstance(data.get('blocks'), list):
        add('REFERENCE_RECORD', '', 'Missing or invalid subsystem reference record; generate a template and fill it.')
        return [], {}
    coverage = defaultdict(set)
    blocks = []
    for b in data['blocks']:
        if not isinstance(b, dict):
            add('REFERENCE_RECORD', '', 'Invalid block record.'); continue
        sheet = b.get('sheet') if isinstance(b.get('sheet'), str) else ''
        refs = b.get('refs')
        if sheet not in inv or not isinstance(refs, list) or not refs or any(not isinstance(r,str) or r not in inv[sheet] for r in refs):
            add('REFERENCE_RECORD', sheet, 'Block must list actual component references on the native sheet.'); continue
        overlap = coverage[sheet] & set(refs)
        if overlap or len(set(refs)) != len(refs):
            add('REFERENCE_RECORD', sheet, f'Duplicate block membership: {sorted(overlap or set(refs))}.')
        coverage[sheet].update(refs)
        blocks.append(b)
        basis = b.get('basis')
        sources = b.get('sources')
        if basis not in ('manufacturer', 'native-reference', 'adapted', 'no-applicable-reference') or not isinstance(sources,list) or not sources or not all(valid_source(s) for s in sources):
            add('REFERENCE_RECORD', sheet, f'Block {refs}: record applicable sources or actual unsuccessful searches with locators/revisions.')
            continue
        complex_ic = [r for r in refs if r.upper().startswith(('U','IC')) and len(inv[sheet][r]) >= 8]
        manufacturer = any(s['kind']=='manufacturer' for s in sources)
        if (basis == 'manufacturer' or (complex_ic and basis != 'no-applicable-reference')) and not manufacturer:
            add('MANUFACTURER_REFERENCE', sheet, f'{complex_ic or refs}: include the applicable manufacturer schematic/layout evidence.')
        if basis == 'no-applicable-reference' and not any(s['kind']=='search' for s in sources):
            add('MANUFACTURER_REFERENCE', sheet, f'{refs}: explain actual manufacturer search and why no applicable reference exists.')
        if not all(nonempty(b.get(k)) for k in ('title','applicability','symbol_arrangement','schematic_arrangement','pcb_arrangement')):
            add('REFERENCE_RECORD', sheet, f'{refs}: describe title, exact device/package/mode applicability, symbol arrangement, wiring and PCB layout.')
        deviations = b.get('deviations')
        if not isinstance(deviations,list) or any(not isinstance(d,dict) or not all(nonempty(d.get(k)) for k in ('change','reason','verification')) for d in deviations):
            add('REFERENCE_RECORD', sheet, f'{refs}: deviations must enumerate change, reason and verification (empty only when none).')
    for sheet, refs in inv.items():
        missing = sorted(set(refs)-coverage[sheet])
        if missing:
            add('REFERENCE_COVERAGE', sheet, f'No reference block for {", ".join(missing)}.')
    exceptions = {}
    items = data.get('exceptions', [])
    if not isinstance(items,list):
        add('REFERENCE_RECORD','','exceptions must be an array.'); items = []
    for item in items:
        if (not isinstance(item,dict) or item.get('code') not in EXCEPTIONS
                or not all(nonempty(item.get(k)) for k in ('sheet','target','reason','source'))):
            add('REFERENCE_RECORD','','Invalid or unsupported exception. Only named composition exceptions are allowed.'); continue
        key = (item['code'],item['sheet'],item['target'],item.get('scope',''))
        if not isinstance(key[3],str):
            add('REFERENCE_RECORD',item['sheet'],'Exception scope must be a native instance path.'); continue
        if key in exceptions:
            add('REFERENCE_RECORD',item['sheet'],f'Duplicate exception for {item["target"]}.')
        exceptions[key] = item
    return blocks, exceptions


def graph_findings(root, resolved, scopes, add, blocks=()):
    graph = physical_graph(resolved)
    symbols = {(s.sheet,s.uuid):s for s in resolved.symbols}
    sheetname = lambda scope: scopes[scope][0].relative_to(root.parent).as_posix()
    bus_islands = {graph.root(e.wire_node) for e in resolved.bus_entries if e.wire_node is not None}
    nets_per_sheet = {scope: {'local_signal_nets':0,'fragmented_local_signal_nets':0} for scope in scopes}
    # Membership is by native sheet filename and reference; analysis remains
    # per instance scope so repeated hierarchical sheets never share islands.
    members = defaultdict(dict)
    ambiguous = set()
    for index, block in enumerate(blocks):
        for ref in block['refs']:
            if ref in members[block['sheet']]:
                ambiguous.add(block['sheet'])
            members[block['sheet']][ref] = index
    scope_members = {}
    block_stats = {}
    for scope in scopes:
        refs = {s.reference for s in resolved.symbols if s.sheet == scope and ordinary(s)}
        sheet = sheetname(scope)
        mapping = members[sheet]
        # Incomplete/ambiguous reference records must not suppress findings.
        if sheet in ambiguous or set(mapping) != refs:
            mapping = {ref: None for ref in refs}
        scope_members[scope] = mapping
        for index in set(mapping.values()):
            block_stats[scope, index] = {
                'refs': sum(value == index for value in mapping.values()),
                'total': 0, 'splits': [],
            }
        nets_per_sheet[scope]['inter_block_signal_nets'] = 0
    sheet_ports = [l for l in resolved.labels if l.kind=='sheet']
    bus_ports = [l for l in sheet_ports if l.bus]
    for net in resolved.all_nets:
        # Real power symbols (including hidden power pins) are legitimate
        # distributed rail terminals. Ordinary global signal labels are not.
        rail = any(a.kind in ('power','power_local') for a in net.aliases)
        pins_by_sheet = defaultdict(list)
        ports_by_sheet = defaultdict(list)
        for pin in net.pins:
            if not pin.hidden and not pin.power and pin.type != 'no_connect':
                pins_by_sheet[pin.sheet].append(pin)
        for port in net.labels:
            if port.kind == 'sheet' and not port.bus:
                ports_by_sheet[port.sheet].append(port)
        # Implicit bus-member aliases carry the originating parent port UUID.
        alias_ports = {(a.sheet,a.uuid) for a in net.aliases if a.implicit}
        for port in bus_ports:
            if (port.sheet,port.uuid) in alias_ports:
                ports_by_sheet[port.sheet].append(port)
        if not rail:
            # A non-rail net spanning child subtrees must appear at their
            # common parent, not disappear through global signal labels.
            for parent in scopes:
                children = {parent+'/'+p[len(parent)+1:].split('/')[0] for p in pins_by_sheet if p.startswith(parent+'/')}
                if len(children)<2 and not (children and parent in pins_by_sheet):
                    continue
                visible = {l.child_sheet for l in ports_by_sheet[parent]}
                missing=sorted(children-visible)
                if missing:
                    add('ROOT_HIDDEN_INTERFACE',sheetname(parent),f'{net.name}: non-power signal connects child subsystems without visible parent ports.',target=net.name,scope=parent,missing_children=missing)
        for scope,pins in pins_by_sheet.items():
            if rail:
                continue
            by_block = defaultdict(list)
            for p in pins:
                if ordinary(symbols[p.sheet,p.symbol]):
                    by_block[scope_members[scope].get(p.reference)].append(p)
            stats = nets_per_sheet[scope]
            if len(by_block)>1:
                stats['inter_block_signal_nets']+=1
            local = fragmented = False
            for index, local_pins in by_block.items():
                if len({p.reference for p in local_pins})<2:
                    continue
                islands = defaultdict(list)
                for p in local_pins:
                    islands[graph.root(p.node)].append(p)
                if all(k in bus_islands for k in islands):
                    continue
                local = True
                bs = block_stats[scope, index]
                bs['total']+=1
                small = any(len(symbols[p.sheet,p.symbol].all_pin_numbers)==2
                            for p in local_pins)
                if len(islands)>1:
                    fragmented = True
                    groups = [sorted({p.display for p in group}) for group in islands.values()]
                    bs['splits'].append((net.name, groups, small))
                elif len(pins)==len(local_pins)==2 and all(
                        len(symbols[p.sheet,p.symbol].all_pin_numbers)==2 for p in local_pins):
                    ws = [w for w in net.wires if w.sheet==scope]
                    terminals = [l for l in net.labels if l.sheet==scope and l.kind in ('hier','sheet','global')]
                    length = sum(math.dist(w.a,w.b)/1e6 for w in ws)
                    if not terminals and length > 10.16:
                        add('LONG_LOCAL_WIRE',sheetname(scope),
                            f'{net.name}: {length:.2f} mm between two small components; compact or record a specific reason.',
                            target=net.name,scope=scope,pins=[p.display for p in local_pins],length_mm=round(length,3))
            stats['local_signal_nets']+=int(local)
            stats['fragmented_local_signal_nets']+=int(fragmented)
        for scope,ports in ports_by_sheet.items():
            if rail or len({p.child_sheet for p in ports}) < 2:
                continue
            # Bus members use the physical bus graph; mixing individual
            # scalar ports and bus ports requires manual bus-entry inspection.
            if all(p.bus for p in ports):
                islands = {resolved.roots[p.node] for p in ports}
            elif not any(p.bus for p in ports):
                islands = {graph.root(p.node) for p in ports}
            else:
                continue
            if len(islands) > 1:
                add('ROOT_LABEL_ISLAND',sheetname(scope),f'{net.name}: subsystem ports are electrically linked but lack visible continuous interconnects.',target=net.name,scope=scope,ports=[p.name for p in ports])
    # A root child with no interface may be a global-only power subsystem.
    # Require an explicit rationale, not a fake signal port or a global rail.
    port_scopes = {label.child_sheet for label in resolved.labels if label.kind=='sheet'}
    for scope,(file,tree) in scopes.items():
        for child in sexpr.child_all(tree,'sheet'):
            child_scope = f'{scope}/{sexpr.value(child,"uuid","")}'
            if child_scope not in port_scopes:
                name = conn.prop(child,'Sheetname') or conn.prop(child,'Sheetfile')
                add('ROOT_NO_PORTS',sheetname(scope),f'Subsystem {name} has no visible ports; justify a global-only subsystem or expose its functional interfaces.',target=name,scope=scope)
    # Apply the label-grid heuristic within each functional block, not
    # across valid interfaces. Aggregate findings by net/scope to retain
    # exact exception identities when several blocks fragment the same net.
    findings = defaultdict(list)
    for (scope,index),stats in block_stats.items():
        count = len(stats['splits'])
        grid = stats['refs']>=6 and count>=4 and count/stats['total']>=.8
        for name,groups,small in stats['splits']:
            if small or grid:
                findings[scope,name].append({
                    'title': blocks[index].get('title','') if index is not None else '',
                    'islands': groups, 'label_grid': grid,
                })
    for (scope,name),details in findings.items():
        groups = [group for detail in details for group in detail['islands']]
        add('LOCAL_LABEL_ISLAND',sheetname(scope),
            f'{name}: connected components within a functional block are split across drawing islands; compose direct local wiring.'
            + (' Predominantly label-only block.' if any(d['label_grid'] for d in details) else ''),
            target=name,scope=scope,islands=groups,blocks=details)
    return nets_per_sheet


def terminal_geometry_findings(doc, sheet, add, clearance_warnings=None):
    """Check actual visible native strokes, including open power glyphs.
    
    Electrical contact at the anchor is allowed; a wire entering the glyph
    beyond the anchor is not. Use closed ordinary body interiors as occupied
    space and open strokes (e.g. capacitor plates) as visible geometry.
    """
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    def ink(item, *, occupied=False):
        shapes = []
        for p in item.prims:
            width = max(float(getattr(p, 'width', 0) or 0), .1524)
            points = list(p.points) if hasattr(p, 'points') else [p.a,p.b]
            if len(points)<2 or len(set(points))<2:
                continue
            if occupied and getattr(p,'closed',False) and len(points)>=3:
                area = Polygon(points)
                if area.is_valid and area.area>0:
                    shapes.append(area.buffer(width/2))
                    continue
            if getattr(p,'closed',False) and points[0]!=points[-1]:
                points.append(points[0])
            shapes.append(LineString(points).buffer(width/2))
        return unary_union(shapes)
    symbols={i.uid:i for i in doc.items if i.kind=='symbol'}
    powers={uid for uid,s in symbols.items() if (s.ref or '').startswith(('#PWR','#FLG'))
            or str(s.meta.get('lib_id','')).startswith('power:')}
    graphics=[i for i in doc.items if i.kind=='graphic' and i.parent in symbols and not i.hidden]
    visible_pins=[i for i in doc.items if i.kind=='pin' and not i.hidden]
    by_parent=defaultdict(list)
    for g in graphics:
        by_parent[g.parent].append(ink(g,occupied=g.parent not in powers))
    shapes={uid:unary_union(parts) for uid,parts in by_parent.items()}
    anchors={uid:Point(symbols[uid].meta['origin']) for uid in powers if symbols[uid].meta.get('origin')}
    # Native library power terminals generally have zero-length hidden pins.
    # Prefer the actual pin endpoint when available rather than the origin.
    for p in doc.items:
        if p.kind=='pin' and p.parent in powers and p.meta.get('endpoint'):
            anchors[p.parent]=Point(p.meta['endpoint'])
    wires=[(w,ink(w)) for w in doc.items if w.kind=='wire' and not w.hidden]
    pins=[(p,ink(p)) for p in visible_pins if p.parent not in powers]
    borders=[(g,ink(g)) for g in doc.items if g.kind=='graphic' and not g.parent
             and g.meta.get('shape')=='rectangle' and not g.hidden]
    # A wire belongs to a net, not an exclusive visual routing corridor.
    # Measure against the actual body ink of *all* components, including
    # the one whose pin is electrically connected to that wire.
    if clearance_warnings is not None:
        zero_contacts=defaultdict(list)
        for p in visible_pins:
            a=p.meta.get('endpoint'); b=p.meta.get('body_end')
            if a and b and math.dist(a,b)<1e-6:
                zero_contacts[p.parent].append(Point(a))
        def warn(uid,w,shape,wire):
            if shape.is_empty or wire.is_empty:
                return
            d=shape.distance(wire)
            if d<1.27:
                clearance_warnings.append({'code':'VISUAL_CLEARANCE','sheet':sheet,
                    'items':[uid,w.uid],'clearance_mm':round(d,3),'target_mm':1.27})
        for uid,shape in shapes.items():
            if shape.is_empty:
                continue
            contacts=[anchors[uid]] if uid in anchors else zero_contacts[uid]
            for w,wire in wires:
                # A straight outward escape from the actual connected pin
                # is valid even if the native pin is shorter than one grid.
                direct=False
                for pin in visible_pins:
                    a=pin.meta.get('endpoint'); b=pin.meta.get('body_end')
                    if pin.parent!=uid or not a or not b or math.dist(a,b)<1e-6: continue
                    out=(a[0]-b[0],a[1]-b[1])
                    for seg in w.prims:
                        if not hasattr(seg,'a'): continue
                        for start,end in ((seg.a,seg.b),(seg.b,seg.a)):
                            if math.dist(start,a)>1e-5: continue
                            v=(end[0]-a[0],end[1]-a[1])
                            if v[0]*out[0]+v[1]*out[1]>0 and abs(v[0]*out[1]-v[1]*out[0])<1e-5: direct=True
                if not direct and not any(wire.distance(p)<.08 for p in contacts):
                    warn(uid,w,shape,wire)
        from shapely.geometry import box as shape_box
        for field in (i for i in doc.items if i.kind in ('field','text') and i.parent in symbols and i.meta.get('field') and not i.hidden and i.text):
            shape=shape_box(*field.box.rounded(6))
            for w,wire in wires:
                warn(field.uid,w,shape,wire)
    # Remove a small contact disk only for the actual terminal anchor.
    # The radius allows line thickness, not a grid-sized geometric waiver.
    for uid in sorted(powers):
        shape=shapes.get(uid)
        if shape is None or shape.is_empty:
            continue
        anchor=anchors.get(uid)
        glyph=shape.difference(anchor.buffer(.23)) if anchor is not None else shape
        for other,body in shapes.items():
            if uid==other or (other in powers and other<uid):
                continue
            # Do not suppress overlapping power glyphs even when they share a net.
            if glyph.intersection(body).area>.002:
                code='TERMINAL_TERMINAL' if other in powers else 'TERMINAL_BODY'
                add(code,sheet,'Power/ground/flag graphics overlap another symbol.',items=[uid,other])
        for p,body in pins:
            if glyph.intersection(body).area>.002:
                add('TERMINAL_PIN',sheet,'Power/ground/flag graphics overlap a pin away from the contact.',items=[uid,p.uid])
        for w,body in wires:
            if glyph.intersection(body).area>.002:
                add('WIRE_TERMINAL',sheet,'Wire traverses power/ground/flag graphics beyond its contact.',items=[uid,w.uid])
        for border,body in borders:
            if shape.intersection(body).area>.002:
                add('TERMINAL_BLOCK_BORDER',sheet,'Power/ground/flag graphics cross a drawing rectangle.',items=[uid,border.uid])


def drafting_geometry_findings(doc, sheet, add):
    """Blocking, native visible geometry rules, independent of block records."""
    from shapely.geometry import LineString, box as shape_box
    from shapely.ops import unary_union
    def rect(item):
        return shape_box(*item.box.rounded(6))
    def strokes(item):
        parts=[]
        for p in item.prims:
            pts=list(p.points) if hasattr(p,'points') else [p.a,p.b]
            if len(set(pts))<2: continue
            if getattr(p,'closed',False) and pts[0]!=pts[-1]: pts.append(pts[0])
            parts.append(LineString(pts).buffer(max(float(getattr(p,'width',0) or 0),.1524)/2))
        return unary_union(parts)
    visible=[i for i in doc.items if not i.hidden]
    frames=[i for i in visible if i.kind=='graphic' and not i.parent
            and i.meta.get('shape')=='rectangle' and i.meta.get('stroke_type')=='dash'
            and i.meta.get('fill_type')=='none']
    texts=[i for i in visible if i.kind in rules.TEXT_KINDS and i.text]
    labels=[i for i in texts if i.kind in ('label','global_label','hierarchical_label')]
    wires=[(i,strokes(i)) for i in visible if i.kind in ('wire','bus')]
    for i,label in enumerate(labels):
        ink=rect(label)
        for wire,stroke in wires:
            # The electrical anchor may touch the wire, but the text itself
            # must never be traversed, including by the label's own net.
            if ink.intersection(stroke).area>.002:
                add('LABEL_WIRE_COLLISION',sheet,'Wire stroke covers visible label text; move the label to a clear stub.',items=[label.uid,wire.uid])
        for other in labels[i+1:]:
            if ink.intersection(rect(other)).area>.002:
                add('LABEL_LABEL_COLLISION',sheet,'Visible net label text overlaps another label.',items=[label.uid,other.uid])
    bodies=defaultdict(list)
    for i in visible:
        if i.kind=='graphic' and i.parent: bodies[i.parent].append(i)
    for frame in frames:
        outline=rect(frame).boundary
        # Include the actual frame stroke and half a grid of clear whitespace.
        # The one-grid margin remains a preferred drafting target.
        clearance=.635
        border=outline.buffer(clearance)
        for item in visible:
            if item.uid==frame.uid or item.kind=='symbol': continue
            if item.kind=='graphic' and not item.parent: continue
            if item.kind in rules.TEXT_KINDS and item.text:
                if border.intersects(rect(item)):
                    add('TEXT_BLOCK_CLEARANCE',sheet,'Text/field is too close to or crosses a functional block frame.',items=[item.uid,frame.uid],target_mm=clearance)
            elif item.kind=='graphic' and item.parent:
                # Closed bodies cannot straddle the boundary, including
                # when the boundary passes through the empty fill interior.
                if border.intersects(rect(item)):
                    add('SYMBOL_BLOCK_CLEARANCE',sheet,'Symbol body crosses or crowds a functional block frame.',items=[item.parent,frame.uid],target_mm=clearance)
            elif item.kind in ('pin','wire','bus','junction','no_connect'):
                # Functional blocks on the same sheet communicate by labels;
                # visible routed geometry must stay clear of the frame.
                ink=strokes(item) if item.prims else rect(item)
                if border.intersects(ink):
                    add('GEOMETRY_BLOCK_CLEARANCE',sheet,'Pin, wire or marker crosses or crowds a functional block frame.',items=[item.uid,frame.uid],target_mm=clearance)
        interior=rect(frame).buffer(-clearance)
        for parent,graphics in bodies.items():
            if not graphics or not all(interior.covers(rect(g)) for g in graphics): continue
            for field in (i for i in texts if i.parent==parent and i.kind in ('field','text') and i.meta.get('field')):
                if not interior.covers(rect(field)):
                    add('FIELD_OUTSIDE_BLOCK',sheet,'A component field must remain inside the frame containing its symbol.',items=[field.uid,frame.uid])
    

def diagonal_wiring_findings(root, resolved, scopes, add):
    """Allow only a compact, unjoined, complementary TX/RX X."""
    from shapely.geometry import LineString, Point
    def serial_name(name):
        m=re.match(r'^(.*?)(?:^|[_/.-])(TXD?|RXD?)([0-9]*)(?=$|[_/.-])(.*)
    """Use measured native lint and actual symbol primitives, not SVG claims."""
    from shapely.geometry import LineString, Polygon, box as shape_box
    doc_paths = {doc.name: Path(doc.path).resolve().relative_to(root.parent).as_posix() for doc in scene.docs}
    if len(doc_paths)!=len(scene.docs):
        add('INCOMPLETE_GEOMETRY','','Duplicate native sheet display names; use distinct names for unambiguous review.')
    rules.lint(scene, rules.Options(max_findings=100000))
    for f in scene.findings:
        if f.severity=='error' or f.rule in ('SCH-TEXT-TEXT','SCH-TEXT-GRAPHIC','SCH-TEXT-PIN','SCH-TEXT-SHEET','SCH-SYMBOL-SYMBOL'):
            add(f.rule,doc_paths.get(f.doc,f.doc),f.message,items=f.uids,box=list(f.box.rounded(3)))
    for doc in scene.docs:
        sheet=doc_paths[doc.name]
        terminal_geometry_findings(doc,sheet,add,clearance_warnings)
        drafting_geometry_findings(doc,sheet,add)
        wire_segments=[(w,p) for w in doc.items if w.kind=='wire' for p in w.prims]
        for pin in [p for p in doc.items if p.kind=='pin' and not p.hidden]:
            from .geom import dist_point_seg
            a=pin.meta.get('endpoint'); b=pin.meta.get('body_end')
            if not a or not b or math.dist(a,b)<.01: continue
            out=(a[0]-b[0],a[1]-b[1])
            arms=[]
            for w,seg in wire_segments:
                if dist_point_seg(a,seg)<1e-5:
                    arms.extend((w,(q[0]-a[0],q[1]-a[1])) for q in (seg.a,seg.b) if math.dist(a,q)>1e-5)
            if not arms: continue
            if any(v[0]*out[0]+v[1]*out[1]<-1e-5 for _,v in arms):
                add('PIN_BACKWARD',sheet,'Wire leaves a pin toward its body.',items=[pin.uid,*[w.uid for w,v in arms if v[0]*out[0]+v[1]*out[1]<-1e-5]])
            elif not any(v[0]*out[0]+v[1]*out[1]>1e-5 and abs(v[0]*out[1]-v[1]*out[0])<1e-5 for _,v in arms):
                add('PIN_NO_STRAIGHT_ESCAPE',sheet,'Wire has no straight outward pin escape.',items=[pin.uid])
        texts=[i for i in doc.items if i.kind in rules.TEXT_KINDS and not i.hidden and i.text]
        symbols={i.uid:i for i in doc.items if i.kind=='symbol'}
        for graphic in [g for g in doc.items if g.kind=='graphic' and g.parent]:
            for poly in graphic.prims:
                if not getattr(poly,'closed',False) or len(poly.points)<3: continue
                body=Polygon(poly.points)
                if not body.is_valid: continue
                interior=body.buffer(-.04)
                if interior.is_empty: continue
                for text in texts:
                    if text.parent != graphic.parent and graphic.box.intersects(text.box) and interior.intersection(shape_box(*text.box.rounded(6))).area > .04:
                        add('TEXT_FOREIGN_BODY',sheet,'Text overlaps the body of another symbol.',items=[text.uid,graphic.parent])
                    if text.parent==graphic.parent and text.meta.get('field') in ('Reference','Value') and interior.intersection(shape_box(*text.box.rounded(6))).area>.04:
                        symbol=symbols.get(graphic.parent)
                        x0,y0,x1,y1=body.bounds
                        allowed=(text.meta.get('field')=='Value' and symbol is not None and
                                 re.search(r'(?:^|:)R(?:_Small)?
                for w,seg in wire_segments:
                    if graphic.box.intersects(seg.box) and interior.intersection(LineString([seg.a,seg.b])).length>.04:
                        add('WIRE_BODY',sheet,'Wire traverses the interior of symbol graphics.',items=[w.uid,graphic.parent])
        candidates=[b for b in blocks if b['sheet']==sheet]
        free=[i for i in doc.items if i.kind=='text' and not i.parent and not i.hidden and nonempty(i.text)]
        frames=[i for i in doc.items if i.kind=='graphic' and not i.parent and i.meta.get('shape')=='rectangle']
        used_frames = set()
        for b in candidates:
            title=b.get('title')
            if not nonempty(title): continue
            titles=[i for i in free if i.text==title]
            if len(candidates)==1:
                if not titles and doc.meta.get('title')!=title:
                    add('BLOCK_TITLE',sheet,f'Add native block or sheet title: {title}.')
                if not any(i.text!=title for i in free):
                    add('BLOCK_NOTE',sheet,f'Add a concise native engineering note for {title}.')
                continue
            members=[i for i in doc.items if i.kind=='symbol' and i.ref in b['refs']]
            foreign=[i for i in doc.items if i.kind=='symbol' and i.ref not in b['refs']
                     and any(i.ref in other['refs'] for other in candidates if other is not b)]
            matches=[f for f in frames if members and all(f.box.contains(i.box) for i in members)
                     and any(f.box.contains(t.box) for t in titles)]
            if not matches:
                add('BLOCK_FRAME',sheet,f'{title}: distinct groups need a native fitted frame enclosing their symbols and title.'); continue
            dashed=[f for f in matches if f.meta.get('stroke_type')=='dash' and f.meta.get('fill_type')=='none']
            if not dashed:
                add('BLOCK_FRAME_STYLE',sheet,f'{title}: use an unfilled rectangle with dashed stroke.'); continue
            separate=[f for f in dashed if f.uid not in used_frames and not any(f.box.intersects(i.box) for i in foreign)]
            if len(separate)!=1:
                add('BLOCK_FRAME',sheet,f'{title}: require one distinct dashed frame without other blocks\' components.'); continue
            frame=separate[0]
            used_frames.add(frame.uid)
            if not any(i.text!=title and i.text not in {other.get('title') for other in candidates}
                       and frame.box.contains(i.box) for i in free):
                add('BLOCK_NOTE',sheet,f'{title}: add a native note inside its frame.')


def inspect_reference(input_path, sheet=None, refs=()):
    """Bounded geometry extraction from an actual local native reference.

    Returns native symbol pin arrangement, actual placed pins and local wire
    geometry for selected references. No re-authoring or compatibility claim.
    """
    root, _, resolved, scopes=native(input_path)
    matches=[scope for scope,(file,_) in scopes.items() if file.relative_to(root.parent).as_posix()==(sheet or root.name)]
    if len(matches)!=1:
        raise ValueError('select one distinct native sheet filename; repeated instances need separate inspection')
    scope=matches[0]
    selected=[s for s in resolved.symbols if s.sheet==scope and ordinary(s) and (not refs or s.reference in refs)]
    if not selected or (refs and set(refs)-{s.reference for s in selected}):
        raise ValueError('no matching symbol reference on selected sheet')
    if not refs and len(selected)>12:
        raise ValueError('select up to 12 symbol references with --ref; avoid dumping a full schematic')
    if len(selected)>12:
        raise ValueError('select at most 12 symbol units at a time')
    file,tree=scopes[scope]
    resolver=conn.Resolver(file,root.stem)
    definitions=resolver.symbol_library(tree)
    mm=lambda p:[v/1e6 for v in p]
    output=[]; keys={p.key for s in selected for p in s.pins}
    for s in selected:
        lib=resolver.resolve_library_symbol(s.lib_id,definitions,scope)
        if lib is None: raise ValueError(f'embedded symbol missing: {s.lib_id}')
        pin_defs=[]
        for unit in sexpr.child_all(lib,'symbol'):
            for pin in sexpr.child_all(unit,'pin'):
                pin_defs.append({'group':unit[1],'number':sexpr.value(pin,'number',''),'name':sexpr.value(pin,'name',''),
                                 'type':pin[1],'at':sexpr.floats(pin,'at'),'length_mm':float(sexpr.value(pin,'length',0))})
        output.append({'ref':s.reference,'value':s.value,'lib_id':s.lib_id,'unit':s.unit,'at_mm':mm(s.at),'angle':s.angle,'mirror':s.mirror,
                       'library_pin_arrangement_y_up':pin_defs,
                       'placed_pins':[{'number':p.number,'name':p.name,'at_mm':mm(p.at)} for p in s.pins]})
    nets=[]
    for net in resolved.nets:
        if not any(p.key in keys for p in net.pins): continue
        nets.append({'name':net.name,'pins':[p.display for p in net.pins if p.sheet==scope],
                     'wires_mm':[[mm(w.a),mm(w.b)] for w in net.wires if w.sheet==scope]})
    return {'schema':'kicad-scene-native-reference/1','sheet':file.relative_to(root.parent).as_posix(),'sha256':hash_file(file),
            'symbols':output,'nets':nets,'unsupported':sorted(set(resolved.unsupported+resolver.unsupported)),
            'note':'Native reference geometry only. Verify exact part, pin functions, package, conditions and reuse permissions.'}


def root_quality(root, resolved, scopes, data, add):
    """Native root organization gate; independent of authoring reports."""
    from shapely.geometry import LineString, box
    scope=resolved.root_scope
    tree=scopes[scope][1]
    children=sexpr.child_all(tree,'sheet')
    if not children:
        return {'applicable':False}
    paper=str(sexpr.value(tree,'paper','A4'))
    meta=data.get('root_overview',{}) if isinstance(data,dict) else {}
    if not isinstance(meta,dict): meta={}
    if paper!='A4' and (paper not in ('A3','A2') or not all(nonempty(meta.get(k)) for k in ('paper_reason','paper_evidence')) or meta.get('paper')!=paper):
        add('ROOT_PAPER',root.name,'Start on A4; larger paper requires specific recorded comparison and evidence for this paper.',paper=paper)
    # Text must be present in native root, not just a JSON claim.
    native_text=defaultdict(list)
    for t in sexpr.child_all(tree,'text'):
        if len(t)<2 or sexpr.flag(t,'hide'): continue
        effects=sexpr.child(t,'effects')
        if effects is None or sexpr.flag(effects,'hide'): continue
        font=sexpr.child(effects,'font')
        size=sexpr.floats(font,'size') if font else []
        if size: native_text[str(t[1])].append(min(size))
    title=str(sexpr.value(sexpr.child(tree,'title_block') or [],'title',''))
    desc=meta.get('description')
    specs=meta.get('specifications')
    if not title.strip() or max(native_text.get(title,[0]))<2:
        add('ROOT_TITLE',root.name,'Add prominent native project title (at least 2 mm) matching the standard title block.')
    if not nonempty(desc) or desc==title or max(native_text.get(desc,[0]))<1:
        add('ROOT_DESCRIPTION',root.name,'Record the project description and include the exact text on the native root at readable size.')
    if not isinstance(specs,list) or not specs or any(not nonempty(s) or s in (title,desc) or max(native_text.get(s,[0]))<1 for s in specs):
        add('ROOT_SPECIFICATIONS',root.name,'Record actual key specification lines and include the exact text on the native root at readable size.')
    rects=[]
    for child in children:
        at=sexpr.floats(child,'at'); size=sexpr.floats(child,'size')
        if len(at)<2 or len(size)<2 or min(size[:2])<=0: continue
        rects.append((str(sexpr.value(child,'uuid','')),conn.prop(child,'Sheetname'),(at[0],at[1],at[0]+size[0],at[1]+size[1])))
    def axes(b):
        return ((b[0],(b[0]+b[2])/2,b[2]),(b[1],(b[1]+b[3])/2,b[3]))
    def aligned(a,b):
        return any(abs(x-y)<=2.54 for u,v in zip(axes(a),axes(b)) for x,y in zip(u,v))
    for i,(uid,name,a) in enumerate(rects):
        others=[b for j,(_,_,b) in enumerate(rects) if i!=j]
        for other,other_name,b in rects[i+1:]:
            if box(*a).intersection(box(*b)).area>0:
                add('ROOT_SHEET_OVERLAP',root.name,'Root subsystem boxes overlap.',items=[uid,other])
        if len(rects)>=3 and others:
            if not any(aligned(a,b) for b in others):
                add('ROOT_SHEET_ALIGNMENT',root.name,f'{name}: align a sheet edge or centerline with a related row/column.',target=name,items=[uid])
            gap=min(box(*a).distance(box(*b)) for b in others)
            if gap>45:
                add('ROOT_SHEET_SPACING',root.name,f'{name}: isolated subsystem; reduce avoidable whitespace.',target=name,items=[uid],gap_mm=round(gap,3))
    segments=[]; detours=[]; direct_lengths=[]; bends=0; linked=0
    for net in resolved.all_nets:
        ports=[l for l in net.labels if l.kind=='sheet' and l.sheet==scope and not l.bus]
        ws=[w for w in net.wires if w.sheet==scope and not w.bus]
        if not ws: continue
        lines=[LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)]) for w in ws if w.a!=w.b]
        segments.extend((net.name,w,LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)])) for w in ws if w.a!=w.b)
        if len(ports)>=2: linked+=1
        if len(ports)!=2 or ports[0].child_sheet==ports[1].child_sheet: continue
        a,b=(p.at for p in ports)
        direct=sum(abs(x-y) for x,y in zip(a,b))/1e6
        length=sum(l.length for l in lines)
        direct_lengths.append(direct)
        # Length vs Manhattan baseline; splitting segments cannot game it.
        if length>direct*1.5 and length-direct>15:
            detours.append(net.name)
            add('ROOT_WIRE_DETOUR',root.name,f'{net.name}: excessive routed length; reorder ports or rearrange subsystems.',target=net.name,length_mm=round(length,3),direct_mm=round(direct,3))
        if direct>75:
            add('ROOT_LONG_INTERFACE',root.name,f'{net.name}: distant subsystem ports; try a more compact arrangement.',target=net.name,direct_mm=round(direct,3))
        arms=defaultdict(set)
        for w in ws:
            if w.a==w.b: continue
            direction=(w.a[0]!=w.b[0],w.a[1]!=w.b[1])
            for p in (w.a,w.b): arms[p].add(direction)
        n=sum(len(d)>1 for d in arms.values()); bends+=n
        if n>4:
            add('ROOT_WIRE_BENDS',root.name,f'{net.name}: simplify the interface route.',target=net.name,bends=n)
    crossings=set()
    for i,(name,w,a) in enumerate(segments):
        for other,v,b in segments[i+1:]:
            if name==other: continue
            if a.crosses(b):
                p=a.intersection(b)
                crossings.add((round(p.x,6),round(p.y,6)))
    limit=max(1,linked//4)
    if len(crossings)>limit:
        add('ROOT_WIRE_CROSSINGS',root.name,'Too many interconnect crossings; reorder facing ports and place related sheets closer.',count=len(crossings),limit=limit,points_mm=sorted([list(p) for p in crossings]))
    return {'applicable':True,'paper':paper,'child_sheets':len(children),'wire_length_mm':round(sum(l.length for _,_,l in segments),3),'crossings':len(crossings),'crossing_limit':limit,'two_port_bends':bends,'detours':sorted(detours),'longest_direct_mm':round(max(direct_lengths,default=0),3)}


def audit(input_path, references):
    root,config,resolved,scopes=native(input_path)
    findings=[]
    def add(code,sheet,message,**details):
        findings.append({'code':code,'sheet':sheet,'message':message,**details})
    refs=Path(references)
    if refs.is_file():
        try: data=json.loads(refs.read_text(encoding='utf-8'))
        except (ValueError,OSError): data=None
    else: data=None
    inv=inventories(root,resolved,scopes)
    if not inv:
        add('EMPTY_SCHEMATIC','','No ordinary components in the hierarchy.')
    blocks,exceptions=validate_references(data,inv,add)
    stats=graph_findings(root,resolved,scopes,add,blocks)
    organization=root_quality(root,resolved,scopes,data,add)
    diagonal_wiring_findings(root,resolved,scopes,add)
    scene=sch.load(config if config.suffix=='.kicad_pro' else root)
    for error in scene.errors: add('INCOMPLETE_GEOMETRY','',error)
    clearance_warnings=[]
    geometry_findings(scene,root,blocks,add,clearance_warnings)
    electrical=erc.check(config if config.suffix=='.kicad_pro' else root)
    if erc.exit_code(electrical,True):
        add('ERC_FAILED','','Strict native-file ERC is not clear.',status=electrical['status'],findings=len(electrical['findings']),unsupported=electrical['unsupported'])
    accepted=[]; remaining=[]; used=set()
    instance_counts=defaultdict(int)
    for file,_ in scopes.values(): instance_counts[file.relative_to(root.parent).as_posix()]+=1
    for f in findings:
        key=(f['code'],f['sheet'],f.get('target'),f.get('scope',''))
        if key not in exceptions and instance_counts[f['sheet']]==1:
            key=(*key[:3],'')
        if key in exceptions:
            accepted.append({**f,'exception':exceptions[key]});used.add(key)
        else: remaining.append(f)
    for key in sorted(set(exceptions)-used):
        remaining.append({'code':'STALE_EXCEPTION','sheet':key[1],'message':f'Exception no longer matches a finding: {key[0]} {key[2]}'})
    files=sorted({file for file,_ in scopes.values()})
    return {'schema':REPORT,'status':'pass' if not remaining else 'fail','root':root.name,
            'sources':{p.relative_to(root.parent).as_posix():hash_file(p) for p in files},
            'config_sha256':hash_file(config) if config!=root else None,
            'references_sha256':hash_file(refs) if refs.is_file() else None,
            'sheets':[{'sheet':scopes[scope][0].relative_to(root.parent).as_posix(),'scope':scope,**value} for scope,value in sorted(stats.items())],
            'root_quality':organization,'findings':remaining,'exceptions':accepted,'clearance_warnings':clearance_warnings,'erc':{'status':electrical['status'],'findings':len(electrical['findings'])},
            'limitations':'Structural reference attestations and conservative native geometry/topology checks; not proof of reference fidelity, circuit function, or human visual approval.'}


def emit(value,output=None):
    text=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    if output:
        path=Path(output); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text,encoding='utf-8')
    else: print(text,end='')


def cli(args):
    try:
        if args.command=='schematic-reference':
            if args.output and Path(args.output).suffix.lower()!='.json':
                raise ValueError('reference output must be a .json file')
            emit(inspect_reference(args.input,args.sheet,args.ref),args.output);return 0
        if args.output and Path(args.output).suffix.lower()!='.json':
            raise ValueError('schematic audit output must be a .json file')
        if args.template:
            if args.output and Path(args.output).exists():
                raise ValueError('refusing to overwrite an existing reference record')
            emit(template(args.input),args.output);return 0
        result=audit(args.input,args.references)
        emit(result,args.output)
        if args.output:
            counts=defaultdict(int)
            for f in result['findings']: counts[f['code']]+=1
            print(f"Schematic audit {result['status']}: {len(result['findings'])} blocking, {len(result['exceptions'])} justified exceptions; report {args.output}")
            for code,count in sorted(counts.items()): print(f'  {code}: {count}')
        return 0 if result['status']=='pass' else 1
    except OSError as exc:
        raise ValueError(str(exc)) from exc


def add_parsers(sub):
    p=sub.add_parser('schematic-audit',help='independent reference-aware native schematic composition approval check')
    p.add_argument('input');p.add_argument('--references',default='docs/schematic-references.json')
    p.add_argument('--template',action='store_true',help='generate empty reference-record template (does not qualify design)')
    p.add_argument('-o','--output');p.set_defaults(func=cli)
    p=sub.add_parser('schematic-reference',help='inspect actual native reference pin arrangement and local wire geometry')
    p.add_argument('input');p.add_argument('--sheet',help='native sheet path relative to root');p.add_argument('--ref',action='append',default=[])
    p.add_argument('-o','--output');p.set_defaults(func=cli)
, name.upper())
        return (m[2][0], m[1]+':'+m[3]+m[4]) if m else None
    def short45(w):
        dx,dy=(abs(a-b) for a,b in zip(w.a,w.b))
        return 0<dx<=5080000 and dx==dy
    nets={}
    for net in resolved.all_nets:
        names={serial_name(n) for n in [net.name,*net.driver_names]}-{None}
        for w in net.wires:
            nets[w.sheet,w.uuid]=(net.root,names)
    by_scope=defaultdict(list)
    for w in resolved.wires:
        if not w.bus: by_scope[w.sheet].append(w)
    for scope,ws in by_scope.items():
        sheet=scopes[scope][0].relative_to(root.parent).as_posix()
        lines=[LineString([w.a,w.b]) for w in ws]
        sites=[p.at for p in resolved.pins if p.sheet==scope]+[p.at for p in resolved.labels if p.sheet==scope]+[p.at for p in resolved.no_connects if p.sheet==scope]+[p for s,p,_ in resolved.junctions if s==scope]
        for i,w in enumerate(ws):
            if w.a[0]==w.b[0] or w.a[1]==w.b[1]: continue
            line=lines[i]
            peers=[j for j,l in enumerate(lines) if j!=i and line.crosses(l)]
            valid=False
            if short45(w) and len(peers)==1:
                j=peers[0];v=ws[j];other=lines[j];p=line.intersection(other)
                a=nets.get((scope,w.uuid));b=nets.get((scope,v.uuid))
                valid=(short45(v) and line.bounds==other.bounds and a is not None and b is not None and
                       a[0]!=b[0] and any(x[0]!=y[0] and x[1]==y[1] for x in a[1] for y in b[1]) and
                       not any(p.equals(Point(q)) for q in sites) and
                       not any(l.intersects(p) for k,l in enumerate(lines) if k not in (i,j)))
            if not valid:
                add('DIAGONAL_WIRE',sheet,'Use orthogonal schematic wiring; diagonals are reserved for a short unjoined TX/RX crossover.',items=[w.uuid],scope=scope)


def geometry_findings(scene, root, blocks, add, clearance_warnings=None):
    """Use measured native lint and actual symbol primitives, not SVG claims."""
    from shapely.geometry import LineString, Polygon, box as shape_box
    doc_paths = {doc.name: Path(doc.path).resolve().relative_to(root.parent).as_posix() for doc in scene.docs}
    if len(doc_paths)!=len(scene.docs):
        add('INCOMPLETE_GEOMETRY','','Duplicate native sheet display names; use distinct names for unambiguous review.')
    rules.lint(scene, rules.Options(max_findings=100000))
    for f in scene.findings:
        if f.severity=='error' or f.rule in ('SCH-TEXT-TEXT','SCH-TEXT-GRAPHIC','SCH-TEXT-PIN','SCH-TEXT-SHEET','SCH-SYMBOL-SYMBOL'):
            add(f.rule,doc_paths.get(f.doc,f.doc),f.message,items=f.uids,box=list(f.box.rounded(3)))
    for doc in scene.docs:
        sheet=doc_paths[doc.name]
        terminal_geometry_findings(doc,sheet,add,clearance_warnings)
        drafting_geometry_findings(doc,sheet,add)
        wire_segments=[(w,p) for w in doc.items if w.kind=='wire' for p in w.prims]
        for pin in [p for p in doc.items if p.kind=='pin' and not p.hidden]:
            from .geom import dist_point_seg
            a=pin.meta.get('endpoint'); b=pin.meta.get('body_end')
            if not a or not b or math.dist(a,b)<.01: continue
            out=(a[0]-b[0],a[1]-b[1])
            arms=[]
            for w,seg in wire_segments:
                if dist_point_seg(a,seg)<1e-5:
                    arms.extend((w,(q[0]-a[0],q[1]-a[1])) for q in (seg.a,seg.b) if math.dist(a,q)>1e-5)
            if not arms: continue
            if any(v[0]*out[0]+v[1]*out[1]<-1e-5 for _,v in arms):
                add('PIN_BACKWARD',sheet,'Wire leaves a pin toward its body.',items=[pin.uid,*[w.uid for w,v in arms if v[0]*out[0]+v[1]*out[1]<-1e-5]])
            elif not any(v[0]*out[0]+v[1]*out[1]>1e-5 and abs(v[0]*out[1]-v[1]*out[0])<1e-5 for _,v in arms):
                add('PIN_NO_STRAIGHT_ESCAPE',sheet,'Wire has no straight outward pin escape.',items=[pin.uid])
        texts=[i for i in doc.items if i.kind in rules.TEXT_KINDS and not i.hidden and i.text]
        for graphic in [g for g in doc.items if g.kind=='graphic' and g.parent]:
            for poly in graphic.prims:
                if not getattr(poly,'closed',False) or len(poly.points)<3: continue
                body=Polygon(poly.points)
                if not body.is_valid: continue
                interior=body.buffer(-.04)
                if interior.is_empty: continue
                for text in texts:
                    if text.parent != graphic.parent and graphic.box.intersects(text.box) and interior.intersection(shape_box(*text.box.rounded(6))).area > .04:
                        add('TEXT_FOREIGN_BODY',sheet,'Text overlaps the body of another symbol.',items=[text.uid,graphic.parent])
                for w,seg in wire_segments:
                    if graphic.box.intersects(seg.box) and interior.intersection(LineString([seg.a,seg.b])).length>.04:
                        add('WIRE_BODY',sheet,'Wire traverses the interior of symbol graphics.',items=[w.uid,graphic.parent])
        candidates=[b for b in blocks if b['sheet']==sheet]
        free=[i for i in doc.items if i.kind=='text' and not i.parent and not i.hidden and nonempty(i.text)]
        frames=[i for i in doc.items if i.kind=='graphic' and not i.parent and i.meta.get('shape')=='rectangle']
        used_frames = set()
        for b in candidates:
            title=b.get('title')
            if not nonempty(title): continue
            titles=[i for i in free if i.text==title]
            if len(candidates)==1:
                if not titles and doc.meta.get('title')!=title:
                    add('BLOCK_TITLE',sheet,f'Add native block or sheet title: {title}.')
                if not any(i.text!=title for i in free):
                    add('BLOCK_NOTE',sheet,f'Add a concise native engineering note for {title}.')
                continue
            members=[i for i in doc.items if i.kind=='symbol' and i.ref in b['refs']]
            foreign=[i for i in doc.items if i.kind=='symbol' and i.ref not in b['refs']
                     and any(i.ref in other['refs'] for other in candidates if other is not b)]
            matches=[f for f in frames if members and all(f.box.contains(i.box) for i in members)
                     and any(f.box.contains(t.box) for t in titles)]
            if not matches:
                add('BLOCK_FRAME',sheet,f'{title}: distinct groups need a native fitted frame enclosing their symbols and title.'); continue
            dashed=[f for f in matches if f.meta.get('stroke_type')=='dash' and f.meta.get('fill_type')=='none']
            if not dashed:
                add('BLOCK_FRAME_STYLE',sheet,f'{title}: use an unfilled rectangle with dashed stroke.'); continue
            separate=[f for f in dashed if f.uid not in used_frames and not any(f.box.intersects(i.box) for i in foreign)]
            if len(separate)!=1:
                add('BLOCK_FRAME',sheet,f'{title}: require one distinct dashed frame without other blocks\' components.'); continue
            frame=separate[0]
            used_frames.add(frame.uid)
            if not any(i.text!=title and i.text not in {other.get('title') for other in candidates}
                       and frame.box.contains(i.box) for i in free):
                add('BLOCK_NOTE',sheet,f'{title}: add a native note inside its frame.')


def inspect_reference(input_path, sheet=None, refs=()):
    """Bounded geometry extraction from an actual local native reference.

    Returns native symbol pin arrangement, actual placed pins and local wire
    geometry for selected references. No re-authoring or compatibility claim.
    """
    root, _, resolved, scopes=native(input_path)
    matches=[scope for scope,(file,_) in scopes.items() if file.relative_to(root.parent).as_posix()==(sheet or root.name)]
    if len(matches)!=1:
        raise ValueError('select one distinct native sheet filename; repeated instances need separate inspection')
    scope=matches[0]
    selected=[s for s in resolved.symbols if s.sheet==scope and ordinary(s) and (not refs or s.reference in refs)]
    if not selected or (refs and set(refs)-{s.reference for s in selected}):
        raise ValueError('no matching symbol reference on selected sheet')
    if not refs and len(selected)>12:
        raise ValueError('select up to 12 symbol references with --ref; avoid dumping a full schematic')
    if len(selected)>12:
        raise ValueError('select at most 12 symbol units at a time')
    file,tree=scopes[scope]
    resolver=conn.Resolver(file,root.stem)
    definitions=resolver.symbol_library(tree)
    mm=lambda p:[v/1e6 for v in p]
    output=[]; keys={p.key for s in selected for p in s.pins}
    for s in selected:
        lib=resolver.resolve_library_symbol(s.lib_id,definitions,scope)
        if lib is None: raise ValueError(f'embedded symbol missing: {s.lib_id}')
        pin_defs=[]
        for unit in sexpr.child_all(lib,'symbol'):
            for pin in sexpr.child_all(unit,'pin'):
                pin_defs.append({'group':unit[1],'number':sexpr.value(pin,'number',''),'name':sexpr.value(pin,'name',''),
                                 'type':pin[1],'at':sexpr.floats(pin,'at'),'length_mm':float(sexpr.value(pin,'length',0))})
        output.append({'ref':s.reference,'value':s.value,'lib_id':s.lib_id,'unit':s.unit,'at_mm':mm(s.at),'angle':s.angle,'mirror':s.mirror,
                       'library_pin_arrangement_y_up':pin_defs,
                       'placed_pins':[{'number':p.number,'name':p.name,'at_mm':mm(p.at)} for p in s.pins]})
    nets=[]
    for net in resolved.nets:
        if not any(p.key in keys for p in net.pins): continue
        nets.append({'name':net.name,'pins':[p.display for p in net.pins if p.sheet==scope],
                     'wires_mm':[[mm(w.a),mm(w.b)] for w in net.wires if w.sheet==scope]})
    return {'schema':'kicad-scene-native-reference/1','sheet':file.relative_to(root.parent).as_posix(),'sha256':hash_file(file),
            'symbols':output,'nets':nets,'unsupported':sorted(set(resolved.unsupported+resolver.unsupported)),
            'note':'Native reference geometry only. Verify exact part, pin functions, package, conditions and reuse permissions.'}


def root_quality(root, resolved, scopes, data, add):
    """Native root organization gate; independent of authoring reports."""
    from shapely.geometry import LineString, box
    scope=resolved.root_scope
    tree=scopes[scope][1]
    children=sexpr.child_all(tree,'sheet')
    if not children:
        return {'applicable':False}
    paper=str(sexpr.value(tree,'paper','A4'))
    meta=data.get('root_overview',{}) if isinstance(data,dict) else {}
    if not isinstance(meta,dict): meta={}
    if paper!='A4' and (paper not in ('A3','A2') or not all(nonempty(meta.get(k)) for k in ('paper_reason','paper_evidence')) or meta.get('paper')!=paper):
        add('ROOT_PAPER',root.name,'Start on A4; larger paper requires specific recorded comparison and evidence for this paper.',paper=paper)
    # Text must be present in native root, not just a JSON claim.
    native_text=defaultdict(list)
    for t in sexpr.child_all(tree,'text'):
        if len(t)<2 or sexpr.flag(t,'hide'): continue
        effects=sexpr.child(t,'effects')
        if effects is None or sexpr.flag(effects,'hide'): continue
        font=sexpr.child(effects,'font')
        size=sexpr.floats(font,'size') if font else []
        if size: native_text[str(t[1])].append(min(size))
    title=str(sexpr.value(sexpr.child(tree,'title_block') or [],'title',''))
    desc=meta.get('description')
    specs=meta.get('specifications')
    if not title.strip() or max(native_text.get(title,[0]))<2:
        add('ROOT_TITLE',root.name,'Add prominent native project title (at least 2 mm) matching the standard title block.')
    if not nonempty(desc) or desc==title or max(native_text.get(desc,[0]))<1:
        add('ROOT_DESCRIPTION',root.name,'Record the project description and include the exact text on the native root at readable size.')
    if not isinstance(specs,list) or not specs or any(not nonempty(s) or s in (title,desc) or max(native_text.get(s,[0]))<1 for s in specs):
        add('ROOT_SPECIFICATIONS',root.name,'Record actual key specification lines and include the exact text on the native root at readable size.')
    rects=[]
    for child in children:
        at=sexpr.floats(child,'at'); size=sexpr.floats(child,'size')
        if len(at)<2 or len(size)<2 or min(size[:2])<=0: continue
        rects.append((str(sexpr.value(child,'uuid','')),conn.prop(child,'Sheetname'),(at[0],at[1],at[0]+size[0],at[1]+size[1])))
    def axes(b):
        return ((b[0],(b[0]+b[2])/2,b[2]),(b[1],(b[1]+b[3])/2,b[3]))
    def aligned(a,b):
        return any(abs(x-y)<=2.54 for u,v in zip(axes(a),axes(b)) for x,y in zip(u,v))
    for i,(uid,name,a) in enumerate(rects):
        others=[b for j,(_,_,b) in enumerate(rects) if i!=j]
        for other,other_name,b in rects[i+1:]:
            if box(*a).intersection(box(*b)).area>0:
                add('ROOT_SHEET_OVERLAP',root.name,'Root subsystem boxes overlap.',items=[uid,other])
        if len(rects)>=3 and others:
            if not any(aligned(a,b) for b in others):
                add('ROOT_SHEET_ALIGNMENT',root.name,f'{name}: align a sheet edge or centerline with a related row/column.',target=name,items=[uid])
            gap=min(box(*a).distance(box(*b)) for b in others)
            if gap>45:
                add('ROOT_SHEET_SPACING',root.name,f'{name}: isolated subsystem; reduce avoidable whitespace.',target=name,items=[uid],gap_mm=round(gap,3))
    segments=[]; detours=[]; direct_lengths=[]; bends=0; linked=0
    for net in resolved.all_nets:
        ports=[l for l in net.labels if l.kind=='sheet' and l.sheet==scope and not l.bus]
        ws=[w for w in net.wires if w.sheet==scope and not w.bus]
        if not ws: continue
        lines=[LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)]) for w in ws if w.a!=w.b]
        segments.extend((net.name,w,LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)])) for w in ws if w.a!=w.b)
        if len(ports)>=2: linked+=1
        if len(ports)!=2 or ports[0].child_sheet==ports[1].child_sheet: continue
        a,b=(p.at for p in ports)
        direct=sum(abs(x-y) for x,y in zip(a,b))/1e6
        length=sum(l.length for l in lines)
        direct_lengths.append(direct)
        # Length vs Manhattan baseline; splitting segments cannot game it.
        if length>direct*1.5 and length-direct>15:
            detours.append(net.name)
            add('ROOT_WIRE_DETOUR',root.name,f'{net.name}: excessive routed length; reorder ports or rearrange subsystems.',target=net.name,length_mm=round(length,3),direct_mm=round(direct,3))
        if direct>75:
            add('ROOT_LONG_INTERFACE',root.name,f'{net.name}: distant subsystem ports; try a more compact arrangement.',target=net.name,direct_mm=round(direct,3))
        arms=defaultdict(set)
        for w in ws:
            if w.a==w.b: continue
            direction=(w.a[0]!=w.b[0],w.a[1]!=w.b[1])
            for p in (w.a,w.b): arms[p].add(direction)
        n=sum(len(d)>1 for d in arms.values()); bends+=n
        if n>4:
            add('ROOT_WIRE_BENDS',root.name,f'{net.name}: simplify the interface route.',target=net.name,bends=n)
    crossings=set()
    for i,(name,w,a) in enumerate(segments):
        for other,v,b in segments[i+1:]:
            if name==other: continue
            if a.crosses(b):
                p=a.intersection(b)
                crossings.add((round(p.x,6),round(p.y,6)))
    limit=max(1,linked//4)
    if len(crossings)>limit:
        add('ROOT_WIRE_CROSSINGS',root.name,'Too many interconnect crossings; reorder facing ports and place related sheets closer.',count=len(crossings),limit=limit,points_mm=sorted([list(p) for p in crossings]))
    return {'applicable':True,'paper':paper,'child_sheets':len(children),'wire_length_mm':round(sum(l.length for _,_,l in segments),3),'crossings':len(crossings),'crossing_limit':limit,'two_port_bends':bends,'detours':sorted(detours),'longest_direct_mm':round(max(direct_lengths,default=0),3)}


def audit(input_path, references):
    root,config,resolved,scopes=native(input_path)
    findings=[]
    def add(code,sheet,message,**details):
        findings.append({'code':code,'sheet':sheet,'message':message,**details})
    refs=Path(references)
    if refs.is_file():
        try: data=json.loads(refs.read_text(encoding='utf-8'))
        except (ValueError,OSError): data=None
    else: data=None
    inv=inventories(root,resolved,scopes)
    if not inv:
        add('EMPTY_SCHEMATIC','','No ordinary components in the hierarchy.')
    blocks,exceptions=validate_references(data,inv,add)
    stats=graph_findings(root,resolved,scopes,add,blocks)
    organization=root_quality(root,resolved,scopes,data,add)
    scene=sch.load(config if config.suffix=='.kicad_pro' else root)
    for error in scene.errors: add('INCOMPLETE_GEOMETRY','',error)
    clearance_warnings=[]
    geometry_findings(scene,root,blocks,add,clearance_warnings)
    electrical=erc.check(config if config.suffix=='.kicad_pro' else root)
    if erc.exit_code(electrical,True):
        add('ERC_FAILED','','Strict native-file ERC is not clear.',status=electrical['status'],findings=len(electrical['findings']),unsupported=electrical['unsupported'])
    accepted=[]; remaining=[]; used=set()
    instance_counts=defaultdict(int)
    for file,_ in scopes.values(): instance_counts[file.relative_to(root.parent).as_posix()]+=1
    for f in findings:
        key=(f['code'],f['sheet'],f.get('target'),f.get('scope',''))
        if key not in exceptions and instance_counts[f['sheet']]==1:
            key=(*key[:3],'')
        if key in exceptions:
            accepted.append({**f,'exception':exceptions[key]});used.add(key)
        else: remaining.append(f)
    for key in sorted(set(exceptions)-used):
        remaining.append({'code':'STALE_EXCEPTION','sheet':key[1],'message':f'Exception no longer matches a finding: {key[0]} {key[2]}'})
    files=sorted({file for file,_ in scopes.values()})
    return {'schema':REPORT,'status':'pass' if not remaining else 'fail','root':root.name,
            'sources':{p.relative_to(root.parent).as_posix():hash_file(p) for p in files},
            'config_sha256':hash_file(config) if config!=root else None,
            'references_sha256':hash_file(refs) if refs.is_file() else None,
            'sheets':[{'sheet':scopes[scope][0].relative_to(root.parent).as_posix(),'scope':scope,**value} for scope,value in sorted(stats.items())],
            'root_quality':organization,'findings':remaining,'exceptions':accepted,'clearance_warnings':clearance_warnings,'erc':{'status':electrical['status'],'findings':len(electrical['findings'])},
            'limitations':'Structural reference attestations and conservative native geometry/topology checks; not proof of reference fidelity, circuit function, or human visual approval.'}


def emit(value,output=None):
    text=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    if output:
        path=Path(output); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text,encoding='utf-8')
    else: print(text,end='')


def cli(args):
    try:
        if args.command=='schematic-reference':
            if args.output and Path(args.output).suffix.lower()!='.json':
                raise ValueError('reference output must be a .json file')
            emit(inspect_reference(args.input,args.sheet,args.ref),args.output);return 0
        if args.output and Path(args.output).suffix.lower()!='.json':
            raise ValueError('schematic audit output must be a .json file')
        if args.template:
            if args.output and Path(args.output).exists():
                raise ValueError('refusing to overwrite an existing reference record')
            emit(template(args.input),args.output);return 0
        result=audit(args.input,args.references)
        emit(result,args.output)
        if args.output:
            counts=defaultdict(int)
            for f in result['findings']: counts[f['code']]+=1
            print(f"Schematic audit {result['status']}: {len(result['findings'])} blocking, {len(result['exceptions'])} justified exceptions; report {args.output}")
            for code,count in sorted(counts.items()): print(f'  {code}: {count}')
        return 0 if result['status']=='pass' else 1
    except OSError as exc:
        raise ValueError(str(exc)) from exc


def add_parsers(sub):
    p=sub.add_parser('schematic-audit',help='independent reference-aware native schematic composition approval check')
    p.add_argument('input');p.add_argument('--references',default='docs/schematic-references.json')
    p.add_argument('--template',action='store_true',help='generate empty reference-record template (does not qualify design)')
    p.add_argument('-o','--output');p.set_defaults(func=cli)
    p=sub.add_parser('schematic-reference',help='inspect actual native reference pin arrangement and local wire geometry')
    p.add_argument('input');p.add_argument('--sheet',help='native sheet path relative to root');p.add_argument('--ref',action='append',default=[])
    p.add_argument('-o','--output');p.set_defaults(func=cli)
,symbol.meta.get('lib_id','')) and
                                 float(symbol.meta.get('angle',0))%180==90 and x1-x0>y1-y0 and
                                 body.equals(shape_box(*body.bounds)) and
                                 body.buffer(-max(.06,float(poly.width or 0)/2+.03)).covers(shape_box(*text.box.rounded(6))))
                        if not allowed:
                            add('TEXT_OWN_BODY',sheet,'Keep fields outside the symbol except a fully contained horizontal resistor value.',items=[text.uid,graphic.parent])
                for w,seg in wire_segments:
                    if graphic.box.intersects(seg.box) and interior.intersection(LineString([seg.a,seg.b])).length>.04:
                        add('WIRE_BODY',sheet,'Wire traverses the interior of symbol graphics.',items=[w.uid,graphic.parent])
        candidates=[b for b in blocks if b['sheet']==sheet]
        free=[i for i in doc.items if i.kind=='text' and not i.parent and not i.hidden and nonempty(i.text)]
        frames=[i for i in doc.items if i.kind=='graphic' and not i.parent and i.meta.get('shape')=='rectangle']
        used_frames = set()
        for b in candidates:
            title=b.get('title')
            if not nonempty(title): continue
            titles=[i for i in free if i.text==title]
            if len(candidates)==1:
                if not titles and doc.meta.get('title')!=title:
                    add('BLOCK_TITLE',sheet,f'Add native block or sheet title: {title}.')
                if not any(i.text!=title for i in free):
                    add('BLOCK_NOTE',sheet,f'Add a concise native engineering note for {title}.')
                continue
            members=[i for i in doc.items if i.kind=='symbol' and i.ref in b['refs']]
            foreign=[i for i in doc.items if i.kind=='symbol' and i.ref not in b['refs']
                     and any(i.ref in other['refs'] for other in candidates if other is not b)]
            matches=[f for f in frames if members and all(f.box.contains(i.box) for i in members)
                     and any(f.box.contains(t.box) for t in titles)]
            if not matches:
                add('BLOCK_FRAME',sheet,f'{title}: distinct groups need a native fitted frame enclosing their symbols and title.'); continue
            dashed=[f for f in matches if f.meta.get('stroke_type')=='dash' and f.meta.get('fill_type')=='none']
            if not dashed:
                add('BLOCK_FRAME_STYLE',sheet,f'{title}: use an unfilled rectangle with dashed stroke.'); continue
            separate=[f for f in dashed if f.uid not in used_frames and not any(f.box.intersects(i.box) for i in foreign)]
            if len(separate)!=1:
                add('BLOCK_FRAME',sheet,f'{title}: require one distinct dashed frame without other blocks\' components.'); continue
            frame=separate[0]
            used_frames.add(frame.uid)
            if not any(i.text!=title and i.text not in {other.get('title') for other in candidates}
                       and frame.box.contains(i.box) for i in free):
                add('BLOCK_NOTE',sheet,f'{title}: add a native note inside its frame.')


def inspect_reference(input_path, sheet=None, refs=()):
    """Bounded geometry extraction from an actual local native reference.

    Returns native symbol pin arrangement, actual placed pins and local wire
    geometry for selected references. No re-authoring or compatibility claim.
    """
    root, _, resolved, scopes=native(input_path)
    matches=[scope for scope,(file,_) in scopes.items() if file.relative_to(root.parent).as_posix()==(sheet or root.name)]
    if len(matches)!=1:
        raise ValueError('select one distinct native sheet filename; repeated instances need separate inspection')
    scope=matches[0]
    selected=[s for s in resolved.symbols if s.sheet==scope and ordinary(s) and (not refs or s.reference in refs)]
    if not selected or (refs and set(refs)-{s.reference for s in selected}):
        raise ValueError('no matching symbol reference on selected sheet')
    if not refs and len(selected)>12:
        raise ValueError('select up to 12 symbol references with --ref; avoid dumping a full schematic')
    if len(selected)>12:
        raise ValueError('select at most 12 symbol units at a time')
    file,tree=scopes[scope]
    resolver=conn.Resolver(file,root.stem)
    definitions=resolver.symbol_library(tree)
    mm=lambda p:[v/1e6 for v in p]
    output=[]; keys={p.key for s in selected for p in s.pins}
    for s in selected:
        lib=resolver.resolve_library_symbol(s.lib_id,definitions,scope)
        if lib is None: raise ValueError(f'embedded symbol missing: {s.lib_id}')
        pin_defs=[]
        for unit in sexpr.child_all(lib,'symbol'):
            for pin in sexpr.child_all(unit,'pin'):
                pin_defs.append({'group':unit[1],'number':sexpr.value(pin,'number',''),'name':sexpr.value(pin,'name',''),
                                 'type':pin[1],'at':sexpr.floats(pin,'at'),'length_mm':float(sexpr.value(pin,'length',0))})
        output.append({'ref':s.reference,'value':s.value,'lib_id':s.lib_id,'unit':s.unit,'at_mm':mm(s.at),'angle':s.angle,'mirror':s.mirror,
                       'library_pin_arrangement_y_up':pin_defs,
                       'placed_pins':[{'number':p.number,'name':p.name,'at_mm':mm(p.at)} for p in s.pins]})
    nets=[]
    for net in resolved.nets:
        if not any(p.key in keys for p in net.pins): continue
        nets.append({'name':net.name,'pins':[p.display for p in net.pins if p.sheet==scope],
                     'wires_mm':[[mm(w.a),mm(w.b)] for w in net.wires if w.sheet==scope]})
    return {'schema':'kicad-scene-native-reference/1','sheet':file.relative_to(root.parent).as_posix(),'sha256':hash_file(file),
            'symbols':output,'nets':nets,'unsupported':sorted(set(resolved.unsupported+resolver.unsupported)),
            'note':'Native reference geometry only. Verify exact part, pin functions, package, conditions and reuse permissions.'}


def root_quality(root, resolved, scopes, data, add):
    """Native root organization gate; independent of authoring reports."""
    from shapely.geometry import LineString, box
    scope=resolved.root_scope
    tree=scopes[scope][1]
    children=sexpr.child_all(tree,'sheet')
    if not children:
        return {'applicable':False}
    paper=str(sexpr.value(tree,'paper','A4'))
    meta=data.get('root_overview',{}) if isinstance(data,dict) else {}
    if not isinstance(meta,dict): meta={}
    if paper!='A4' and (paper not in ('A3','A2') or not all(nonempty(meta.get(k)) for k in ('paper_reason','paper_evidence')) or meta.get('paper')!=paper):
        add('ROOT_PAPER',root.name,'Start on A4; larger paper requires specific recorded comparison and evidence for this paper.',paper=paper)
    # Text must be present in native root, not just a JSON claim.
    native_text=defaultdict(list)
    for t in sexpr.child_all(tree,'text'):
        if len(t)<2 or sexpr.flag(t,'hide'): continue
        effects=sexpr.child(t,'effects')
        if effects is None or sexpr.flag(effects,'hide'): continue
        font=sexpr.child(effects,'font')
        size=sexpr.floats(font,'size') if font else []
        if size: native_text[str(t[1])].append(min(size))
    title=str(sexpr.value(sexpr.child(tree,'title_block') or [],'title',''))
    desc=meta.get('description')
    specs=meta.get('specifications')
    if not title.strip() or max(native_text.get(title,[0]))<2:
        add('ROOT_TITLE',root.name,'Add prominent native project title (at least 2 mm) matching the standard title block.')
    if not nonempty(desc) or desc==title or max(native_text.get(desc,[0]))<1:
        add('ROOT_DESCRIPTION',root.name,'Record the project description and include the exact text on the native root at readable size.')
    if not isinstance(specs,list) or not specs or any(not nonempty(s) or s in (title,desc) or max(native_text.get(s,[0]))<1 for s in specs):
        add('ROOT_SPECIFICATIONS',root.name,'Record actual key specification lines and include the exact text on the native root at readable size.')
    rects=[]
    for child in children:
        at=sexpr.floats(child,'at'); size=sexpr.floats(child,'size')
        if len(at)<2 or len(size)<2 or min(size[:2])<=0: continue
        rects.append((str(sexpr.value(child,'uuid','')),conn.prop(child,'Sheetname'),(at[0],at[1],at[0]+size[0],at[1]+size[1])))
    def axes(b):
        return ((b[0],(b[0]+b[2])/2,b[2]),(b[1],(b[1]+b[3])/2,b[3]))
    def aligned(a,b):
        return any(abs(x-y)<=2.54 for u,v in zip(axes(a),axes(b)) for x,y in zip(u,v))
    for i,(uid,name,a) in enumerate(rects):
        others=[b for j,(_,_,b) in enumerate(rects) if i!=j]
        for other,other_name,b in rects[i+1:]:
            if box(*a).intersection(box(*b)).area>0:
                add('ROOT_SHEET_OVERLAP',root.name,'Root subsystem boxes overlap.',items=[uid,other])
        if len(rects)>=3 and others:
            if not any(aligned(a,b) for b in others):
                add('ROOT_SHEET_ALIGNMENT',root.name,f'{name}: align a sheet edge or centerline with a related row/column.',target=name,items=[uid])
            gap=min(box(*a).distance(box(*b)) for b in others)
            if gap>45:
                add('ROOT_SHEET_SPACING',root.name,f'{name}: isolated subsystem; reduce avoidable whitespace.',target=name,items=[uid],gap_mm=round(gap,3))
    segments=[]; detours=[]; direct_lengths=[]; bends=0; linked=0
    for net in resolved.all_nets:
        ports=[l for l in net.labels if l.kind=='sheet' and l.sheet==scope and not l.bus]
        ws=[w for w in net.wires if w.sheet==scope and not w.bus]
        if not ws: continue
        lines=[LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)]) for w in ws if w.a!=w.b]
        segments.extend((net.name,w,LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)])) for w in ws if w.a!=w.b)
        if len(ports)>=2: linked+=1
        if len(ports)!=2 or ports[0].child_sheet==ports[1].child_sheet: continue
        a,b=(p.at for p in ports)
        direct=sum(abs(x-y) for x,y in zip(a,b))/1e6
        length=sum(l.length for l in lines)
        direct_lengths.append(direct)
        # Length vs Manhattan baseline; splitting segments cannot game it.
        if length>direct*1.5 and length-direct>15:
            detours.append(net.name)
            add('ROOT_WIRE_DETOUR',root.name,f'{net.name}: excessive routed length; reorder ports or rearrange subsystems.',target=net.name,length_mm=round(length,3),direct_mm=round(direct,3))
        if direct>75:
            add('ROOT_LONG_INTERFACE',root.name,f'{net.name}: distant subsystem ports; try a more compact arrangement.',target=net.name,direct_mm=round(direct,3))
        arms=defaultdict(set)
        for w in ws:
            if w.a==w.b: continue
            direction=(w.a[0]!=w.b[0],w.a[1]!=w.b[1])
            for p in (w.a,w.b): arms[p].add(direction)
        n=sum(len(d)>1 for d in arms.values()); bends+=n
        if n>4:
            add('ROOT_WIRE_BENDS',root.name,f'{net.name}: simplify the interface route.',target=net.name,bends=n)
    crossings=set()
    for i,(name,w,a) in enumerate(segments):
        for other,v,b in segments[i+1:]:
            if name==other: continue
            if a.crosses(b):
                p=a.intersection(b)
                crossings.add((round(p.x,6),round(p.y,6)))
    limit=max(1,linked//4)
    if len(crossings)>limit:
        add('ROOT_WIRE_CROSSINGS',root.name,'Too many interconnect crossings; reorder facing ports and place related sheets closer.',count=len(crossings),limit=limit,points_mm=sorted([list(p) for p in crossings]))
    return {'applicable':True,'paper':paper,'child_sheets':len(children),'wire_length_mm':round(sum(l.length for _,_,l in segments),3),'crossings':len(crossings),'crossing_limit':limit,'two_port_bends':bends,'detours':sorted(detours),'longest_direct_mm':round(max(direct_lengths,default=0),3)}


def audit(input_path, references):
    root,config,resolved,scopes=native(input_path)
    findings=[]
    def add(code,sheet,message,**details):
        findings.append({'code':code,'sheet':sheet,'message':message,**details})
    refs=Path(references)
    if refs.is_file():
        try: data=json.loads(refs.read_text(encoding='utf-8'))
        except (ValueError,OSError): data=None
    else: data=None
    inv=inventories(root,resolved,scopes)
    if not inv:
        add('EMPTY_SCHEMATIC','','No ordinary components in the hierarchy.')
    blocks,exceptions=validate_references(data,inv,add)
    stats=graph_findings(root,resolved,scopes,add,blocks)
    organization=root_quality(root,resolved,scopes,data,add)
    scene=sch.load(config if config.suffix=='.kicad_pro' else root)
    for error in scene.errors: add('INCOMPLETE_GEOMETRY','',error)
    clearance_warnings=[]
    geometry_findings(scene,root,blocks,add,clearance_warnings)
    electrical=erc.check(config if config.suffix=='.kicad_pro' else root)
    if erc.exit_code(electrical,True):
        add('ERC_FAILED','','Strict native-file ERC is not clear.',status=electrical['status'],findings=len(electrical['findings']),unsupported=electrical['unsupported'])
    accepted=[]; remaining=[]; used=set()
    instance_counts=defaultdict(int)
    for file,_ in scopes.values(): instance_counts[file.relative_to(root.parent).as_posix()]+=1
    for f in findings:
        key=(f['code'],f['sheet'],f.get('target'),f.get('scope',''))
        if key not in exceptions and instance_counts[f['sheet']]==1:
            key=(*key[:3],'')
        if key in exceptions:
            accepted.append({**f,'exception':exceptions[key]});used.add(key)
        else: remaining.append(f)
    for key in sorted(set(exceptions)-used):
        remaining.append({'code':'STALE_EXCEPTION','sheet':key[1],'message':f'Exception no longer matches a finding: {key[0]} {key[2]}'})
    files=sorted({file for file,_ in scopes.values()})
    return {'schema':REPORT,'status':'pass' if not remaining else 'fail','root':root.name,
            'sources':{p.relative_to(root.parent).as_posix():hash_file(p) for p in files},
            'config_sha256':hash_file(config) if config!=root else None,
            'references_sha256':hash_file(refs) if refs.is_file() else None,
            'sheets':[{'sheet':scopes[scope][0].relative_to(root.parent).as_posix(),'scope':scope,**value} for scope,value in sorted(stats.items())],
            'root_quality':organization,'findings':remaining,'exceptions':accepted,'clearance_warnings':clearance_warnings,'erc':{'status':electrical['status'],'findings':len(electrical['findings'])},
            'limitations':'Structural reference attestations and conservative native geometry/topology checks; not proof of reference fidelity, circuit function, or human visual approval.'}


def emit(value,output=None):
    text=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    if output:
        path=Path(output); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text,encoding='utf-8')
    else: print(text,end='')


def cli(args):
    try:
        if args.command=='schematic-reference':
            if args.output and Path(args.output).suffix.lower()!='.json':
                raise ValueError('reference output must be a .json file')
            emit(inspect_reference(args.input,args.sheet,args.ref),args.output);return 0
        if args.output and Path(args.output).suffix.lower()!='.json':
            raise ValueError('schematic audit output must be a .json file')
        if args.template:
            if args.output and Path(args.output).exists():
                raise ValueError('refusing to overwrite an existing reference record')
            emit(template(args.input),args.output);return 0
        result=audit(args.input,args.references)
        emit(result,args.output)
        if args.output:
            counts=defaultdict(int)
            for f in result['findings']: counts[f['code']]+=1
            print(f"Schematic audit {result['status']}: {len(result['findings'])} blocking, {len(result['exceptions'])} justified exceptions; report {args.output}")
            for code,count in sorted(counts.items()): print(f'  {code}: {count}')
        return 0 if result['status']=='pass' else 1
    except OSError as exc:
        raise ValueError(str(exc)) from exc


def add_parsers(sub):
    p=sub.add_parser('schematic-audit',help='independent reference-aware native schematic composition approval check')
    p.add_argument('input');p.add_argument('--references',default='docs/schematic-references.json')
    p.add_argument('--template',action='store_true',help='generate empty reference-record template (does not qualify design)')
    p.add_argument('-o','--output');p.set_defaults(func=cli)
    p=sub.add_parser('schematic-reference',help='inspect actual native reference pin arrangement and local wire geometry')
    p.add_argument('input');p.add_argument('--sheet',help='native sheet path relative to root');p.add_argument('--ref',action='append',default=[])
    p.add_argument('-o','--output');p.set_defaults(func=cli)
, name.upper())
        return (m[2][0], m[1]+':'+m[3]+m[4]) if m else None
    def short45(w):
        dx,dy=(abs(a-b) for a,b in zip(w.a,w.b))
        return 0<dx<=5080000 and dx==dy
    nets={}
    for net in resolved.all_nets:
        names={serial_name(n) for n in [net.name,*net.driver_names]}-{None}
        for w in net.wires:
            nets[w.sheet,w.uuid]=(net.root,names)
    by_scope=defaultdict(list)
    for w in resolved.wires:
        if not w.bus: by_scope[w.sheet].append(w)
    for scope,ws in by_scope.items():
        sheet=scopes[scope][0].relative_to(root.parent).as_posix()
        lines=[LineString([w.a,w.b]) for w in ws]
        sites=[p.at for p in resolved.pins if p.sheet==scope]+[p.at for p in resolved.labels if p.sheet==scope]+[p.at for p in resolved.no_connects if p.sheet==scope]+[p for s,p,_ in resolved.junctions if s==scope]
        for i,w in enumerate(ws):
            if w.a[0]==w.b[0] or w.a[1]==w.b[1]: continue
            line=lines[i]
            peers=[j for j,l in enumerate(lines) if j!=i and line.crosses(l)]
            valid=False
            if short45(w) and len(peers)==1:
                j=peers[0];v=ws[j];other=lines[j];p=line.intersection(other)
                a=nets.get((scope,w.uuid));b=nets.get((scope,v.uuid))
                valid=(short45(v) and line.bounds==other.bounds and a is not None and b is not None and
                       a[0]!=b[0] and any(x[0]!=y[0] and x[1]==y[1] for x in a[1] for y in b[1]) and
                       not any(p.equals(Point(q)) for q in sites) and
                       not any(l.intersects(p) for k,l in enumerate(lines) if k not in (i,j)))
            if not valid:
                add('DIAGONAL_WIRE',sheet,'Use orthogonal schematic wiring; diagonals are reserved for a short unjoined TX/RX crossover.',items=[w.uuid],scope=scope)


def geometry_findings(scene, root, blocks, add, clearance_warnings=None):
    """Use measured native lint and actual symbol primitives, not SVG claims."""
    from shapely.geometry import LineString, Polygon, box as shape_box
    doc_paths = {doc.name: Path(doc.path).resolve().relative_to(root.parent).as_posix() for doc in scene.docs}
    if len(doc_paths)!=len(scene.docs):
        add('INCOMPLETE_GEOMETRY','','Duplicate native sheet display names; use distinct names for unambiguous review.')
    rules.lint(scene, rules.Options(max_findings=100000))
    for f in scene.findings:
        if f.severity=='error' or f.rule in ('SCH-TEXT-TEXT','SCH-TEXT-GRAPHIC','SCH-TEXT-PIN','SCH-TEXT-SHEET','SCH-SYMBOL-SYMBOL'):
            add(f.rule,doc_paths.get(f.doc,f.doc),f.message,items=f.uids,box=list(f.box.rounded(3)))
    for doc in scene.docs:
        sheet=doc_paths[doc.name]
        terminal_geometry_findings(doc,sheet,add,clearance_warnings)
        drafting_geometry_findings(doc,sheet,add)
        wire_segments=[(w,p) for w in doc.items if w.kind=='wire' for p in w.prims]
        for pin in [p for p in doc.items if p.kind=='pin' and not p.hidden]:
            from .geom import dist_point_seg
            a=pin.meta.get('endpoint'); b=pin.meta.get('body_end')
            if not a or not b or math.dist(a,b)<.01: continue
            out=(a[0]-b[0],a[1]-b[1])
            arms=[]
            for w,seg in wire_segments:
                if dist_point_seg(a,seg)<1e-5:
                    arms.extend((w,(q[0]-a[0],q[1]-a[1])) for q in (seg.a,seg.b) if math.dist(a,q)>1e-5)
            if not arms: continue
            if any(v[0]*out[0]+v[1]*out[1]<-1e-5 for _,v in arms):
                add('PIN_BACKWARD',sheet,'Wire leaves a pin toward its body.',items=[pin.uid,*[w.uid for w,v in arms if v[0]*out[0]+v[1]*out[1]<-1e-5]])
            elif not any(v[0]*out[0]+v[1]*out[1]>1e-5 and abs(v[0]*out[1]-v[1]*out[0])<1e-5 for _,v in arms):
                add('PIN_NO_STRAIGHT_ESCAPE',sheet,'Wire has no straight outward pin escape.',items=[pin.uid])
        texts=[i for i in doc.items if i.kind in rules.TEXT_KINDS and not i.hidden and i.text]
        for graphic in [g for g in doc.items if g.kind=='graphic' and g.parent]:
            for poly in graphic.prims:
                if not getattr(poly,'closed',False) or len(poly.points)<3: continue
                body=Polygon(poly.points)
                if not body.is_valid: continue
                interior=body.buffer(-.04)
                if interior.is_empty: continue
                for text in texts:
                    if text.parent != graphic.parent and graphic.box.intersects(text.box) and interior.intersection(shape_box(*text.box.rounded(6))).area > .04:
                        add('TEXT_FOREIGN_BODY',sheet,'Text overlaps the body of another symbol.',items=[text.uid,graphic.parent])
                for w,seg in wire_segments:
                    if graphic.box.intersects(seg.box) and interior.intersection(LineString([seg.a,seg.b])).length>.04:
                        add('WIRE_BODY',sheet,'Wire traverses the interior of symbol graphics.',items=[w.uid,graphic.parent])
        candidates=[b for b in blocks if b['sheet']==sheet]
        free=[i for i in doc.items if i.kind=='text' and not i.parent and not i.hidden and nonempty(i.text)]
        frames=[i for i in doc.items if i.kind=='graphic' and not i.parent and i.meta.get('shape')=='rectangle']
        used_frames = set()
        for b in candidates:
            title=b.get('title')
            if not nonempty(title): continue
            titles=[i for i in free if i.text==title]
            if len(candidates)==1:
                if not titles and doc.meta.get('title')!=title:
                    add('BLOCK_TITLE',sheet,f'Add native block or sheet title: {title}.')
                if not any(i.text!=title for i in free):
                    add('BLOCK_NOTE',sheet,f'Add a concise native engineering note for {title}.')
                continue
            members=[i for i in doc.items if i.kind=='symbol' and i.ref in b['refs']]
            foreign=[i for i in doc.items if i.kind=='symbol' and i.ref not in b['refs']
                     and any(i.ref in other['refs'] for other in candidates if other is not b)]
            matches=[f for f in frames if members and all(f.box.contains(i.box) for i in members)
                     and any(f.box.contains(t.box) for t in titles)]
            if not matches:
                add('BLOCK_FRAME',sheet,f'{title}: distinct groups need a native fitted frame enclosing their symbols and title.'); continue
            dashed=[f for f in matches if f.meta.get('stroke_type')=='dash' and f.meta.get('fill_type')=='none']
            if not dashed:
                add('BLOCK_FRAME_STYLE',sheet,f'{title}: use an unfilled rectangle with dashed stroke.'); continue
            separate=[f for f in dashed if f.uid not in used_frames and not any(f.box.intersects(i.box) for i in foreign)]
            if len(separate)!=1:
                add('BLOCK_FRAME',sheet,f'{title}: require one distinct dashed frame without other blocks\' components.'); continue
            frame=separate[0]
            used_frames.add(frame.uid)
            if not any(i.text!=title and i.text not in {other.get('title') for other in candidates}
                       and frame.box.contains(i.box) for i in free):
                add('BLOCK_NOTE',sheet,f'{title}: add a native note inside its frame.')


def inspect_reference(input_path, sheet=None, refs=()):
    """Bounded geometry extraction from an actual local native reference.

    Returns native symbol pin arrangement, actual placed pins and local wire
    geometry for selected references. No re-authoring or compatibility claim.
    """
    root, _, resolved, scopes=native(input_path)
    matches=[scope for scope,(file,_) in scopes.items() if file.relative_to(root.parent).as_posix()==(sheet or root.name)]
    if len(matches)!=1:
        raise ValueError('select one distinct native sheet filename; repeated instances need separate inspection')
    scope=matches[0]
    selected=[s for s in resolved.symbols if s.sheet==scope and ordinary(s) and (not refs or s.reference in refs)]
    if not selected or (refs and set(refs)-{s.reference for s in selected}):
        raise ValueError('no matching symbol reference on selected sheet')
    if not refs and len(selected)>12:
        raise ValueError('select up to 12 symbol references with --ref; avoid dumping a full schematic')
    if len(selected)>12:
        raise ValueError('select at most 12 symbol units at a time')
    file,tree=scopes[scope]
    resolver=conn.Resolver(file,root.stem)
    definitions=resolver.symbol_library(tree)
    mm=lambda p:[v/1e6 for v in p]
    output=[]; keys={p.key for s in selected for p in s.pins}
    for s in selected:
        lib=resolver.resolve_library_symbol(s.lib_id,definitions,scope)
        if lib is None: raise ValueError(f'embedded symbol missing: {s.lib_id}')
        pin_defs=[]
        for unit in sexpr.child_all(lib,'symbol'):
            for pin in sexpr.child_all(unit,'pin'):
                pin_defs.append({'group':unit[1],'number':sexpr.value(pin,'number',''),'name':sexpr.value(pin,'name',''),
                                 'type':pin[1],'at':sexpr.floats(pin,'at'),'length_mm':float(sexpr.value(pin,'length',0))})
        output.append({'ref':s.reference,'value':s.value,'lib_id':s.lib_id,'unit':s.unit,'at_mm':mm(s.at),'angle':s.angle,'mirror':s.mirror,
                       'library_pin_arrangement_y_up':pin_defs,
                       'placed_pins':[{'number':p.number,'name':p.name,'at_mm':mm(p.at)} for p in s.pins]})
    nets=[]
    for net in resolved.nets:
        if not any(p.key in keys for p in net.pins): continue
        nets.append({'name':net.name,'pins':[p.display for p in net.pins if p.sheet==scope],
                     'wires_mm':[[mm(w.a),mm(w.b)] for w in net.wires if w.sheet==scope]})
    return {'schema':'kicad-scene-native-reference/1','sheet':file.relative_to(root.parent).as_posix(),'sha256':hash_file(file),
            'symbols':output,'nets':nets,'unsupported':sorted(set(resolved.unsupported+resolver.unsupported)),
            'note':'Native reference geometry only. Verify exact part, pin functions, package, conditions and reuse permissions.'}


def root_quality(root, resolved, scopes, data, add):
    """Native root organization gate; independent of authoring reports."""
    from shapely.geometry import LineString, box
    scope=resolved.root_scope
    tree=scopes[scope][1]
    children=sexpr.child_all(tree,'sheet')
    if not children:
        return {'applicable':False}
    paper=str(sexpr.value(tree,'paper','A4'))
    meta=data.get('root_overview',{}) if isinstance(data,dict) else {}
    if not isinstance(meta,dict): meta={}
    if paper!='A4' and (paper not in ('A3','A2') or not all(nonempty(meta.get(k)) for k in ('paper_reason','paper_evidence')) or meta.get('paper')!=paper):
        add('ROOT_PAPER',root.name,'Start on A4; larger paper requires specific recorded comparison and evidence for this paper.',paper=paper)
    # Text must be present in native root, not just a JSON claim.
    native_text=defaultdict(list)
    for t in sexpr.child_all(tree,'text'):
        if len(t)<2 or sexpr.flag(t,'hide'): continue
        effects=sexpr.child(t,'effects')
        if effects is None or sexpr.flag(effects,'hide'): continue
        font=sexpr.child(effects,'font')
        size=sexpr.floats(font,'size') if font else []
        if size: native_text[str(t[1])].append(min(size))
    title=str(sexpr.value(sexpr.child(tree,'title_block') or [],'title',''))
    desc=meta.get('description')
    specs=meta.get('specifications')
    if not title.strip() or max(native_text.get(title,[0]))<2:
        add('ROOT_TITLE',root.name,'Add prominent native project title (at least 2 mm) matching the standard title block.')
    if not nonempty(desc) or desc==title or max(native_text.get(desc,[0]))<1:
        add('ROOT_DESCRIPTION',root.name,'Record the project description and include the exact text on the native root at readable size.')
    if not isinstance(specs,list) or not specs or any(not nonempty(s) or s in (title,desc) or max(native_text.get(s,[0]))<1 for s in specs):
        add('ROOT_SPECIFICATIONS',root.name,'Record actual key specification lines and include the exact text on the native root at readable size.')
    rects=[]
    for child in children:
        at=sexpr.floats(child,'at'); size=sexpr.floats(child,'size')
        if len(at)<2 or len(size)<2 or min(size[:2])<=0: continue
        rects.append((str(sexpr.value(child,'uuid','')),conn.prop(child,'Sheetname'),(at[0],at[1],at[0]+size[0],at[1]+size[1])))
    def axes(b):
        return ((b[0],(b[0]+b[2])/2,b[2]),(b[1],(b[1]+b[3])/2,b[3]))
    def aligned(a,b):
        return any(abs(x-y)<=2.54 for u,v in zip(axes(a),axes(b)) for x,y in zip(u,v))
    for i,(uid,name,a) in enumerate(rects):
        others=[b for j,(_,_,b) in enumerate(rects) if i!=j]
        for other,other_name,b in rects[i+1:]:
            if box(*a).intersection(box(*b)).area>0:
                add('ROOT_SHEET_OVERLAP',root.name,'Root subsystem boxes overlap.',items=[uid,other])
        if len(rects)>=3 and others:
            if not any(aligned(a,b) for b in others):
                add('ROOT_SHEET_ALIGNMENT',root.name,f'{name}: align a sheet edge or centerline with a related row/column.',target=name,items=[uid])
            gap=min(box(*a).distance(box(*b)) for b in others)
            if gap>45:
                add('ROOT_SHEET_SPACING',root.name,f'{name}: isolated subsystem; reduce avoidable whitespace.',target=name,items=[uid],gap_mm=round(gap,3))
    segments=[]; detours=[]; direct_lengths=[]; bends=0; linked=0
    for net in resolved.all_nets:
        ports=[l for l in net.labels if l.kind=='sheet' and l.sheet==scope and not l.bus]
        ws=[w for w in net.wires if w.sheet==scope and not w.bus]
        if not ws: continue
        lines=[LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)]) for w in ws if w.a!=w.b]
        segments.extend((net.name,w,LineString([(v[0]/1e6,v[1]/1e6) for v in (w.a,w.b)])) for w in ws if w.a!=w.b)
        if len(ports)>=2: linked+=1
        if len(ports)!=2 or ports[0].child_sheet==ports[1].child_sheet: continue
        a,b=(p.at for p in ports)
        direct=sum(abs(x-y) for x,y in zip(a,b))/1e6
        length=sum(l.length for l in lines)
        direct_lengths.append(direct)
        # Length vs Manhattan baseline; splitting segments cannot game it.
        if length>direct*1.5 and length-direct>15:
            detours.append(net.name)
            add('ROOT_WIRE_DETOUR',root.name,f'{net.name}: excessive routed length; reorder ports or rearrange subsystems.',target=net.name,length_mm=round(length,3),direct_mm=round(direct,3))
        if direct>75:
            add('ROOT_LONG_INTERFACE',root.name,f'{net.name}: distant subsystem ports; try a more compact arrangement.',target=net.name,direct_mm=round(direct,3))
        arms=defaultdict(set)
        for w in ws:
            if w.a==w.b: continue
            direction=(w.a[0]!=w.b[0],w.a[1]!=w.b[1])
            for p in (w.a,w.b): arms[p].add(direction)
        n=sum(len(d)>1 for d in arms.values()); bends+=n
        if n>4:
            add('ROOT_WIRE_BENDS',root.name,f'{net.name}: simplify the interface route.',target=net.name,bends=n)
    crossings=set()
    for i,(name,w,a) in enumerate(segments):
        for other,v,b in segments[i+1:]:
            if name==other: continue
            if a.crosses(b):
                p=a.intersection(b)
                crossings.add((round(p.x,6),round(p.y,6)))
    limit=max(1,linked//4)
    if len(crossings)>limit:
        add('ROOT_WIRE_CROSSINGS',root.name,'Too many interconnect crossings; reorder facing ports and place related sheets closer.',count=len(crossings),limit=limit,points_mm=sorted([list(p) for p in crossings]))
    return {'applicable':True,'paper':paper,'child_sheets':len(children),'wire_length_mm':round(sum(l.length for _,_,l in segments),3),'crossings':len(crossings),'crossing_limit':limit,'two_port_bends':bends,'detours':sorted(detours),'longest_direct_mm':round(max(direct_lengths,default=0),3)}


def audit(input_path, references):
    root,config,resolved,scopes=native(input_path)
    findings=[]
    def add(code,sheet,message,**details):
        findings.append({'code':code,'sheet':sheet,'message':message,**details})
    refs=Path(references)
    if refs.is_file():
        try: data=json.loads(refs.read_text(encoding='utf-8'))
        except (ValueError,OSError): data=None
    else: data=None
    inv=inventories(root,resolved,scopes)
    if not inv:
        add('EMPTY_SCHEMATIC','','No ordinary components in the hierarchy.')
    blocks,exceptions=validate_references(data,inv,add)
    stats=graph_findings(root,resolved,scopes,add,blocks)
    organization=root_quality(root,resolved,scopes,data,add)
    scene=sch.load(config if config.suffix=='.kicad_pro' else root)
    for error in scene.errors: add('INCOMPLETE_GEOMETRY','',error)
    clearance_warnings=[]
    geometry_findings(scene,root,blocks,add,clearance_warnings)
    electrical=erc.check(config if config.suffix=='.kicad_pro' else root)
    if erc.exit_code(electrical,True):
        add('ERC_FAILED','','Strict native-file ERC is not clear.',status=electrical['status'],findings=len(electrical['findings']),unsupported=electrical['unsupported'])
    accepted=[]; remaining=[]; used=set()
    instance_counts=defaultdict(int)
    for file,_ in scopes.values(): instance_counts[file.relative_to(root.parent).as_posix()]+=1
    for f in findings:
        key=(f['code'],f['sheet'],f.get('target'),f.get('scope',''))
        if key not in exceptions and instance_counts[f['sheet']]==1:
            key=(*key[:3],'')
        if key in exceptions:
            accepted.append({**f,'exception':exceptions[key]});used.add(key)
        else: remaining.append(f)
    for key in sorted(set(exceptions)-used):
        remaining.append({'code':'STALE_EXCEPTION','sheet':key[1],'message':f'Exception no longer matches a finding: {key[0]} {key[2]}'})
    files=sorted({file for file,_ in scopes.values()})
    return {'schema':REPORT,'status':'pass' if not remaining else 'fail','root':root.name,
            'sources':{p.relative_to(root.parent).as_posix():hash_file(p) for p in files},
            'config_sha256':hash_file(config) if config!=root else None,
            'references_sha256':hash_file(refs) if refs.is_file() else None,
            'sheets':[{'sheet':scopes[scope][0].relative_to(root.parent).as_posix(),'scope':scope,**value} for scope,value in sorted(stats.items())],
            'root_quality':organization,'findings':remaining,'exceptions':accepted,'clearance_warnings':clearance_warnings,'erc':{'status':electrical['status'],'findings':len(electrical['findings'])},
            'limitations':'Structural reference attestations and conservative native geometry/topology checks; not proof of reference fidelity, circuit function, or human visual approval.'}


def emit(value,output=None):
    text=json.dumps(value,ensure_ascii=False,indent=2)+'\n'
    if output:
        path=Path(output); path.parent.mkdir(parents=True,exist_ok=True); path.write_text(text,encoding='utf-8')
    else: print(text,end='')


def cli(args):
    try:
        if args.command=='schematic-reference':
            if args.output and Path(args.output).suffix.lower()!='.json':
                raise ValueError('reference output must be a .json file')
            emit(inspect_reference(args.input,args.sheet,args.ref),args.output);return 0
        if args.output and Path(args.output).suffix.lower()!='.json':
            raise ValueError('schematic audit output must be a .json file')
        if args.template:
            if args.output and Path(args.output).exists():
                raise ValueError('refusing to overwrite an existing reference record')
            emit(template(args.input),args.output);return 0
        result=audit(args.input,args.references)
        emit(result,args.output)
        if args.output:
            counts=defaultdict(int)
            for f in result['findings']: counts[f['code']]+=1
            print(f"Schematic audit {result['status']}: {len(result['findings'])} blocking, {len(result['exceptions'])} justified exceptions; report {args.output}")
            for code,count in sorted(counts.items()): print(f'  {code}: {count}')
        return 0 if result['status']=='pass' else 1
    except OSError as exc:
        raise ValueError(str(exc)) from exc


def add_parsers(sub):
    p=sub.add_parser('schematic-audit',help='independent reference-aware native schematic composition approval check')
    p.add_argument('input');p.add_argument('--references',default='docs/schematic-references.json')
    p.add_argument('--template',action='store_true',help='generate empty reference-record template (does not qualify design)')
    p.add_argument('-o','--output');p.set_defaults(func=cli)
    p=sub.add_parser('schematic-reference',help='inspect actual native reference pin arrangement and local wire geometry')
    p.add_argument('input');p.add_argument('--sheet',help='native sheet path relative to root');p.add_argument('--ref',action='append',default=[])
    p.add_argument('-o','--output');p.set_defaults(func=cli)
