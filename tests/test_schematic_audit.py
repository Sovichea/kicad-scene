"""Native independent audit: electrical correctness is not drawing quality."""
import json
import uuid

import pytest

from kicad_scene import erc, schematic_audit as audit
from kicad_scene.cli import main
from kicad_scene import workflow_memory as wm


def uid():
    return str(uuid.uuid4())


def pair_fixture(directory, *, fragmented=False, inward=False, third=False):
    directory.mkdir(parents=True,exist_ok=True)
    root = directory/'pair.kicad_sch'
    library = '''(symbol "Test:R" (pin_names (hide yes)) (pin_numbers (hide yes))
      (property "Reference" "R" (at 0 0 0) (effects (font (size 1 1))))
      (property "Value" "R" (at 0 0 0) (effects (font (size 1 1))))
      (symbol "R_0_1" (rectangle (start -1.016 -2.54) (end 1.016 2.54) (stroke (width 0.254) (type default)) (fill (type none))))
      (symbol "R_1_1"
        (pin passive line (at 0 3.81 270) (length 1.27) (name "~" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))
        (pin passive line (at 0 -3.81 90) (length 1.27) (name "~" (effects (font (size 1 1)))) (number "2" (effects (font (size 1 1)))))))'''
    lines=[f'(kicad_sch (version 20260306) (generator "test") (uuid "{uid()}") (paper "A4") (title_block (title "Parallel test")) (lib_symbols {library})']
    placements=[('R1',60,57,'right'),('R2',65.08,68.08,'left')]
    if third:
        placements.append(('R3',100,103,'left'))
    for ref,x,field_x,anchor in placements:
        lines.append(f'''(symbol (lib_id "Test:R") (at {x} 60 0) (unit 1) (uuid "{uid()}")
          (property "Reference" "{ref}" (at {field_x} 59 0) (effects (font (size 1 1)) (justify {anchor})))
          (property "Value" "1k" (at {field_x} 61 0) (effects (font (size 1 1)) (justify {anchor}))))''')
    def wire(a,b):
        lines.append(f'(wire (pts (xy {a[0]} {a[1]}) (xy {b[0]} {b[1]})) (stroke (width 0) (type default)) (uuid "{uid()}"))')
    def label(name,at,anchor):
        lines.append(f'(label "{name}" (at {at[0]} {at[1]} 0) (effects (font (size 1 1)) (justify {anchor} bottom)) (uuid "{uid()}"))')
    for name,y,end in [('TOP',56.19,54.92),('BOTTOM',63.81,65.08)]:
        if inward and name=='TOP': end=57.46
        wire((60,y),(60,end));wire((65.08,y),(65.08,end))
        if fragmented:
            label(name,(60,end),'right');label(name,(65.08,end),'left')
        else:
            wire((60,end),(65.08,end))
            if third:
                label(name,(60,end),'right')
        if third:
            wire((100,y),(100,end))
            label(name,(100,end),'left')
    lines.append(f'(text "Two parallel resistors: qualification fixture." (at 42 42 0) (effects (font (size 1 1)) (justify left)) (uuid "{uid()}"))')
    lines.append('(embedded_fonts no))');root.write_text('\n'.join(lines))
    return root


def reference_fixture(root, path):
    record=audit.template(root)
    for b in record['blocks']:
        b.update(title='Parallel test',basis='native-reference',sources=[{'kind':'native-reference','uri':'file:test_schematic_audit.py','locator':'pair_fixture','revision':'test fixture'}],applicability='Qualification only; same symbols',symbol_arrangement='Vertical exact pins',schematic_arrangement='Two parallel branches with visible common wires',pcb_arrangement='No PCB in fixture')
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(record));return path


def test_audit_accepts_direct_circuit_and_rejects_erc_clean_label_islands(tmp_path):
    root=pair_fixture(tmp_path/'direct');refs=reference_fixture(root,tmp_path/'refs.json')
    assert erc.exit_code(erc.check(root),True)==0
    result=audit.audit(root,refs)
    assert result['status']=='pass',result['findings']
    assert result['sheets'][0]['fragmented_local_signal_nets']==0
    bad=pair_fixture(tmp_path/'bad',fragmented=True)
    assert erc.exit_code(erc.check(bad),True)==0
    result=audit.audit(bad,refs)
    assert result['status']=='fail'
    split=[f for f in result['findings'] if f['code']=='LOCAL_LABEL_ISLAND']
    assert len(split)==2
    assert all(len(f['islands'])==2 for f in split)
    assert main(['schematic-audit',str(bad),'--references',str(refs),'-o',str(tmp_path/'bad.json')])==1
    assert main(['schematic-audit',str(root),'--references',str(refs)])==0


def test_block_aware_interfaces_and_mixed_local_fragmentation(tmp_path):
    # Native electrical graph: R1/R2 form a coherent local parallel
    # circuit, R3 belongs to another block and shares both nets by labels.
    # Test the graph independently of title/frame geometry requirements.
    for fragmented in (False, True):
        root=pair_fixture(tmp_path/str(fragmented),fragmented=fragmented,third=True)
        assert erc.exit_code(erc.check(root),True)==0
        native_root,_,resolved,scopes=audit.native(root)
        blocks=[
            {'sheet':root.name,'title':'Local circuit','refs':['R1','R2']},
            {'sheet':root.name,'title':'Remote branch','refs':['R3']},
        ]
        findings=[]
        def add(code,sheet,message,**details):
            findings.append({'code':code,**details})
        stats=audit.graph_findings(native_root,resolved,scopes,add,blocks)
        sheet_stats=stats[resolved.root_scope]
        assert sheet_stats['inter_block_signal_nets']==2
        assert sheet_stats['local_signal_nets']==2
        splits=[f for f in findings if f['code']=='LOCAL_LABEL_ISLAND']
        assert len(splits)==(2 if fragmented else 0)
        assert sheet_stats['fragmented_local_signal_nets']==len(splits)
        assert all(f['blocks'][0]['title']=='Local circuit' for f in splits)
        assert all(not any(pin.startswith('R3') for group in f['islands'] for pin in group) for f in splits)

        # Incomplete or duplicated membership must not hide local defects.
        findings.clear()
        audit.graph_findings(native_root,resolved,scopes,add,blocks[:1])
        assert len([f for f in findings if f['code']=='LOCAL_LABEL_ISLAND'])==2
        findings.clear()
        audit.graph_findings(native_root,resolved,scopes,add,[*blocks,blocks[0]])
        assert len([f for f in findings if f['code']=='LOCAL_LABEL_ISLAND'])==2


def test_distinct_blocks_require_unfilled_dashed_frames(tmp_path):
    from kicad_scene import sch
    root=pair_fixture(tmp_path/'frames',third=True)
    blocks=[
        {'sheet':root.name,'title':'Local circuit','refs':['R1','R2']},
        {'sheet':root.name,'title':'Remote branch','refs':['R3']},
    ]
    original=root.read_text()
    def frame(x1,x2,stroke='dash',fill='none'):
        return f'(rectangle (start {x1} 40) (end {x2} 75) (stroke (width 0.15) (type {stroke})) (fill (type {fill})) (uuid "{uid()}"))'
    def text(value,x,y):
        return f'(text "{value}" (at {x} {y} 0) (effects (font (size 1 1)) (justify left)) (uuid "{uid()}"))'
    annotations=text('Local circuit',53,45)+text('Local note',53,48)+text('Remote branch',92,45)+text('Remote note',92,48)
    for first,second,expected in [
        (frame(50,80),frame(90,115),None),
        (frame(50,80,'solid'),frame(90,115),'BLOCK_FRAME_STYLE'),
        (frame(50,80,fill='background'),frame(90,115),'BLOCK_FRAME_STYLE'),
        (frame(50,115),'','BLOCK_FRAME'),
    ]:
        root.write_text(original.replace('(embedded_fonts no))',first+second+annotations+' (embedded_fonts no))'))
        findings=[]
        audit.geometry_findings(sch.load(root),root,blocks,lambda code,sheet,message,**kw: findings.append(code))
        frame_codes={c for c in findings if c.startswith('BLOCK_FRAME')}
        assert frame_codes==({expected} if expected else set()),findings


def test_reference_coverage_notes_and_exact_exceptions(tmp_path):
    root=pair_fixture(tmp_path/'bad',fragmented=True);refs=reference_fixture(root,tmp_path/'refs.json')
    data=json.loads(refs.read_text());data['blocks'][0]['refs']=['R1'];refs.write_text(json.dumps(data))
    assert 'REFERENCE_COVERAGE' in {f['code'] for f in audit.audit(root,refs)['findings']}
    refs=reference_fixture(root,refs);data=json.loads(refs.read_text())
    targets=[f['target'] for f in audit.audit(root,refs)['findings'] if f['code']=='LOCAL_LABEL_ISLAND']
    data['exceptions']=[{'code':'LOCAL_LABEL_ISLAND','sheet':root.name,'target':targets[0],'reason':'Specific documented exception fixture','source':'file:test'}]
    refs.write_text(json.dumps(data));report=audit.audit(root,refs)
    assert {f['target'] for f in report['exceptions']}=={targets[0]}
    assert any(f.get('target')==targets[1] for f in report['findings'])
    data['exceptions'][0]['target']='MISSING';refs.write_text(json.dumps(data))
    assert 'STALE_EXCEPTION' in {f['code'] for f in audit.audit(root,refs)['findings']}
    data['exceptions'][0]['code']='WIRE_BODY';refs.write_text(json.dumps(data))
    assert 'REFERENCE_RECORD' in {f['code'] for f in audit.audit(root,refs)['findings']}
    reference_fixture(root,refs);root.write_text(root.read_text().replace('Two parallel resistors: qualification fixture.',''))
    assert 'BLOCK_NOTE' in {f['code'] for f in audit.audit(root,refs)['findings']}


def test_reference_extraction_and_inward_pin(tmp_path):
    root=pair_fixture(tmp_path/'direct');report=audit.inspect_reference(root,refs=['R1'])
    assert len(report['symbols'])==1
    assert report['symbols'][0]['library_pin_arrangement_y_up'][0]['at']==(0.0,3.81,270.0)
    assert report['symbols'][0]['placed_pins'][0]['at_mm']==[60.,56.19]
    assert len(report['nets'])==2
    bad=pair_fixture(tmp_path/'bad',inward=True);refs=reference_fixture(bad,tmp_path/'refs.json')
    codes={f['code'] for f in audit.audit(bad,refs)['findings']}
    assert 'PIN_BACKWARD' in codes


def test_m2_recomputes_and_binds_native_sources(tmp_path):
    project=tmp_path/'project';project.mkdir();(project/'.kicad-scene.json').write_text('{"schema":"kicad-scene-workspace/1"}')
    wm.initialize(project);docs=project/'docs';(docs/'reference-research.md').write_text('fixture');(docs/'review.md').write_text('fixture review')
    wm.complete(project,'G0','a',['docs/review.md'],'fixture approval');wm.complete(project,'M1','b',['docs/review.md'],'fixture approval')
    root=pair_fixture(project/'source');refs=reference_fixture(root,docs/'schematic-references.json');name='source/pair.kicad_sch'
    with pytest.raises(ValueError,match='requires --schematic'):
        wm.complete(project,'M2','c',['docs/review.md'],'fixture approval')
    with pytest.raises(ValueError,match='run schematic-audit'):
        wm.complete(project,'M2','c',['docs/review.md'],'fixture approval',name)
    report=docs/'schematic-audit.json';report.write_text(json.dumps(audit.audit(root,refs)))
    root.write_text(root.read_text()+'\n')
    with pytest.raises(ValueError,match='stale or altered'):
        wm.complete(project,'M2','c',['docs/review.md'],'fixture approval',name)
    report.write_text(json.dumps(audit.audit(root,refs)))
    with pytest.raises(ValueError,match='requires current native schematic-render'):
        wm.complete(project,'M2','c',['docs/review.md'],'fixture approval',name)
    # Synthetic plot exercises the evidence gate only, not KiCad plotting.
    from kicad_scene import schematic_review as sr
    render=docs/'schematic-render';render.mkdir()
    svg=render/'pair.svg';svg.write_text('<svg xmlns="http://www.w3.org/2000/svg"><path d="M0 0 L1 1"/></svg>')
    _,snapshot=sr.snapshot(root)
    manifest={'schema':sr.RENDER,'kicad_version':'10.0.8',**snapshot,'plots':{'pair.svg':audit.hash_file(svg)}}
    sr.write(render/'manifest.json',manifest)
    review={'manifest_sha256':audit.hash_file(render/'manifest.json'),'sheets':{'pair.svg':{'sha256':audit.hash_file(svg),'observations':''}}}
    sr.write(render/'review.json',review)
    replay=project/'outputs'/'reproduced'/root.name;replay.parent.mkdir(parents=True);replay.write_bytes(root.read_bytes())
    compose=project/'source'/'compose.mjs';compose.write_text('// test evidence fixture')
    sr.write(docs/'schematic-reproduction.json',sr.reproduction(project,root,replay,[compose]))
    with pytest.raises(ValueError,match='actual visual inspection'):
        wm.complete(project,'M2','c',['docs/review.md'],'fixture approval',name)
    review['sheets']['pair.svg']['observations']='Synthetic test fixture review.'
    sr.write(render/'review.json',review)
    replay.write_text(replay.read_text()+'\n')
    with pytest.raises(ValueError,match='reproduction differs'):
        wm.complete(project,'M2','c',['docs/review.md'],'fixture approval',name)
    replay.write_bytes(root.read_bytes())
    assert wm.complete(project,'M2','c',['docs/review.md'],'fixture approval',name)=='M3'
    root.write_text(root.read_text()+'\n')
    assert {'stage':'M2','path':name} in wm.status(project)['stale_evidence']


def hierarchy_fixture(tmp_path, *, fragmented=False, hidden=False):
    """Two functional subsystems, connected directly or by labels only."""
    root=tmp_path/'root.kicad_sch'
    sheets=[]
    for i,(name,shape,ref_base,x,port_x) in enumerate([('source','output',1,30,50),('sink','input',3,85,85)]):
        folder=tmp_path/name
        child=pair_fixture(folder)
        text=child.read_text()
        if ref_base==3: text=text.replace('"R1"','"R3"').replace('"R2"','"R4"')
        if hidden:
            label=f'(global_label "SIG" (shape passive) (at 60 54.92 0) (effects (font (size 1 1)) (justify right)) (uuid "{uid()}"))'
        else:
            label=f'(hierarchical_label "SIG" (shape {shape}) (at 60 54.92 0) (effects (font (size 1 1)) (justify right)) (uuid "{uid()}"))'
        child.write_text(text.replace('(embedded_fonts no))',label+' (embedded_fonts no))'))
        pin='' if hidden else f'(pin "SIG" {shape} (at {port_x} 33 {0 if i==0 else 180}) (effects (font (size 1 1)) (justify {"right" if i==0 else "left"})) (uuid "{uid()}"))'
        sheets.append(f'(sheet (at {x} 30) (size 20 15) (uuid "{uid()}") (property "Sheetname" "{name}" (at {x} 28 0) (effects (font (size 1 1)))) (property "Sheetfile" "{name}/pair.kicad_sch" (at {x} 47 0) (effects (font (size 1 1)))) {pin})')
    def wire(x1,x2): return f'(wire (pts (xy {x1} 33) (xy {x2} 33)) (stroke (width 0) (type default)) (uuid "{uid()}"))'
    def label(x): return f'(label "LINK" (at {x} 33 0) (effects (font (size 1 1)) (justify left bottom)) (uuid "{uid()}"))'
    interconnect='' if hidden else (wire(50,55)+label(55)+wire(80,85)+label(80) if fragmented else wire(50,85))
    root.write_text(f'(kicad_sch (version 20260306) (uuid "{uid()}") (paper "A4") (lib_symbols) '+interconnect+' '.join(sheets)+')')
    return root


def test_root_signal_interconnects_are_visible(tmp_path):
    for mode in ('direct','fragmented','hidden'):
        folder=tmp_path/mode
        root=hierarchy_fixture(folder,fragmented=mode=='fragmented',hidden=mode=='hidden')
        refs=reference_fixture(root,folder/'refs.json')
        assert erc.exit_code(erc.check(root),True)==0,erc.check(root)['findings']
        report=audit.audit(root,refs)
        codes={f['code'] for f in report['findings']}
        if mode=='direct':
            assert 'ROOT_LABEL_ISLAND' not in codes and 'ROOT_HIDDEN_INTERFACE' not in codes
        elif mode=='fragmented':
            assert 'ROOT_LABEL_ISLAND' in codes,report
        else:
            assert 'ROOT_HIDDEN_INTERFACE' in codes and 'ROOT_NO_PORTS' in codes,report


def test_native_scene_pin_transform_agrees_with_erc(tmp_path):
    from kicad_scene import connectivity, sch
    root=pair_fixture(tmp_path/'direct')
    root.write_text(root.read_text().replace('(at 60 60 0) (unit 1)', '(at 60 60 90) (mirror x) (unit 1)'))
    resolved=connectivity.resolve(root)
    scene=sch.load(root)
    reference={s.uuid:s.reference for s in resolved.symbols}
    expected={(p.reference,p.number):p.at for p in resolved.pins}
    actual={(reference[p.parent],p.pin):connectivity.point(*p.meta['endpoint']) for p in scene.by_kind('pin')}
    assert actual==expected

def test_native_power_graphics_collisions(tmp_path):
    from kicad_scene import sch
    root=pair_fixture(tmp_path/'terminal')
    source=root.read_text()
    # Native open power graphics and a hidden zero-length pin.
    definition='''(symbol "power:TEST" (power) (pin_names (hide yes)) (pin_numbers (hide yes))
      (symbol "TEST_0_1" (polyline (pts (xy 0 0) (xy 0 -1.27) (xy -1.27 -1.27) (xy 0 -2.54) (xy 1.27 -1.27) (xy 0 -1.27)) (stroke (width 0.15) (type default)) (fill (type none))))
      (symbol "TEST_1_1" (pin power_in line (at 0 0 270) (length 0) (hide yes) (name "TEST" (effects (font (size 1 1)))) (number "1" (effects (font (size 1 1)))))))'''
    source=source.replace('(lib_symbols ', '(lib_symbols '+definition+' ',1)
    def power(ref,x,y):
        return f'(symbol (lib_id "power:TEST") (at {x} {y} 0) (unit 1) (uuid "{uid()}") (property "Reference" "{ref}" (at {x} {y} 0) (hide yes) (effects (font (size 1 1)))))'
    def wire(x,y1,y2):
        return f'(wire (pts (xy {x} {y1}) (xy {x} {y2})) (stroke (width 0.15) (type default)) (uuid "{uid()}"))'
    additions=power('#PWR01',60,58)+power('#PWR02',90,50)+power('#PWR03',90,51)+power('#PWR04',100,50)+wire(100,50,54)+power('#PWR05',110,50)+wire(110,46,50)
    root.write_text(source.replace('(embedded_fonts no))',additions+' (embedded_fonts no))'))
    doc=sch.load(root).docs[0]
    findings=[]
    audit.terminal_geometry_findings(doc,root.name,lambda code,sheet,message,**kw:findings.append((code,kw)))
    assert {'TERMINAL_BODY','TERMINAL_TERMINAL','WIRE_TERMINAL'} <= {code for code,_ in findings},findings
    legal=next(i.uid for i in doc.items if i.kind=='symbol' and i.ref=='#PWR05')
    assert not any(legal in kw['items'] for _,kw in findings),findings

def test_native_connected_wire_body_clearance(tmp_path):
    from kicad_scene import sch
    root=pair_fixture(tmp_path/'clearance')
    source=root.read_text()
    # The vertical branch joins the existing TOP rail and runs next to R1.
    wire=f'(wire (pts (xy 61.5 54.92) (xy 61.5 62)) (stroke (width 0.15) (type default)) (uuid "{uid()}"))'
    root.write_text(source.replace('(embedded_fonts no))',wire+' (embedded_fonts no))'))
    doc=sch.load(root).docs[0]
    warnings=[]
    audit.terminal_geometry_findings(doc,root.name,lambda *a,**kw:None,warnings)
    symbol=next(i.uid for i in doc.items if i.kind=='symbol' and i.ref=='R1')
    assert any(w['items'][0]==symbol and 0<w['clearance_mm']<1.27 for w in warnings),warnings

def test_root_quality_gate_from_native_geometry(tmp_path):
    root=hierarchy_fixture(tmp_path)
    refs=reference_fixture(root,tmp_path/'refs.json')
    record=json.loads(refs.read_text())
    record['root_overview']={'description':'Signal chain','specifications':['Two passive stages'],'paper':'A4'}
    refs.write_text(json.dumps(record))
    missing=audit.audit(root,refs)
    assert {'ROOT_TITLE','ROOT_DESCRIPTION','ROOT_SPECIFICATIONS'} <= {f['code'] for f in missing['findings']}
    def text(s,y,size):
        return f'(text "{s}" (at 30 {y} 0) (effects (font (size {size} {size})) (justify left)) (uuid "{uid()}"))'
    source=root.read_text().replace('(lib_symbols)', '(title_block (title "System overview")) (lib_symbols) '+text('System overview',90,2.54)+text('Signal chain',95,1.27)+text('Two passive stages',98,1.27))
    root.write_text(source)
    result=audit.audit(root,refs)
    assert not any(f['code'].startswith('ROOT_') for f in result['findings']),result
    assert result['root_quality']['wire_length_mm']==35
    root.write_text(source.replace('(paper "A4")','(paper "A2")'))
    assert 'ROOT_PAPER' in {f['code'] for f in audit.audit(root,refs)['findings']}
    root.write_text(source.replace('(xy 50 33) (xy 85 33)','(xy 50 33) (xy 85 33)')[:-1]+f'(wire (pts (xy 60 33) (xy 60 80)) (stroke (width 0) (type default)) (uuid "{uid()}")))')
    assert 'ROOT_WIRE_DETOUR' in {f['code'] for f in audit.audit(root,refs)['findings']}

def test_native_drafting_frame_and_label_collisions_even_single_block(tmp_path):
    from kicad_scene import sch
    root=pair_fixture(tmp_path/'drafting')
    source=root.read_text()
    frame=f'(rectangle (start 60 40) (end 85 75) (stroke (width 0.15) (type dash)) (fill (type none)) (uuid "{uid()}"))'
    def label(name,x,y):
        return f'(hierarchical_label "{name}" (shape passive) (at {x} {y} 0) (effects (font (size 1.27 1.27)) (justify left)) (uuid "{uid()}"))'
    wire=f'(wire (pts (xy 100 90) (xy 125 90)) (stroke (width 0) (type default)) (uuid "{uid()}"))'
    field=source.replace('(at 68.08 59 0)','(at 86 59 0)')
    root.write_text(field.replace('(embedded_fonts no))',frame+label('USB_VBUS_SENSE',100,90)+label('USB_DP',101,90)+wire+' (embedded_fonts no))'))
    findings=[]
    audit.drafting_geometry_findings(sch.load(root).docs[0],root.name,lambda code,sheet,message,**kw: findings.append(code))
    assert {'SYMBOL_BLOCK_CLEARANCE','FIELD_OUTSIDE_BLOCK','LABEL_WIRE_COLLISION','LABEL_LABEL_COLLISION'} <= set(findings),findings

def test_native_diagonal_wiring_only_uart_crossovers(tmp_path):
    from types import SimpleNamespace as NS
    root=tmp_path/'root.kicad_sch';scope='root'
    def wire(a,b):
        return NS(sheet=scope,uuid=uid(),a=a,b=b,bus=False)
    a=wire((0,0),(2540000,2540000));b=wire((0,2540000),(2540000,0))
    def check(names,ws=(a,b),junctions=()):
        resolved=NS(wires=list(ws),pins=[],labels=[],no_connects=[],junctions=list(junctions),
                    all_nets=[NS(root=i,name=n,driver_names=[],wires=[w]) for i,(n,w) in enumerate(zip(names,ws))])
        findings=[]
        audit.diagonal_wiring_findings(root,resolved,{scope:(root,None)},lambda code,*args,**kw:findings.append(code))
        return findings
    assert not check(['UART0_TX','UART0_RX'])
    assert check(['DATA_A','DATA_B'])==['DIAGONAL_WIRE']*2
    assert check(['TX','RX'],junctions=[(scope,(1270000,1270000),None)])==['DIAGONAL_WIRE']*2
    assert check(['TX'],(a,))==['DIAGONAL_WIRE']


def test_native_resistor_internal_value_orientation(tmp_path):
    from kicad_scene import sch
    root=pair_fixture(tmp_path)
    source=root.read_text()
    def findings(angle,field='Value',x=60,y=60):
        import re
        text=source.replace('(at 60 60 0) (unit 1)',f'(at 60 60 {angle}) (unit 1)',1)
        old_y=61 if field=='Value' else 59
        text=text.replace(f'(at 57 {old_y} 0)',f'(at {x} {y} {(-angle)%180})',1)
        assert text!=source
        root.write_text(text)
        found=[]
        audit.geometry_findings(sch.load(root),root,[],lambda code,*args,**kw:found.append(code))
        return found
    assert 'TEXT_OWN_BODY' not in findings(90)
    assert 'TEXT_OWN_BODY' in findings(0)
    assert 'TEXT_OWN_BODY' in findings(90,'Reference')
    assert 'TEXT_OWN_BODY' in findings(90,x=62)


@pytest.mark.parametrize('value,offset,blocked', [('100R',0,False),('100R',.1,False),('100R',.2,True),('100R',.5,True),('10000R',0,True)])
def test_native_resistor_value_outline_tolerance(tmp_path,value,offset,blocked):
    from kicad_scene import sch
    root=pair_fixture(tmp_path)
    source=root.read_text().replace('(at 60 60 0) (unit 1)','(at 60 60 90) (unit 1)',1)
    source=source.replace('(property "Value" "1k" (at 57 61 0) (effects (font (size 1 1)) (justify right)))',
                          f'(property "Value" "{value}" (at {60+offset} 60 90) (effects (font (size 1.27 1.27))))',1)
    assert f'"{value}"' in source
    root.write_text(source)
    found=[]
    audit.geometry_findings(sch.load(root),root,[],lambda code,*args,**kw:found.append((code,kw)))
    own=[kw for code,kw in found if code=='TEXT_OWN_BODY']
    assert bool(own)==blocked,found
    if blocked:
        assert own[0]['clearance_mm'] < own[0]['minimum_clearance_mm']
        assert own[0]['tolerance_mm']==pytest.approx(.15)
