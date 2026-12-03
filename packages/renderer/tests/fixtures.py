"""Render fixtures produced by the real Python compiler, not hand-written JSON."""
import json
import sys
import tempfile
from pathlib import Path

from kicad_scene import library

SYMBOL = '''(kicad_symbol_lib (version 20251024) (generator "kicad_symbol_editor")
(symbol "Gate" (pin_names (offset 0.6))
 (property "Reference" "U" (at 0 3.8 0) (effects (font (size 0.8 0.8))))
 (property "Value" "Gate" (at 0 -3.8 0) (effects (font (size 0.8 0.8))))
 (symbol "Gate_0_0" (circle (center 0 0) (radius 0.2) (stroke (width 0.08)) (fill (type outline))))
 (symbol "Gate_0_1" (rectangle (start -2 2) (end 2 -2) (stroke (width 0)) (fill (type background))))
 (symbol "Gate_0_2" (polyline (pts (xy -2 2) (xy 2 0) (xy -2 -2) (xy -2 2)) (stroke (width 0.15)) (fill (type background))))
 (symbol "Gate_1_1" (pin input line (at -4 1 0) (length 2) (name "IN_A" (effects (font (size 0.6 0.6)))) (number "1" (effects (font (size 0.6 0.6)))))
   (pin output inverted (at 4 0 180) (length 2) (name "OUT") (number "2"))
   (pin power_in line (at 0 4 270) (length 2) (hide yes) (name "VCC") (number "3")))
 (symbol "Gate_1_2" (pin input clock (at -4 0 0) (length 2) (name "CLK") (number "1")))
 (symbol "Gate_2_1" (pin input line (at -4 -1 0) (length 2) (name "IN_B") (number "4")))
 (symbol "Gate_2_2" (pin input line (at -4 0 0) (length 2) (name "ALT_B") (number "4"))))
(symbol "Alias" (extends "Gate") (property "Value" "Alias" (at 0 -3.8 0) (effects (font (size 0.8 0.8))))))'''
FOOTPRINT = '''(footprint "Demo" (version 20260206) (generator "pcbnew") (layer "F.Cu")
 (property "Reference" "REF**" (at 0 -3 0) (layer "F.SilkS") (effects (font (size 0.6 0.6))))
 (fp_rect (start -3 -2) (end 3 2) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))
 (fp_line (start -2 -1) (end -2 1) (stroke (width 0.15) (type solid)) (layer "F.SilkS"))
 (fp_arc (start -2 1) (mid 0 2) (end 2 1) (stroke (width 0.12) (type solid)) (layer "F.SilkS"))
 (fp_circle (center -2 -1) (end -1.8 -1) (stroke (width 0.1) (type solid)) (fill yes) (layer "F.SilkS"))
 (pad "1" smd custom (at -1 0 90) (size 0.5 0.6) (layers "F.Cu" "F.Mask")
   (options (clearance outline) (anchor rect)) (primitives (gr_poly (pts (xy 0 0) (xy 1 0) (xy 0 1)) (width 0) (fill yes))))
 (pad "2" thru_hole oval (at 1 0 90) (size 1 2) (drill oval 0.4 0.8 (offset 0.1 0)) (layers "*.Cu" "*.Mask"))
 (pad "3" smd roundrect (at 2.5 0) (size 0.8 1.5) (layers "B.Cu" "B.Mask") (roundrect_rratio 0.25))
 (pad "" np_thru_hole circle (at 0 -1.6) (size 0.6 0.6) (drill 0.6) (layers "*.Cu" "*.Mask"))
 (pad "" smd rect (at -1 0) (size 0.3 0.3) (layers "F.Paste")))'''

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    (root/'sym').mkdir()
    (root/'fp'/'Test.pretty').mkdir(parents=True)
    (root/'sym'/'Test.kicad_sym').write_text(SYMBOL,encoding='utf-8')
    (root/'fp'/'Test.pretty'/'Demo.kicad_mod').write_text(FOOTPRINT,encoding='utf-8')
    result=library.build(root/'sym',root/'fp',root/'out')
    assert result['status']=='complete',result
    library.verify(root/'out')
    catalog=root/'out'/'api/v1'
    records={name:json.loads((catalog/library.item_path(kind,'Test',name)).read_text(encoding='utf-8')) for kind,name in [('symbols','Gate'),('symbols','Alias'),('footprints','Demo')]}
    print(json.dumps(records))
