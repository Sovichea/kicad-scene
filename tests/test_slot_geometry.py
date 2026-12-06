"""Slot geometry contract: preserve orientation, width and electrical identity."""
import pytest
from shapely.geometry import Point
from kicad_scene.drill_geometry import slot_geometry, internal_drill
from kicad_scene import pcb_model, drc


@pytest.mark.parametrize("size,angle,bounds", [
    ([1,3],0,(-.5,-1.5,.5,1.5)),
    ([1,3],90,(-1.5,-.5,1.5,.5)),
    ([3,1],0,(-1.5,-.5,1.5,.5)),
    ([3,1],90,(-.5,-1.5,.5,1.5)),
])
def test_capsule_axes(size, angle, bounds):
    assert slot_geometry([0,0],size,angle).bounds == pytest.approx(bounds)


def test_internal_slot_width_and_diagonal():
    entry={"at":[5,5],"drill_mm":1,"drill_slot":{"size_mm":[1,3],"angle_deg":45}}
    g,width,size=internal_drill(entry)
    assert width==1 and size==(1,3)
    assert g.covers(Point(4.3,5.7))
    assert not g.covers(Point(5.7,5.7))
    with pytest.raises(ValueError,match="minimum slot"):
        internal_drill({**entry,"drill_mm":3})


def test_native_slot_rotation_and_ring(tmp_path):
    path=tmp_path/"slot.kicad_pcb"
    path.write_text("""
(kicad_pcb (version 20240108) (generator test)
 (layers (0 "F.Cu" signal) (31 "B.Cu" signal))
 (net 0 "") (net 1 "GND")
 (footprint "Test:Slot" (layer "F.Cu") (at 5 5)
   (property "Reference" "J1" (at 0 0 0))
   (pad "1" thru_hole rect (at 0 0 45) (size 1.6 3.6)
    (drill oval 1 3) (layers "*.Cu" "*.Mask") (net 1 "GND")))
 (gr_rect (start 0 0) (end 10 10)
  (stroke (width .05) (type default)) (fill none) (layer "Edge.Cuts")))
""",encoding="utf-8")
    board=pcb_model.load(path); pad=board.pads[0]
    assert pad.drill_mm==1 and pad.drill_size_mm==(1,3)
    assert board.holes[0].slot
    assert drc._is_slot(pad)
    assert drc._pad_ring(pad)==pytest.approx(.3,abs=.002)
    assert pad.drill_geometry.symmetric_difference(slot_geometry([5,5],[1,3],-45)).area<1e-8
