"""Isolated interoperability experiment, not a production backend.

Only synthetic regression fixtures are sent to the pinned upstream Python
worker. No Node, MCP transport, GUI, or access to user design files is needed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

from kicad_scene import netlist, pcb_export, pcb_model, sexpr
from kicad_scene.board_plan import BoardPlan
from kicad_scene.schematic_plan import GRID, SchematicPlan

UPSTREAM = 'efb5ad6bfc19a165d156dc3615525d3f474d4acd'
# Exact native geometry adapted from the repository's pair_fixture and
# test_board_plan_python regression fixtures, not vendor/product claims.
SYMBOL = '''(symbol "Test:R" (pin_names (hide yes)) (pin_numbers (hide yes))
  (in_bom yes) (on_board yes)
  (property "Reference" "R" (at 0 0 0) (effects (font (size 1.27 1.27))))
  (property "Value" "R" (at 0 0 0) (effects (font (size 1.27 1.27))))
  (symbol "R_0_1" (rectangle (start -1.016 -2.54) (end 1.016 2.54) (stroke (width 0.254) (type default)) (fill (type none))))
  (symbol "R_1_1"
    (pin passive line (at 0 3.81 270) (length 1.27) (name "~" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))
    (pin passive line (at 0 -3.81 90) (length 1.27) (name "~" (effects (font (size 1 1)))) (number "2" (effects (font (size 1 1)))))))'''
FOOTPRINT = '''(footprint "R" (version 20260206) (generator "pcbnew") (layer "F.Cu")
(property "Reference" "REF**" (at 0 -2 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
(property "Value" "R" (at 0 2 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
(fp_rect (start -2 -1) (end 2 1) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
(pad "1" smd roundrect (at -1 0) (size 0.8 1) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.2))
(pad "2" smd rect (at 1 0) (size 0.8 1) (layers "F.Cu" "F.Paste" "F.Mask")))'''


def digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def write_json(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def cmd(command, **params):
    return dict(command=command, params=params)


def call_worker(python, entry, commands, directory, *, timeout=120):
    """Send correlated JSON lines. Never replay an uncertain mutation."""
    directory = Path(directory).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    requests = [dict(c, requestId=f'poc-{i:04}') for i, c in enumerate(commands)]
    write_json(directory / 'requests.json', requests)
    home = directory / 'home'
    home.mkdir(exist_ok=True)
    # Explicit allowlist: do not expose GitHub tokens, supplier credentials,
    # desktop sockets or user HOME to third-party experimental code.
    env = {k: os.environ[k] for k in ('PATH', 'LANG', 'LC_ALL', 'LD_LIBRARY_PATH',
           'KICAD_PYTHONPATH', 'KICAD10_SYMBOL_DIR', 'KICAD10_FOOTPRINT_DIR',
           'KICAD10_TEMPLATE_DIR', 'KICAD_SYMBOL_DIR', 'KICAD_FOOTPRINT_DIR') if k in os.environ}
    env.update(HOME=str(home), XDG_CONFIG_HOME=str(home / 'config'),
               XDG_CACHE_HOME=str(home / 'cache'), KICAD_BACKEND='swig', PYTHONUNBUFFERED='1')
    start = time.monotonic()
    try:
        p = subprocess.run([str(python), str(entry)], cwd=directory, env=env,
                           input=''.join(json.dumps(r)+'\n' for r in requests),
                           text=True, capture_output=True, timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        # No automatic replay: writes may already have occurred in this candidate.
        raise RuntimeError('worker timed out; candidate state is uncertain; no replay') from exc
    (directory / 'stdout.jsonl').write_text(p.stdout, encoding='utf-8')
    (directory / 'stderr.log').write_text(p.stderr, encoding='utf-8')
    responses = {}
    ready = False
    expected_ids = {x['requestId'] for x in requests}
    for line in p.stdout.splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f'non-JSON worker output: {line[:160]}') from exc
        # The pinned upstream main() emits precisely this startup marker before
        # reading stdin. Never accept an arbitrary uncorrelated response.
        if not ready:
            if r != {'type': 'ready'}:
                raise RuntimeError(f'worker did not announce readiness; exit={p.returncode}; first message={str(r)[:1000]}; see logs')
            ready = True
            continue
        key = r.get('_requestId') if isinstance(r, dict) else None
        if not isinstance(key, str) or key not in expected_ids or key in responses:
            raise RuntimeError(f'unexpected or duplicate response ID: {key!r}')
        responses[key] = r
    if p.returncode or not ready or len(responses) != len(requests):
        raise RuntimeError(f'worker exit={p.returncode}; ready={ready}; responses={len(responses)}/{len(requests)}; see logs')
    ordered = [responses[r['requestId']] for r in requests]
    failed = [{'request': r, 'response': v} for r,v in zip(requests,ordered)
              if v.get('success') is not True or v.get('failed') or v.get('errors')]
    report = dict(seconds=round(time.monotonic()-start,3), responses=ordered, failed=failed)
    write_json(directory/'worker-report.json',report)
    return report


def plans():
    def part(ref, pins):
        return dict(ref=ref,lib_id='Test:R',value='100R',footprint='Test:R',pins=pins)
    opts = dict(definitions={'Test:R':SYMBOL},intent_revision='synthetic-m1/1',
                catalog_revision=digest(SYMBOL), project='probe',ports=['LINK'])
    a = SchematicPlan([part('R1',{'1':None,'2':'LINK'}),part('R3',{'1':None,'2':'LINK'})],name='left',**opts)
    b = SchematicPlan([part('R2',{'1':'LINK','2':None})],name='right',**opts)
    for plan, ref, x, y in [(a,'R1',50.8,50.8),(a,'R3',50.8,63.5),(b,'R2',50.8,50.8)]:
        plan.place(ref,(x,y),angle=90).field(ref,'Reference',(x,y-2*GRID)).field(ref,'Value',(x,y))
    a.no_connect('R1','1').no_connect('R3','1'); b.no_connect('R2','2')
    p,q = a.pin('R1','2')['at'],a.pin('R3','2')['at']
    # Real pin directions rather than hard-coded pin offsets.
    outward = a.pin('R1','2')['outward'][0]
    x = round(p[0]+outward*3*GRID,6); y = round(p[1]+5*GRID,6)
    at = [round(x+outward*3*GRID,6),y]
    a.wire('LINK',p,[x,p[1]],[x,y],[x,q[1]],q).wire('LINK',[x,y],at).junction('LINK',[x,y])
    a.label('LINK',at,side='R' if outward>0 else 'L',kind='port',direction='bidirectional')
    pin = b.pin('R2','1'); end=[round(pin['at'][0]+pin['outward'][0]*3*GRID,6),pin['at'][1]]
    b.wire('LINK',pin['at'],end).label('LINK',end,side='L' if pin['outward'][0]<0 else 'R',kind='port',direction='bidirectional')
    return [a,b]


def geometry(path):
    """Canonical reviewed content: compare exact native nodes, ignoring UUIDs.

    Numeric formatting is not geometry; missing justification/size, moved
    fields, altered segments, junctions and pins must still be reported.
    """
    t = sexpr.parse_file(path)
    def number(x):
        try: return round(float(x),6)
        except (TypeError,ValueError): return x
    def at(n,key='at'):
        return [number(x) for x in (sexpr.child(n,key) or [key])[1:]]
    def style(n):
        e = sexpr.child(n,'effects') or []
        f = sexpr.child(e,'font') or []
        return dict(size=at(f,'size'),justify=sexpr.values(e,'justify'),
                    hidden=sexpr.flag(e,'hide') or sexpr.flag(n,'hide'))
    def field(p):
        return dict(name=p[1],value=p[2],at=at(p),**style(p))
    symbols=[]
    for s in sexpr.child_all(t,'symbol'):
        fields=[field(p) for p in sexpr.child_all(s,'property') if p[1] in ('Reference','Value')]
        symbols.append(dict(lib=sexpr.value(s,'lib_id'),unit=number(sexpr.value(s,'unit',1)),at=at(s),
                            mirror=sexpr.value(s,'mirror'),fields=sorted(fields,key=lambda p:p['name'])))
    wires=[]
    for w in sexpr.child_all(t,'wire'):
        pts=sexpr.child(w,'pts'); wires.append(sorted([[number(x) for x in n[1:]] for n in sexpr.child_all(pts,'xy')]))
    def order(rows): return sorted(rows,key=lambda x:json.dumps(x,sort_keys=True))
    labels=[dict(kind=k,name=n[1],at=at(n),shape=sexpr.value(n,'shape'),**style(n))
            for k in ('label','global_label','hierarchical_label') for n in sexpr.child_all(t,k)]
    sheets=[]
    for s in sexpr.child_all(t,'sheet'):
        props={p[1].lower().replace(' ',''):p[2] for p in sexpr.child_all(s,'property')}
        sheets.append(dict(name=props.get('sheetname'),file=props.get('sheetfile'),at=at(s),size=at(s,'size'),
                           pins=order([dict(name=p[1],direction=p[2],at=at(p),**style(p)) for p in sexpr.child_all(s,'pin')])))
    def canonical(n):
        return [canonical(x) for x in n] if isinstance(n,list) else number(n)
    library_geometry={}
    for lib in sexpr.child_all(sexpr.child(t,'lib_symbols'),'symbol'):
        library_geometry[lib[1]]=order([canonical([u[0],u[1],*order([x for x in u[2:] if isinstance(x,list) and x[0] in ('pin','rectangle','polyline','circle','arc','bezier','text','text_box')])]) for u in sexpr.child_all(lib,'symbol')])
    return dict(symbols=order(symbols),wires=order(wires),labels=order(labels),library_geometry=library_geometry,
                junctions=order([at(j) for j in sexpr.child_all(t,'junction')]),
                no_connects=order([at(j) for j in sexpr.child_all(t,'no_connect')]),sheets=order(sheets))


def install_fixture_libraries(directory):
    """Make the synthetic symbol/footprint libraries visible to native ERC.

    A loose schematic does not load its project-local library tables reliably.
    Do not disable library checks or suppress their warnings.
    """
    project = directory / 'probe.kicad_pro'
    if not project.exists():
        project.write_text('{}\n', encoding='utf-8')
    pretty = directory / 'Test.pretty'
    pretty.mkdir(exist_ok=True)
    (pretty / 'R.kicad_mod').write_text(FOOTPRINT+'\n', encoding='utf-8')
    (directory / 'fp-lib-table').write_text(
        '(fp_lib_table (version 7) (lib (name "Test") (type "KiCad") '
        '(uri "${KIPRJMOD}/Test.pretty") (options "") (descr "fixture")))\n', encoding='utf-8')


def adapt_label_effects(expected, native, output):
    """Experiment-only, exact formatting repair, never an electrical repair.

    Preserve the raw worker candidate. Reject changes to any reviewed geometry
    other than hierarchical label effects, and reject ambiguous identities.
    Replace only the effects node from the reviewed native-shaped plan, leaving
    all other bytes (including UUIDs and electrical anchors) untouched.
    """
    candidates = {}
    changes = []
    for name in ('left', 'right'):
        want_path = expected / (name+'.kicad_sch')
        got_path = native / (name+'.kicad_sch')
        want, got = geometry(want_path), geometry(got_path)
        if any(want[k] != got[k] for k in want if k != 'labels'):
            raise ValueError(f'{name}: unrelated geometry differs; refusing formatting adapter')
        def labels(path):
            text = path.read_text(encoding='utf-8')
            result = {}
            for a,b in pcb_export._direct_children(text, text.index('(')):
                node = sexpr.parse(text[a:b])
                if sexpr.tag(node) not in ('label','global_label','hierarchical_label'):
                    continue
                key = (node[0], node[1], sexpr.floats(node,'at'), sexpr.value(node,'shape'))
                if key in result:
                    raise ValueError(f'{name}: ambiguous label identity {key}')
                spans = [(u,v) for u,v in pcb_export._direct_children(text,a)
                         if sexpr.tag(sexpr.parse(text[u:v]))=='effects']
                if len(spans)!=1:
                    raise ValueError(f'{name}: label requires exactly one effects node')
                u,v=spans[0]
                result[key]=(u,v,text[u:v])
            return text,result
        _, desired = labels(want_path)
        raw, observed = labels(got_path)
        if desired.keys()!=observed.keys():
            raise ValueError(f'{name}: label identity/anchor/shape differs')
        edits=[]
        for key,(a,b,effects) in observed.items():
            replacement = desired[key][2]
            if sexpr.parse(effects)==sexpr.parse(replacement):
                continue
            if key[0]!='hierarchical_label':
                raise ValueError(f'{name}: non-hierarchical label effects differ')
            edits.append((a,b,replacement))
            changes.append(dict(sheet=name,label=key[1],at=key[2],before=effects,after=replacement))
        for a,b,replacement in sorted(edits,reverse=True):
            raw=raw[:a]+replacement+raw[b:]
        candidates[name]=raw
    # Copy only native source/config files, not stale qualification artifacts.
    output.mkdir(parents=True,exist_ok=False)
    for path in native.iterdir():
        if path.is_file() and (path.suffix in ('.kicad_sch','.kicad_pro','.kicad_sym') or path.name in ('sym-lib-table','fp-lib-table')):
            shutil.copy2(path,output/path.name)
        elif path.is_dir() and path.suffix=='.pretty':
            shutil.copytree(path,output/path.name)
    for name,raw in candidates.items():
        target=output/(name+'.kicad_sch')
        target.write_text(raw,encoding='utf-8')
        if geometry(target)!=geometry(expected/target.name):
            raise ValueError(f'{name}: geometry still differs after formatting adapter')
    write_json(output/'adapter-changes.json',changes)
    return changes


def prepare_schematic(directory):
    directory.mkdir(parents=True)
    expected=directory/'expected';expected.mkdir()
    native=directory/'native';native.mkdir()
    (native/'Test.kicad_sym').write_text('(kicad_symbol_lib (version 20241209) (generator "kicad_scene_fixture")\n'+SYMBOL.replace('(symbol "Test:R"','(symbol "R"',1)+'\n)\n')
    (native/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Test") (type "KiCad") (uri "${KIPRJMOD}/Test.kicad_sym") (options "") (descr "fixture")))\n')
    install_fixture_libraries(native)
    root=native/'probe.kicad_sch'
    commands=[cmd('create_schematic',name='probe',path=str(native),paper='A4')]
    for plan in plans():
        plan.save(expected/(plan.name+'.json'));plan.render_svg(expected/(plan.name+'.svg'))
        plan.export_native(expected/(plan.name+'.kicad_sch'))
        target=native/(plan.name+'.kicad_sch');path=str(target)
        commands.append(cmd('create_schematic',name=plan.name,path=str(native),paper='A4'))
        components=[];updates=[]
        for (ref,unit),pose in plan.placements.items():
            part=plan.parts[ref,unit]
            components.append(dict(symbol=part['lib_id'],reference=ref,value=part['value'],footprint=part['footprint'],
                                   position=dict(x=pose['at'][0],y=pose['at'][1]),rotation=pose['angle'],unit=unit))
            for name,f in pose['fields'].items():
                updates.append(dict(reference=ref,property=name,x=f['at'][0],y=f['at'][1],angle=0,visible=True))
        commands.extend([cmd('batch_add_components',schematicPath=path,components=components,auto_position_fields=False),
                         cmd('batch_set_schematic_property_positions',schematicPath=path,updates=updates)])
        for a,b in sorted(plan._edges()[0]):
            commands.append(cmd('add_schematic_wire',schematicPath=path,waypoints=[list(a),list(b)],snapToPins=False))
        for label in plan.labels:
            commands.append(cmd('add_schematic_hierarchical_label',schematicPath=path,text=label['net'],position=label['at'],
                                shape=label['direction'],orientation=0 if label['side']=='L' else 180))
        for ref,unit,n in plan.markers:
            commands.append(cmd('add_no_connect',schematicPath=path,position=plan.pin(ref,n,unit)['at']))
        x=50.8 if plan.name=='left' else 127.0; y=50.8; w=25.4;h=25.4
        commands.append(cmd('add_hierarchical_sheet',schematicPath=str(root),subsheetPath=path,sheetName=plan.name,
                            position=dict(x=x,y=y),size=dict(width=w,height=h)))
        commands.append(cmd('add_sheet_pin',schematicPath=str(root),sheetName=plan.name,pinName='LINK',pinType='bidirectional',
                            position=[x+w if plan.name=='left' else x,63.5],orientation=0 if plan.name=='left' else 180))
    commands.append(cmd('add_schematic_wire',schematicPath=str(root),waypoints=[[76.2,63.5],[127,63.5]],snapToPins=False))
    write_json(directory/'commands.json',commands)
    return expected,native,commands


def partitions_from_scene(path):
    data=netlist.build(path)
    if data['unsupported']: raise ValueError(data['unsupported'])
    groups=sorted(sorted((p['reference'],p['pin']) for p in n['pins']) for n in data['nets'] if len(n['pins'])>1)
    nc=sorted((p['reference'],p['pin']) for n in data['no_connects'] for p in n['pins'])
    return groups,nc


def native_cli(cli,args,directory,label):
    p=subprocess.run([str(cli),*map(str,args)],capture_output=True,text=True,timeout=90)
    (directory/(label+'.log')).write_text(p.stdout+'\n'+p.stderr)
    return p.returncode


def inspect_schematic(expected,native,cli):
    root=native/'probe.kicad_sch'; details={}
    for name in ('left','right'):
        want,got=geometry(expected/(name+'.kicad_sch')),geometry(native/(name+'.kicad_sch'))
        details[name]={k:{'expected':want[k],'actual':got[k]} for k in want if want[k]!=got[k]}
    g=geometry(root)
    # Root geometry is an explicit reviewed box-and-wire contract in this fixture.
    root_ok=(g['wires']==[[[76.2,63.5],[127.0,63.5]]] and len(g['sheets'])==2 and
             {s['name']: (s['at'],s['size'],[(p['name'],p['at'],p['direction']) for p in s['pins']]) for s in g['sheets']}==
             {'left':([50.8,50.8],[25.4,25.4],[('LINK',[76.2,63.5,0.0],'bidirectional')]),
              'right':([127.0,50.8],[25.4,25.4],[('LINK',[127.0,63.5,180.0],'bidirectional')])})
    expected_group=[[('R1','2'),('R2','1'),('R3','2')]];expected_nc=[('R1','1'),('R2','2'),('R3','1')]
    groups,nc=partitions_from_scene(root)
    xml=native/'native-netlist.xml';erc=native/'erc.json';plots=native/'plots';plots.mkdir()
    rc_net=native_cli(cli,['sch','export','netlist','--format','kicadxml','-o',xml,root],native,'netlist')
    rc_erc=native_cli(cli,['sch','erc','--format','json','-o',erc,'--exit-code-violations',root],native,'erc')
    rc_plot=native_cli(cli,['sch','export','svg','-o',str(plots)+'/',root],native,'plot')
    native_groups=[]
    if rc_net==0:
        native_groups=sorted(sorted((n.attrib['ref'],n.attrib['pin']) for n in net.findall('node')) for net in ET.parse(xml).findall('.//nets/net') if len(net.findall('node'))>1)
    erc_findings = [dict(type=v.get('type'),severity=v.get('severity'),description=v.get('description'))
                    for sheet in json.loads(erc.read_text()).get('sheets',[]) for v in sheet.get('violations',[])] if erc.is_file() else None
    return dict(geometry_differences=details,root_geometry_ok=root_ok,scene_groups=groups,no_connects=nc,erc_findings=erc_findings,
                scene_connectivity_ok=groups==expected_group and nc==expected_nc,native_groups=native_groups,
                native_connectivity_ok=rc_net==0 and native_groups==expected_group,
                native_erc_exit=rc_erc,native_plot_exit=rc_plot,plot_count=len(list(plots.glob('*.svg'))),
                qualified=not any(details.values()) and root_ok and groups==native_groups==expected_group and nc==expected_nc and rc_erc==rc_plot==0 and len(list(plots.glob('*.svg')))==3)


def board_pose(directory, target=False):
    b=BoardPlan(outline=[0,0,50,35],layers=['F.Cu','B.Cu'],nets=['A','B1','B2','B3','A1'],
                rules=dict(clearance_mm=.2,edge_clearance_mm=.2,hole_clearance_mm=.2,net_clearance_mm={}),
                catalog_id=digest(FOOTPRINT),package_id='synthetic-m1/1')
    fp=dict(kind='footprint',id='Test:R',native=dict(text=FOOTPRINT,sha256=digest(FOOTPRINT)))
    for ref,at,angle in [('R1',(20,15) if target else (10,10),90 if target else 0),('R2',(30,10),0),('R3',(40,10),0)]:
        b.place(dict(ref=ref,footprint='Test:R',value='100R',pins={'1':'A1' if ref=='R1' else 'A','2':'B'+ref[-1]}),fp,at,angle=angle)
    a,z=b.pad('R2','1'),b.pad('R3','1');b.track('A','F.Cu',.25,a,[a[0],6],[z[0],6],z)
    name='target' if target else 'candidate';src=directory/(name+'.json');dst=directory/(name+'.kicad_pcb')
    b.save(src);pcb_export.write_native(src,pcb_model.load(src),dst)
    return dst


def compare_board(expected,actual):
    a,b=pcb_model.load(expected),pcb_model.load(actual)
    def pads(x):return {(p.part,p.number):p for p in x.pads}
    p,q=pads(a),pads(b);diff=[]
    if set(p)!=set(q): diff.append('pad inventory')
    for k in sorted(set(p)&set(q)):
        l,r=p[k],q[k]
        if (l.net,l.at,l.layers,l.size)!=(r.net,r.at,r.layers,r.size) or l.geometry.symmetric_difference(r.geometry).area>1e-6: diff.append(f'pad {k}')
    def copper(x):return sorted((t.net,t.layer,t.width,t.geometry.normalize().wkb_hex) for t in x.tracks)
    if copper(a)!=copper(b):diff.append('stationary tracks')
    if a.outline.symmetric_difference(b.outline).area>1e-6:diff.append('outline')
    def poses(path):
        nodes=sexpr.child_all(sexpr.parse_file(path),'footprint');return {next(p[2] for p in sexpr.child_all(n,'property') if p[1]=='Reference'):(tuple(sexpr.floats(n,'at')),sexpr.value(n,'layer')) for n in nodes}
    # pcbnew can omit an explicit zero angle.
    def normalized(path):return {k:((v[0][0],v[0][1],(v[0][2] if len(v[0])>2 else 0)%360),v[1]) for k,v in poses(path).items()}
    if normalized(expected)!=normalized(actual):diff.append('footprint poses')
    if a.unsupported or b.unsupported:diff.append('unsupported geometry')
    return dict(differences=diff,qualified=not diff)


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--upstream',type=Path);ap.add_argument('--worker-python',default=sys.executable);ap.add_argument('--kicad-cli',default='kicad-cli');ap.add_argument('--output',type=Path,required=True);ap.add_argument('--prepare-only',action='store_true');args=ap.parse_args()
    out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
    expected,native,commands=prepare_schematic(out/'schematic');board=out/'pcb';board.mkdir();candidate=board_pose(board);target=board_pose(board,True)
    report=dict(upstream=UPSTREAM,status='not_run',fixture='synthetic',checks={})
    if not args.prepare_only:
        if args.upstream is None:ap.error('--upstream is required unless --prepare-only')
        upstream=args.upstream.resolve();rev=subprocess.check_output(['git','-C',str(upstream),'rev-parse','HEAD'],text=True).strip()
        if rev!=UPSTREAM:raise SystemExit('unexpected upstream revision: '+rev)
        entry=upstream/'python/kicad_interface.py'
        python=shutil.which(args.worker_python) or str(Path(args.worker_python).resolve());cli=shutil.which(args.kicad_cli) or str(Path(args.kicad_cli).resolve())
        for name,work in [('schematic',out/'schematic'),('pcb',board)]:
            try:
                if name=='schematic':
                    worker=call_worker(python,entry,commands,work/'worker')
                    # Preserve raw qualification and a distinct hybrid candidate.
                    # Never call a formatting-adapted result a raw backend pass.
                    raw=inspect_schematic(expected,native,cli)
                    result=dict(qualified=False,raw_backend=raw,raw_backend_qualified=raw['qualified'])
                    if not worker['failed']:
                        try:
                            if raw['qualified']:
                                result.update(qualified=True,mode='raw_backend')
                            else:
                                hybrid=work/'hybrid'
                                changes=adapt_label_effects(expected,native,hybrid)
                                checked=inspect_schematic(expected,hybrid,cli)
                                result.update(qualified=checked['qualified'],mode='backend_plus_label_adapter',
                                              label_adapter_changes=changes,hybrid=checked)
                        except Exception as exc:
                            result['adapter_error']=f'{type(exc).__name__}: {exc}'
                else:
                    # Map reviewed native angle, not planning clockwise angle.
                    node=next(n for n in sexpr.child_all(sexpr.parse_file(target),'footprint') if any(p[1:3]==['Reference','R1'] for p in sexpr.child_all(n,'property')))
                    x,y,angle=sexpr.floats(node,'at')
                    worker=call_worker(python,entry,[cmd('open_board',boardPath=str(candidate)),cmd('move_component',reference='R1',position=dict(x=x,y=y,unit='mm'),rotation=angle),cmd('save_board',boardPath=str(candidate))],work/'worker')
                    result=compare_board(target,candidate)
                    result['native_drc_exit']=native_cli(cli,['pcb','drc','--format','json','-o',board/'drc.json',candidate],board,'drc');result['qualified']=result['qualified'] and result['native_drc_exit']==0 and (board/'drc.json').is_file()
                result['worker_failures']=worker['failed'];result['qualified']=result['qualified'] and not worker['failed']
            except Exception as exc:
                result=dict(qualified=False,error=f'{type(exc).__name__}: {exc}');
                if (work/'worker/worker-report.json').exists():result['worker_failures']=json.loads((work/'worker/worker-report.json').read_text())['failed']
            report['checks'][name]=result;write_json(out/'report.json',report)
        report['status']=('passed_with_adapter' if report['checks']['schematic'].get('mode')=='backend_plus_label_adapter' else 'passed') if all(r['qualified'] for r in report['checks'].values()) else 'not_qualified'
    write_json(out/'report.json',report);print(json.dumps(report,indent=2))
    return 0 if args.prepare_only or report['status'] in ('passed','passed_with_adapter') else 1

if __name__=='__main__':raise SystemExit(main())
