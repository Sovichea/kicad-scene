import hashlib
import pytest
from kicad_scene.board_plan import BoardPlan
from kicad_scene import pcb_export,pcb_model

RAW='''(footprint "Resistor" (version 20260206) (generator "pcbnew") (layer "F.Cu")
(property "Reference" "REF**" (at 0 -2 0) (layer "F.SilkS") (effects (font (size 1 1) (thickness 0.15))))
(property "Value" "R" (at 0 2 0) (layer "F.Fab") (effects (font (size 1 1) (thickness 0.15))))
(fp_rect (start -2 -1) (end 2 1) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
(pad "1" smd roundrect (at -1 0) (size 0.8 1) (layers "F.Cu" "F.Paste" "F.Mask") (roundrect_rratio 0.2))
(pad "2" smd rect (at 1 0) (size 0.8 1) (layers "F.Cu" "F.Paste" "F.Mask")))'''
FOOTPRINT=dict(kind='footprint',id='Test:R',native=dict(text=RAW,sha256=hashlib.sha256(RAW.encode()).hexdigest()))

def board():
    return BoardPlan(outline=[0,0,40,30],layers=['F.Cu','B.Cu'],nets=['A','B'],
             rules=dict(clearance_mm=.2,edge_clearance_mm=.2,hole_clearance_mm=.2,net_clearance_mm={}),catalog_id='catalog',package_id='package')

def part(ref):
    return dict(ref=ref,footprint='Test:R',value='100R',pins={'1':'A','2':'B'})

@pytest.mark.parametrize('side',['F.Cu','B.Cu'])
@pytest.mark.parametrize('angle',[0,90,180,270])
def test_native_footprint_pose_and_export(tmp_path,side,angle):
    b=board().place(part('R1'),FOOTPRINT,(15,15),angle=angle,side=side)
    assert len(b.snapshot()['pads'])==2
    assert b.pad('R1','1',layer=side)!=b.pad('R1','2',layer=side)
    assert '<svg' in b.render_svg()
    path=tmp_path/'board.json'; b.save(path)
    report=pcb_export.write_native(path,pcb_model.load(path),tmp_path/'board.kicad_pcb')
    assert report['native_placement_geometry_parity']['status']=='passed',report


def test_board_authoring_atomic_and_physical_audit():
    b=board().place(part('R1'),FOOTPRINT,(8,10)).place(part('R2'),FOOTPRINT,(20,10))
    old=b.snapshot()
    with pytest.raises(ValueError): b.place(part('R3'),FOOTPRINT,(0,0))
    assert b.snapshot()==old
    with pytest.raises(ValueError): b.track('BAD','F.Cu',.25,[1,1],[2,2])
    assert b.snapshot()==old
    p1,p2=b.pad('R1','1'),b.pad('R2','1')
    b.track('A','F.Cu',.25,p1,[p1[0],6],[p2[0],6],p2)
    audit=b.inspect_geometry()
    assert audit['nets']['A']['components']==1
    assert audit['nets']['B']['components']==2
