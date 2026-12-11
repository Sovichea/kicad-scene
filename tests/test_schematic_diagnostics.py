"""Actionable native diagnostic regressions, including optional KiCad oracle."""
import json
import os
import re
import shutil
import subprocess
import uuid
import xml.etree.ElementTree as ET

import pytest

from kicad_scene import schematic_audit as audit, schematic_diagnostics as diag, sch
from kicad_scene.cli import main
from test_schematic_audit import pair_fixture, reference_fixture


def uid():
    return str(uuid.uuid4())


def test_pin_identity_and_intersection(tmp_path):
    root = pair_fixture(tmp_path / 'inward', inward=True)
    # Library order intentionally differs from physical numbering; actual
    # instance pin UUID is not the synthetic renderer index.
    source = root.read_text().replace('(number "1"', '(number "17"')
    pin_uuid = uid()
    source = source.replace('(property "Reference" "R1"',
                            f'(pin "17" (uuid "{pin_uuid}")) (property "Reference" "R1"')
    root.write_text(source)
    refs = reference_fixture(root, tmp_path / 'refs.json')
    report = audit.audit(root, refs)
    f = next(f for f in report['findings'] if f['code'] == 'PIN_BACKWARD'
             and any(o.get('ref') == 'R1' for o in f['objects']))
    p = next(o for o in f['objects'] if o['kind'] == 'pin')
    assert p['pin_number'] == '17'
    assert p['item_id'].endswith(':pin:0')
    assert p['native_uuid'] == pin_uuid
    assert p['native_uuid_kind'] == 'pin'
    assert p['ref'] == 'R1' and p['value'] == '1k' and p['lib_id'] == 'Test:R'
    assert p['connection_mm'] == [60, 56.19]
    assert p['body_end_mm'] == [60, 57.46]
    assert p['outward'] == {'unit_vector': [0, -1], 'direction': 'up'}
    assert p['nets']
    assert 'R1 pin 17' in f['message']
    assert f['escape']['wire_arms'][0]['direction'] == 'down'
    assert f['escape']['wire_arms'][0]['endpoints_mm'] == [[60,56.19],[60,57.46]]
    assert f['escape']['wire_arms'][0]['item_id'] in f['items']
    # A segment crosses the actual closed body, not just its union bbox.
    wire_uuid = uid()
    root.write_text(root.read_text().replace('(embedded_fonts no))',
        f'(wire (pts (xy 59 60) (xy 61 60)) (stroke (width 0) (type default)) (uuid "{wire_uuid}")) (embedded_fonts no))'))
    report = audit.audit(root, refs)
    body = next(f for f in report['findings'] if f['code']=='WIRE_BODY' and wire_uuid in f['items'])
    assert body['intersection_length_mm'] > 1
    assert body['intersection_location_mm'][1] == 60
    assert body['body_polygon_mm']
    assert any(o['native_uuid'] == wire_uuid for o in body['objects'])
    assert any(o.get('ref') == 'R1' for o in body['objects'])


def test_freshness_and_filtered_cli(tmp_path, capsys):
    root=pair_fixture(tmp_path/'fixture',inward=True)
    refs=reference_fixture(root,tmp_path/'refs.json')
    report=audit.audit(root,refs)
    assert report['generated_at'].endswith('+00:00')
    assert audit.freshness(root,refs,report)['status']=='fresh'
    saved=tmp_path/'audit.json';saved.write_text(json.dumps(report))
    assert main(['schematic-audit',str(root),'--references',str(refs),'--check-report',str(saved)])==0
    assert json.loads(capsys.readouterr().out)['status']=='fresh'
    svg=tmp_path/'diagnostic.svg'
    args=['schematic-diagnose',str(root),'--references',str(refs),'--sheet',root.name,
          '--ref','R1','--pin','1','--code','PIN_BACKWARD','--json','--svg',str(svg)]
    assert main(args)==0
    result=json.loads(capsys.readouterr().out)
    assert result['finding_total']==1
    assert result['findings'][0]['code']=='PIN_BACKWARD'
    selected=result['inspections'][0]['selected']
    p=next(o for o in selected if o['kind']=='pin')
    assert p['connected_wires']
    assert all(o.get('pin_number')=='1' for o in selected)
    assert ET.parse(svg).getroot().tag.endswith('svg')
    assert main(['schematic-diagnose',str(root),'--references',str(refs),'--uuid',p['item_id']])==0
    assert 'R1 pin 1' in capsys.readouterr().out
    root.write_text(root.read_text()+'\n')
    assert audit.freshness(root,refs,report)['changed']==['sources']
    assert main(['schematic-audit',str(root),'--references',str(refs),'--check-report',str(saved)])==1
    assert json.loads(capsys.readouterr().out)['status']=='stale'
    new=audit.audit(root,refs)
    refs.write_text(refs.read_text()+'\n')
    assert audit.freshness(root,refs,new)['changed']==['references_sha256']
    assert 'auditor' in audit.freshness(root,refs,{**new,'auditor':{}})['changed']
    root.with_suffix('.kicad_pro').write_text('{}')
    assert 'config_sha256' in audit.freshness(root,refs,new)['changed']


# Independent integer cardinal transform. Library coordinates are y-up.
# A distinct asymmetric pin location and angle make axis/mirror mistakes visible.
def expected(local, origin, angle, mirror):
    x,y=local
    x,y={0:(x,-y),90:(-y,-x),180:(-x,y),270:(y,x)}[angle]
    if mirror=='x': y=-y
    if mirror=='y': x=-x
    return origin[0]+x,origin[1]+y


def rotation_fixture(tmp_path):
    root=tmp_path/'rotations.kicad_sch';root_id=uid()
    def pin(number,name,x,y,angle):
        return f'''(pin passive line (at {x} {y} {angle}) (length 2.54)
             (name "{name}" (effects (font (size 1 1)))) (number "{number}" (effects (font (size 1 1)))))'''
    library=f'''(symbol "Test:Asym" (pin_names (offset 0.5)) (in_bom yes) (on_board yes)
      (property "Reference" "U" (at 0 0 0) (effects (font (size 1 1))))
      (property "Value" "Asym" (at 0 0 0) (effects (font (size 1 1))))
      (symbol "Asym_0_1" (rectangle (start -2.54 2.54) (end 2.54 -2.54) (stroke (width .15) (type default)) (fill (type none))))
      (symbol "Asym_1_1" {pin('17','CS',-5.08,1.27,0)} {pin('2','IO',1.27,-5.08,90)})
      (symbol "Asym_2_1" {pin('A8','MODE',5.08,-1.27,180)}))'''
    lines=[f'(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0") (uuid "{root_id}") (paper "A4") (lib_symbols {library})']
    targets={}
    for i,(angle,mirror) in enumerate((a,m) for a in (0,90,180,270) for m in (None,'x','y')):
        ref=f'U{i+1}';origin=(25.4+(i%4)*50.8,25.4+(i//4)*50.8)
        for unit in (1,2):
            # Distinct units share ref, but each has separate symbol/pin UUIDs.
            o=(origin[0]+(unit-1)*17.78,origin[1]);sid=uid()
            pins=[('17','CS',(-5.08,1.27),(-2.54,1.27)),('2','IO',(1.27,-5.08),(1.27,-2.54))] if unit==1 else [('A8','MODE',(5.08,-1.27),(2.54,-1.27))]
            mirror_expr=f'(mirror {mirror})' if mirror else ''
            lines.append(f'''(symbol (lib_id "Test:Asym") (at {o[0]:.6f} {o[1]:.6f} {angle}) {mirror_expr} (unit {unit}) (body_style 1) (in_bom yes) (on_board yes) (dnp no) (uuid "{sid}")
                (property "Reference" "{ref}" (at {o[0]:.6f} {o[1]-8:.6f} 0) (effects (font (size 1 1))))
                (property "Value" "Asym" (at {o[0]:.6f} {o[1]+8:.6f} 0) (effects (font (size 1 1))))
                (instances (project "rotations" (path "/{root_id}" (reference "{ref}") (unit {unit}))))''')
            for number,name,local,body in pins:
                puid=uid();lines.append(f'(pin "{number}" (uuid "{puid}"))')
                a=expected(local,o,angle,mirror); b=expected(body,o,angle,mirror)
                net=f'N_{ref}_{number}'
                targets[ref,number]=(sid,puid,a,b,net,unit)
            lines.append(')')
            for number,name,local,body in pins:
                sid,puid,a,b,net,unit=targets[ref,number]
                # All pins get a labelled outward stub. Netlist oracle will
                # only attach this exact named net if the native anchor agrees.
                c=(2*a[0]-b[0],2*a[1]-b[1])
                lines.append(f'(wire (pts (xy {a[0]:.6f} {a[1]:.6f}) (xy {c[0]:.6f} {c[1]:.6f})) (stroke (width 0) (type default)) (uuid "{uid()}"))')
                lines.append(f'(label "{net}" (at {c[0]:.6f} {c[1]:.6f} 0) (effects (font (size 1 1)) (justify left bottom)) (uuid "{uid()}"))')
    lines.append('(sheet_instances (path "/" (page "1"))) (embedded_fonts no))')
    root.write_text('\n'.join(lines));return root,targets


def test_all_cardinal_mirror_and_units(tmp_path):
    root,targets=rotation_fixture(tmp_path)
    r,_,resolved,scopes=audit.native(root)
    index=diag.DiagnosticIndex(r,resolved,scopes,sch.load(root))
    scope=resolved.root_scope
    assert len(targets)==36
    for (ref,number),(sid,puid,a,b,net,unit) in targets.items():
        p=next(o for o in index.inspect(root.name,scope,ref=ref,pin=number)['selected'] if o['kind']=='pin')
        assert p['native_uuid']==puid
        assert p['symbol_uuid']==sid
        assert p['unit']==unit
        assert p['connection_mm']==pytest.approx(a)
        assert p['body_end_mm']==pytest.approx(b)
        assert net in [n.lstrip('/') for n in p['nets']]
        assert p['connected_wires']
    findings=[]
    audit.geometry_findings(sch.load(root),root,[],lambda code,*a,**k:findings.append(code))
    assert not {'PIN_BACKWARD','PIN_NO_STRAIGHT_ESCAPE'}.intersection(findings)


def test_cardinal_mirror_against_kicad_netlist(tmp_path):
    cli=os.environ.get('KICAD_CLI') or shutil.which('kicad-cli')
    if not cli: pytest.skip('native KiCad CLI not available')
    root,targets=rotation_fixture(tmp_path)
    out=tmp_path/'native.xml'
    result=subprocess.run([cli,'sch','export','netlist','--format','kicadxml','-o',str(out),str(root)],capture_output=True,text=True,timeout=60)
    assert result.returncode==0, result.stderr+result.stdout
    native={}
    for net in ET.parse(out).findall('.//nets/net'):
        for node in net.findall('node'):
            native[node.attrib['ref'],node.attrib['pin']]=net.attrib['name'].lstrip('/')
    assert {key:native[key] for key in targets}=={key:data[4] for key,data in targets.items()}
    plots=tmp_path/'native-svg';plots.mkdir()
    result=subprocess.run([cli,'sch','export','svg','-o',str(plots),str(root)],capture_output=True,text=True,timeout=60)
    assert result.returncode==0,result.stderr+result.stdout
    native_svg=next(plots.glob('*.svg'))
    # Native SVG uses mm coordinates. Match the exact pin strokes, not just
    # the wire stubs or the net names.
    segments=set()
    for element in ET.parse(native_svg).getroot().iter():
        match=re.fullmatch(r'M(-?[0-9.]+) +(-?[0-9.]+)\s+L(-?[0-9.]+) +(-?[0-9.]+)\s*',element.get('d',''))
        if match:
            x0,y0,x1,y1=(round(float(v),4) for v in match.groups())
            segments.add(frozenset(((x0,y0),(x1,y1))))
    for _,_,a,b,_,_ in targets.values():
        assert frozenset(tuple(round(v,4) for v in p) for p in (a,b)) in segments


def test_repeated_sheet_instances_use_scoped_reference_and_net(tmp_path):
    # Reuse the exact same child file twice, with different instance annotations.
    child=pair_fixture(tmp_path,inward=True)
    child=child.rename(tmp_path/'child.kicad_sch')
    rid,s1,s2=uid(),uid(),uid()
    text=child.read_text()
    for ref,other in [('R1','R101'),('R2','R102')]:
        token=f'(property "Reference" "{ref}"'
        instances=f'(instances (project "main" (path "/{rid}/{s1}" (reference "{ref}") (unit 1)) (path "/{rid}/{s2}" (reference "{other}") (unit 1)))) '
        text=text.replace(token,instances+token)
    child.write_text(text)
    root=tmp_path/'main.kicad_sch'
    root.write_text(f'''(kicad_sch (version 20260306) (generator "test") (uuid "{rid}") (paper "A4") (lib_symbols)
      (sheet (at 30 30) (size 30 20) (uuid "{s1}") (property "Sheetname" "A" (at 30 30 0)) (property "Sheetfile" "child.kicad_sch" (at 30 50 0)))
      (sheet (at 100 30) (size 30 20) (uuid "{s2}") (property "Sheetname" "B" (at 100 30 0)) (property "Sheetfile" "child.kicad_sch" (at 100 50 0))))''')
    refs=tmp_path/'missing-references.json'
    report,index=audit.audit(root,refs,context=True)
    f=next(f for f in report['findings'] if f['code']=='PIN_BACKWARD')
    pins=[o for o in f['objects'] if o['kind']=='pin']
    assert {o['ref'] for o in pins}=={'R1','R101'} or {o['ref'] for o in pins}=={'R2','R102'}
    assert set(f['instance_paths'])=={f'/{rid}/{s1}',f'/{rid}/{s2}'}
    selected=diag.query(report,index,sheet=child.name,scope=f'/{rid}/{s2}',ref='R101',code='PIN_BACKWARD')
    assert selected['finding_total']==1
    assert all(o['scope']==f'/{rid}/{s2}' for o in selected['findings'][0]['objects'])
    local,index=audit.audit(root,refs,context=True,local_sheet=child.name,local_scope=f'/{rid}/{s2}')
    assert local['status']=='not_run' and local['erc']['status']=='not_run'
    assert local['schema']!='kicad-scene-schematic-audit/1'
    assert audit.freshness(root,refs,local)['status']=='stale'
    assert {f['code'] for f in local['findings']} >= {'PIN_BACKWARD'}


def test_perpendicular_pin_escape_lists_wire_and_direction(tmp_path):
    root=pair_fixture(tmp_path/'perpendicular')
    root.write_text(root.read_text().replace('(xy 60 56.19) (xy 60 54.92)',
                                             '(xy 60 56.19) (xy 58.73 56.19)'))
    refs=reference_fixture(root,tmp_path/'refs.json')
    report=audit.audit(root,refs)
    f=next(f for f in report['findings'] if f['code']=='PIN_NO_STRAIGHT_ESCAPE')
    assert f['escape']['outward']['direction']=='up'
    assert f['escape']['wire_arms'][0]['direction']=='left'
    assert len(f['items'])==2
    assert {o['kind'] for o in f['objects']}=={'wire','pin'}
