"""Python planning uses the independent native geometry and net resolver."""
import copy
import json

import pytest

from kicad_scene import connectivity, sch, sexpr, schematic_audit
from kicad_scene.schematic_plan import SchematicPlan, PlanError, GRID
from test_schematic_audit import pair_fixture


def options(tmp_path, value='100R'):
    source = pair_fixture(tmp_path / 'fixture').read_text()
    start = source.index('(symbol "Test:R"')
    end = source.index('\n(symbol (lib_id', start)
    definition = source[start:end].rstrip()[:-1]
    # Exact library definition from the native fixture.
    assert sexpr.parse(definition)[:2] == ['symbol', 'Test:R']
    return dict(parts=[dict(ref='R1',lib_id='Test:R',value=value,pins={'1':None,'2':'JOIN'}),
                       dict(ref='R2',lib_id='Test:R',value='100R',pins={'1':'JOIN','2':None})],
                definitions={'Test:R':definition},intent_revision='m1-approved',catalog_revision='pinned-fixture')


def compose(opts):
    p = SchematicPlan(**opts)
    p.place('R1',(50.8,50.8),angle=90)
    p.place_facing(('R1','2'),('R2','1'))
    p.connect(('R1','2'),('R2','1'))
    for ref, n in [('R1','1'),('R2','2')]:
        x,y = p.placements[ref,1]['at']
        p.field(ref,'Reference',(x,y-2.54)).field(ref,'Value',(x,y)).no_connect(ref,n)
    return p


def test_shared_audit_and_serialization(tmp_path):
    opts=options(tmp_path)
    p=compose(opts)
    report=p.inspect_geometry()
    assert report['status']=='clear',report
    assert '<svg' in p.render_svg(tmp_path/'plan.svg')
    p.save(tmp_path/'plan.json')
    loaded=SchematicPlan.from_snapshot(json.loads((tmp_path/'plan.json').read_text()),**opts)
    assert loaded.snapshot()==p.snapshot()
    native=tmp_path/'main.kicad_sch'
    loaded.export_native(native)
    actual=sch.load(native)
    findings=[]
    schematic_audit.geometry_findings(actual,native,[],lambda code,*args,**kw: findings.append(code))
    assert findings==[x['code'] for x in report['findings']]
    resolved=connectivity.Resolver(native,'main').run()
    assert not resolved.unsupported
    assert sorted(sorted((pin.reference,pin.number) for pin in n.pins) for n in resolved.nets)==[[('R1','1')],[('R1','2'),('R2','1')],[('R2','2')]]
    with pytest.raises(FileExistsError): loaded.export_native(native)


def test_oversized_value_and_wrong_wire_intent(tmp_path):
    p=compose(options(tmp_path,value='100000000R'))
    assert 'TEXT_OWN_BODY' in [f['code'] for f in p.inspect_geometry()['findings']]
    p.wires[0]['net']='WRONG'
    assert any('wire intent mismatch' in s for s in p.inspect_geometry()['electrical_errors'])
    with pytest.raises(PlanError): p.export_native(tmp_path/'bad.kicad_sch')
    assert not (tmp_path/'bad.kicad_sch').exists()


@pytest.mark.parametrize('angle',[0,90,180,270])
@pytest.mark.parametrize('mirror',[None,'x','y'])
def test_pose_native_pin_endpoints(tmp_path,angle,mirror):
    p=SchematicPlan(**options(tmp_path));p.place('R1',(50.8,50.8),angle=angle,mirror=mirror)
    doc=p.scene().docs[0]
    endpoints={tuple(round(v,6) for v in i.meta['endpoint']) for i in doc.items if i.kind=='pin'}
    assert endpoints=={tuple(p.pin('R1',n)['at']) for n in ['1','2']}


def test_atomic_block_assembly(tmp_path):
    opts=options(tmp_path); p=compose(opts); dest=SchematicPlan(**opts)
    dest.append_block(p.snapshot(),offset=(GRID*4,0))
    assert dest.inspect_geometry()['status']=='clear'
    original=dest.snapshot()
    with pytest.raises(PlanError): dest.append_block(p.snapshot())
    assert dest.snapshot()==original
    stale=copy.deepcopy(original);stale['catalog_revision']='wrong'
    with pytest.raises(PlanError): SchematicPlan.from_snapshot(stale,**opts)


def test_connected_move_and_auto_fields(tmp_path):
    p=compose(options(tmp_path))
    p.move('R2', dx=GRID*2)
    assert p.inspect_geometry()['status']=='clear'
    saved=p.snapshot()
    with pytest.raises(PlanError): p.move('R2',dx=-GRID*100)
    assert p.snapshot()==saved
    p.placements['R1',1]['fields'].clear()
    assert p.auto_fields('R1')==[]
    assert p.inspect_geometry()['status']=='clear'

def test_power_symbol_flags_and_net_class(tmp_path):
    from test_erc_connectivity import lib, pin
    opts=options(tmp_path)
    opts["parts"] += [
        dict(ref="#PWR01",lib_id="GND",value="GND",pins={"1":"GND"}),
        dict(ref="#FLG01",lib_id="FLAG",value="FLAG",pins={"1":"GND"})]
    opts["definitions"].update(GND=lib("GND",[pin("power_in","1",hide=True)],power="power"),
                               FLAG=lib("FLAG",[pin("power_out","1",hide=True)],power="power"))
    opts["parts"][0]["pins"]["1"]="GND"
    plan=SchematicPlan(**opts)
    plan.place("R1",(50.8,50.8),angle=90)
    plan.place_facing(("R1","2"),("R2","1"))
    plan.connect(("R1","2"),("R2","1")).no_connect("R2","2")
    x,y=plan.pin("R1","1")["at"]
    plan.place_power("#PWR01",(x-5.08,y))
    plan.place_power("#FLG01",(x-10.16,y))
    plan.wire("GND",(x,y),(x-5.08,y),(x-10.16,y))
    for ref in ("R1","R2"):
        a,b=plan.placements[ref,1]["at"]
        plan.field(ref,"Reference",(a,b-2.54)).field(ref,"Value",(a,b))
    plan.field("#PWR01","Value",(x-5.08,y+2.54))
    plan.field("#FLG01","Value",(x-10.16,y-2.54))
    plan.net_class("GND","Power",(x-2.54,y),text_at=(x-2.54,y-5.08))
    assert not plan._electrical(plan._tree())
    root=plan._tree()
    power=[n for n in sexpr.child_all(root,"symbol") if connectivity.prop(n,"Reference").startswith("#")]
    assert all(sexpr.value(n,"on_board")=="no" and sexpr.value(n,"in_bom")=="no" for n in power)
    assert len(sexpr.child_all(root,"directive_label"))==1
    restored=SchematicPlan.from_snapshot(plan.snapshot(),**opts)
    assert restored.snapshot()==plan.snapshot()
    restored.directives[0]["net"]="JOIN"
    assert any("net class intent mismatch" in e for e in restored._electrical(restored._tree()))
