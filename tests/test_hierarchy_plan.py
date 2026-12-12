"""Reviewed root geometry and independent connectivity, with optional real KiCad."""
import copy
import json
import shutil
import subprocess
import xml.etree.ElementTree as ET

import pytest

from kicad_scene import connectivity, sexpr, sch
from kicad_scene.hierarchy_plan import HierarchyPlan
from kicad_scene.schematic_plan import SchematicPlan, PlanError, GRID
from test_schematic_plan_python import options


def child_plans(tmp_path):
    opts=options(tmp_path)
    common={k:opts[k] for k in ('definitions','intent_revision','catalog_revision')}
    common['project']='fixture'
    def child(name,ref,port,mirror=None):
        p=SchematicPlan([dict(ref=ref,lib_id='Test:R',value='100R',footprint='Test:R',pins={'1':None,'2':port})],**common,name=name,ports=[port])
        p.place(ref,(50.8,50.8),angle=90,mirror=mirror).field(ref,'Reference',(50.8,48.26)).field(ref,'Value',(50.8,50.8)).no_connect(ref,'1')
        pin=p.pin(ref,'2');at=[round(a+v*3*GRID,6) for a,v in zip(pin['at'],pin['outward'])]
        p.wire(port,pin['at'],at).label(port,at,kind='port',side='R' if pin['outward'][0]>0 else 'L')
        assert p.inspect_geometry()['status']=='clear',p.inspect_geometry()
        return p
    return child('left','R1','FROM'),child('right','R2','TO','y')


def compose(tmp_path):
    left,right=child_plans(tmp_path)
    p=HierarchyPlan('fixture',intent_revision=left.intent_revision,catalog_revision=left.catalog_revision)
    p.add_sheet(left,at=(50.8,50.8),size=(25.4,25.4),ports={'FROM':dict(net='LINK',side='R',offset=12.7)})
    p.add_sheet(right,at=(127,50.8),size=(25.4,25.4),ports={'TO':dict(net='LINK',side='L',offset=12.7)})
    p.connect(('left','FROM'),('right','TO'))
    return p,left,right


def test_hierarchy_geometry_and_exact_reproduction(tmp_path):
    p,left,right=compose(tmp_path)
    report=p.inspect_geometry();assert report['status']=='clear',report
    assert '<svg' in p.render_svg()
    assert len(p.scene().docs)==3
    p.save(tmp_path/'root.json')
    replay=HierarchyPlan.from_snapshot(json.loads((tmp_path/'root.json').read_text()),{'left':left,'right':right})
    assert replay.snapshot()==p.snapshot()
    first=p.export_native(tmp_path/'first');second=replay.export_native(tmp_path/'second')
    assert {f.name:f.read_bytes() for f in first.parent.iterdir()}=={f.name:f.read_bytes() for f in second.parent.iterdir()}
    resolved=connectivity.Resolver(first,'fixture').run()
    assert not resolved.unsupported
    assert sorted(sorted((x.reference,x.number) for x in n.pins) for n in resolved.nets if len(n.pins)>1)==[[('R1','2'),('R2','2')]]
    root=sexpr.parse_file(first)
    for s in sexpr.child_all(root,'sheet'):
        file=connectivity.prop(s,'Sheetfile')
        child=sexpr.parse_file(first.parent/file)
        scope='/'+sexpr.value(root,'uuid')+'/'+sexpr.value(s,'uuid')
        for sym in sexpr.child_all(child,'symbol'):
            assert sexpr.find(sym,'path')[1]==scope
    with pytest.raises(FileExistsError):p.export_native(first.parent)


@pytest.mark.parametrize('fault',['wire_net','fragment','overlap','missing_port','wrong_revision','stale_snapshot','wire_through_sheet'])
def test_hierarchy_rejects_defects(tmp_path,fault):
    p,left,right=compose(tmp_path)
    if fault=='missing_port':
        del p.children['right']
        with pytest.raises(PlanError,match='port mapping'): p.add_sheet(right,at=(127,50.8),size=(25.4,25.4),ports={})
        return
    if fault=='wrong_revision':
        del p.children['right'];right.catalog_revision='changed'
        with pytest.raises(PlanError,match='revision'):p.add_sheet(right,at=(127,50.8),size=(25.4,25.4),ports={'TO':dict(net='LINK',side='L',offset=12.7)})
        return
    if fault=='stale_snapshot':
        left.note('Changed', (38.1,38.1))
        with pytest.raises(PlanError,match='stale child'):HierarchyPlan.from_snapshot(p.snapshot(),{'left':left,'right':right})
        return
    if fault=='wire_net':p.wires[0]['net']='OTHER'
    elif fault=='fragment':p.wires=[]
    elif fault=='overlap':p.children['right']['at']=[50.8,50.8]
    elif fault=='wire_through_sheet':p.wire('LINK',(76.2,63.5),(50.8,63.5))
    report=p.inspect_geometry();assert report['status']=='review',report
    with pytest.raises(PlanError):p.export_native(tmp_path/'bad')
    assert not (tmp_path/'bad').exists()


def test_native_hierarchy_cli(tmp_path):
    cli=shutil.which('kicad-cli')
    if not cli:pytest.skip('native KiCad CLI unavailable')
    p,left,right=compose(tmp_path);root=p.export_native(tmp_path/'native')
    # Isolated fixture libraries; no ERC suppression. Same library as reviewed.
    lib=left.definitions['Test:R'].replace('(symbol "Test:R"','(symbol "R"',1)
    (root.parent/'Test.kicad_sym').write_text('(kicad_symbol_lib (version 20241209) (generator "fixture") '+lib+')\n')
    (root.parent/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Test") (type "KiCad") (uri "${KIPRJMOD}/Test.kicad_sym") (options "") (descr "fixture")))\n')
    pretty=root.parent/'Test.pretty';pretty.mkdir()
    (pretty/'R.kicad_mod').write_text('(footprint "R" (version 20260206) (generator "pcbnew") (layer "F.Cu") (pad "1" smd rect (at -1 0) (size 0.8 1) (layers "F.Cu" "F.Paste" "F.Mask")) (pad "2" smd rect (at 1 0) (size 0.8 1) (layers "F.Cu" "F.Paste" "F.Mask")))')
    (root.parent/'fp-lib-table').write_text('(fp_lib_table (version 7) (lib (name "Test") (type "KiCad") (uri "${KIPRJMOD}/Test.pretty") (options "") (descr "fixture")))\n')
    root.with_suffix('.kicad_pro').write_text('{}\n')
    xml=root.parent/'netlist.xml';plots=root.parent/'plots';plots.mkdir();erc=root.parent/'erc.json'
    for args in [['sch','export','netlist','--format','kicadxml','-o',str(xml),str(root)],['sch','export','svg','-o',str(plots)+'/',str(root)],['sch','erc','--format','json','--exit-code-violations','-o',str(erc),str(root)]]:
        run=subprocess.run([cli,*args],capture_output=True,text=True,timeout=90)
        assert run.returncode==0,run.stdout+run.stderr+(erc.read_text() if erc.exists() else '')
    assert len(list(plots.glob('*.svg')))==3
    groups=sorted(sorted((n.attrib['ref'],n.attrib['pin']) for n in net.findall('node')) for net in ET.parse(xml).findall('.//nets/net') if len(net.findall('node'))>1)
    assert groups==[[('R1','2'),('R2','2')]]


def test_headless_hierarchy_compiler_preserves_root(tmp_path):
    from kicad_scene.headless_backend import BackendError, scoped_commands
    from kicad_scene.headless_compose import hierarchy_commands
    p,left,right=compose(tmp_path)
    with pytest.raises(BackendError,match='mirror'):hierarchy_commands(p)
    # Recreate the reviewed child as an unmirrored, supported worker pose.
    opts=right._options();unmirrored=SchematicPlan(**opts)
    unmirrored.place('R2',(50.8,50.8),angle=90).field('R2','Reference',(50.8,48.26)).field('R2','Value',(50.8,50.8)).no_connect('R2','1')
    pin=unmirrored.pin('R2','2');end=[round(a+v*3*GRID,6) for a,v in zip(pin['at'],pin['outward'])]
    unmirrored.wire('TO',pin['at'],end).label('TO',end,kind='port',side='R' if pin['outward'][0]>0 else 'L')
    del p.children['right']
    p.add_sheet(unmirrored,at=(127,50.8),size=(25.4,25.4),ports={'TO':dict(net='LINK',side='L',offset=12.7)})
    before=p.snapshot();commands=hierarchy_commands(p);assert p.snapshot()==before
    pins=[c['params'] for c in commands if c['command']=='add_sheet_pin']
    assert [(v['sheetName'],v['pinName'],v['position']) for v in pins]==[('left','FROM',[76.2,63.5]),('right','TO',[127,63.5])]
    root_wires=[c['params']['waypoints'] for c in commands if c['command']=='add_schematic_wire' and c['params']['schematicPath']=='fixture.kicad_sch']
    assert root_wires==[[[76.2,63.5],[127,63.5]]]
    assert len(scoped_commands(commands,tmp_path))==len(commands)
