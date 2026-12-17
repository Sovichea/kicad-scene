"""Native export round-trip for the internal PCB model."""
import json

import pytest
from test_drc import board_data

from kicad_scene import pcb_export, pcb_model

NATIVE_RESISTOR = """(footprint "R_0402_1005Metric" (version 20240108) (generator "test")
  (layer "F.Cu")
  (property "Reference" "REF**" (at 0 -1 0) (layer "F.SilkS"))
  (property "Value" "R" (at 0 1 0) (layer "F.Fab"))
  (fp_line (start -1 -0.5) (end 1 -0.5) (stroke (width 0.1) (type solid)) (layer "F.SilkS"))
  (pad "1" smd roundrect (at -0.5 0 0) (size 0.5 1) (layers "F.Cu" "F.Paste" "F.Mask") (net 1 "A"))
  (pad "2" smd roundrect (at 0.5 0 0) (size 0.5 1) (layers "F.Cu" "F.Paste" "F.Mask") (net 2 "B"))
  (model "${KICAD10_3DMODEL_DIR}/Resistor_SMD.3dshapes/R_0402_1005Metric.step")
)"""


def test_native_export_reloads_with_pads_tracks_vias_and_zone(tmp_path):
    data = board_data()
    data["regions"] = [{
        "id": "z1", "net": "A", "layer": "F.Cu",
        "shape": {"kind": "rect", "bounds": [0.5, 0.5, 15, 15]},
    }]
    data["pour_exclusions"] = [{
        "id": "8a7b5462-aa41-47e6-9e2b-01174917bb12",
        "name": "Pour only",
        "layers": ["F.Cu", "B.Cu"],
        "shape": {"kind": "rect", "bounds": [8, 8, 11, 11]},
    }]
    data["silkscreen"] = [{"text": "24V IN", "at": [10, 18], "size_mm": 1, "thickness_mm": 0.15}]
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "board.kicad_pcb"
    project = tmp_path / "board.kicad_pro"
    report = pcb_export.write_native(
        source, pcb_model.load(source), output, project=project,
        project_rules={"min_hole_clearance": 0.25, "min_via_diameter": 0.5},
        allow_missing_footprints=True,
    )
    assert output.is_file() and project.is_file()
    assert '(gr_text "24V IN" (at 10 18 0) (layer "F.SilkS")' in output.read_text(encoding="utf-8")
    assert "(general (thickness 1.6))" in output.read_text(encoding="utf-8")
    assert report["physical_thickness_mm"] == pytest.approx(1.6)
    assert report["pads"] == 3
    assert report["tracks"] == 1
    assert report["vias"] == 1
    assert report["missing_footprints"] == ["R1", "R2", "R3"]
    board = pcb_model.load(output)
    assert len(board.pads) == 3
    assert len(board.tracks) == 1
    assert len(board.vias) == 1
    assert board.outline is not None
    assert any(zone.fills for zone in board.zones if not zone.is_keepout)
    assert board.pads[0].net == "A"
    assert board.unsupported == []
    rule = next(z for z in board.zones if z.id == pcb_export._uuid(data["pour_exclusions"][0]["id"]))
    assert set(rule.layers) == {"F.Cu", "B.Cu"}
    assert rule.name == "Pour only"
    assert rule.keepout == {"copperpour": "not_allowed", "pads": "allowed",
                            "tracks": "allowed", "vias": "allowed", "footprints": "allowed"}


def test_native_export_preserves_complete_library_footprints(tmp_path):
    data = board_data()
    data["parts"] = [{
        "id": "R1", "footprint": "Resistor_SMD:R_0402_1005Metric",
        "origin": [2, 2], "angle": 90,
        "envelope": {"kind": "rect", "bounds": [1, 1, 3, 3]},
        "footprint_native": NATIVE_RESISTOR,
        "footprint_sha256": pcb_export.sha256(NATIVE_RESISTOR.encode()).hexdigest(),
        "footprint_source": {"path": "Resistor_SMD.pretty/R_0402_1005Metric.kicad_mod"},
        "catalog_id": "catalog",
    }]
    data["pads"] = [
        {"id": "R1:1:0", "part": "R1", "pin": "1", "at": [2, 1.5], "net": "A",
         "shape": {"kind": "rect", "bounds": [1.75, 1.25, 2.25, 1.75]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
        {"id": "R1:2:1", "part": "R1", "pin": "2", "at": [2, 2.5], "net": "B",
         "shape": {"kind": "rect", "bounds": [1.75, 2.25, 2.25, 2.75]},
         "drill_mm": 0, "plated": False, "layers": ["F.Cu"]},
    ]
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    output = tmp_path / "board.kicad_pcb"
    project = tmp_path / "board.kicad_pro"
    report = pcb_export.write_native(
        source, pcb_model.load(source), output, project=project,
    )
    assert report["missing_footprints"] == []
    assert report["footprint_inventory"][0]["sha256"] == data["parts"][0]["footprint_sha256"]
    assert report["footprint_inventory"][0]["library_id"] == "Resistor_SMD:R_0402_1005Metric"
    assert '(footprint "Resistor_SMD:R_0402_1005Metric"' in output.read_text(encoding="utf-8")
    assert (tmp_path / "libraries" / "footprints" / "Resistor_SMD.pretty" / "R_0402_1005Metric.kicad_mod").is_file()
    table = (tmp_path / "fp-lib-table").read_text(encoding="utf-8")
    assert '${KIPRJMOD}/libraries/footprints/Resistor_SMD.pretty' in table
    board = pcb_model.load(output)
    assert len(board.pads) == 2
    assert {pad.net for pad in board.pads} == {"A", "B"}
    # The footprint is rotated 90 degrees clockwise in authoring terms, so
    # the board pad angle is absolute and the tall pads become horizontal.
    for pad in board.pads:
        assert pad.angle == 270
        x0, y0, x1, y1 = pad.geometry.bounds
        assert x1 - x0 == pytest.approx(1.0)
        assert y1 - y0 == pytest.approx(0.5)
    assert board.unsupported == []


def test_native_export_writes_project_symbol_libraries(tmp_path):
    schematic = tmp_path / "design.kicad_sch"
    schematic.write_text(
        '(kicad_sch (version 20240108) (generator test)\n'
        '  (lib_symbols\n'
        '    (symbol "Resistor_SMD:R_0402_1005Metric"\n'
        '      (property "Reference" "R" (at 0 0 0) (effects (font (size 1 1))))))\n'
        ')\n',
        encoding="utf-8",
    )
    data = board_data()
    data["parts"] = []
    data["pads"] = []
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    report = pcb_export.write_native(
        source, pcb_model.load(source), tmp_path / "board.kicad_pcb",
        schematic=schematic, project=tmp_path / "board.kicad_pro",
    )
    symbol = tmp_path / "libraries" / "symbols" / "Resistor_SMD.kicad_sym"
    table = tmp_path / "sym-lib-table"
    assert symbol.is_file() and table.is_file()
    assert report["symbol_libraries"] == {"Resistor_SMD": str(symbol)}
    assert "(symbol \"R_0402_1005Metric\"" in symbol.read_text(encoding="utf-8")
    assert '${KIPRJMOD}/libraries/symbols/Resistor_SMD.kicad_sym' in table.read_text(encoding="utf-8")


def test_native_export_rejects_missing_footprints_by_default(tmp_path):
    data = board_data()
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="missing native footprint"):
        pcb_export.write_native(
            source, pcb_model.load(source), tmp_path / "board.kicad_pcb",
        )


def test_native_export_rejects_changed_footprint_text(tmp_path):
    data = board_data()
    data["parts"] = [{
        "id": "R1", "footprint": "Resistor_SMD:R_0402_1005Metric",
        "origin": [2, 2], "angle": 0,
        "envelope": {"kind": "rect", "bounds": [1, 1, 3, 3]},
        "footprint_native": NATIVE_RESISTOR,
        "footprint_sha256": "0" * 64,
    }]
    source = tmp_path / "board.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="hash mismatch"):
        pcb_export.write_native(
            source, pcb_model.load(source), tmp_path / "board.kicad_pcb",
        )


def test_native_export_stackup_multiple_prepreg_plies(tmp_path):
    data = board_data()
    data["layers"] = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    # Empty design isolates physical serialization from electrical acceptance.
    for key in ("pads","parts","tracks","vias","regions","keepouts"):
        data[key] = []
    data["silkscreen"] = [{"text": "VIN+", "at": [3, 3], "size_mm": 1, "thickness_mm": 0.15},
                          {"text": "GND", "at": [6, 3], "size_mm": 0.8, "thickness_mm": 0.12}]
    source = tmp_path / "source.json"
    source.write_text(json.dumps(data), encoding="utf-8")
    pp1 = {"kind":"prepreg","material":"FR-4 1080","thickness":.084,"er":3.91}
    pp2 = dict(pp1, thickness=.0764)
    core = {"kind":"core","material":"NP-155F FR-4 core","thickness":1.065,"er":4.43}
    stack = {"id":"JLC04161H-1080A","layers":4,"copper_oz":[1,.5,.5,1],
             "gaps":[[pp1,pp2],[core],[pp2,pp1]],"calculated_total_mm":1.54716,
             "nominal_mm":1.6}
    output = tmp_path / "board.kicad_pcb"
    report = pcb_export.write_native(source, pcb_model.load(source), output, stackup=stack,
                                     copper_finish="ENIG")
    assert report["physical_thickness_mm"] == pytest.approx(1.54716)
    assert "(general (thickness 1.54716))" in output.read_text()
    assert "(thickness 0.12)" in output.read_text()
    assert output.read_text().count("addsublayer") == 2
    assert '(copper_finish "ENIG")' in output.read_text()
    native = pcb_model.load(output)
    gap = next(layer for layer in native.stackup if layer["name"] == "dielectric 1")
    assert gap["thickness_mm"] == pytest.approx(.1604)
    assert len(gap["plies"]) == 2


def test_native_export_packages_nested_sheets_and_rules(tmp_path):
    src = tmp_path / "source"
    src.mkdir()
    root = src / "root.kicad_sch"
    root.write_text('(kicad_sch (sheet (property "Sheetfile" "child.kicad_sch")))')
    child = src / "child.kicad_sch"
    child.write_text('(kicad_sch (lib_symbols (symbol "Device:R" (property "Reference" "R"))))')
    rules = src / "root.kicad_dru"
    rules.write_text("(version 1)\n")
    data = board_data()
    for key in ("parts","pads","tracks","vias","regions","keepouts"):
        data[key] = []
    source = src / "board.json"
    source.write_text(json.dumps(data))
    out = tmp_path / "project" / "board.kicad_pcb"
    report = pcb_export.write_native(source, pcb_model.load(source), out,
                                     schematic=root, project=out.with_suffix(".kicad_pro"),
                                     rules_file=rules)
    assert len(report["schematic_files"]) == 2
    assert (out.parent / "child.kicad_sch").read_text() == child.read_text()
    assert (out.parent / "libraries" / "symbols" / "Device.kicad_sym").is_file()
    assert out.with_suffix(".kicad_dru").read_text() == rules.read_text()


def test_schematic_tree_missing_sheet_is_not_silently_exported(tmp_path):
    root = tmp_path / "root.kicad_sch"
    root.write_text('(kicad_sch (sheet (property "Sheetfile" "missing.kicad_sch")))')
    with pytest.raises(ValueError, match="missing hierarchical schematic"):
        pcb_export.schematic_tree(root,tmp_path/"out"/"board.kicad_sch")


def test_native_export_preserves_portable_aggregate_classes(tmp_path):
    from kicad_scene.constraints import ConstraintResolver
    data=board_data()
    source=tmp_path/'input.json'
    sidecar=source.with_suffix('.kicad_pro')
    net_settings={'meta':{'version':5}, 'classes':[
        {'name':'Default','clearance':.15,'track_width':.25,'via_diameter':.6,'via_drill':.3},
        {'name':'Signal','priority':2,'track_width':.3},
        {'name':'WideClear','priority':1,'clearance':.4}],
        'netclass_assignments':{'A':['Signal','WideClear']},'netclass_patterns':[]}
    sidecar.write_text(json.dumps({'net_settings':net_settings,'schematic':{'drawing':{'default_wire_thickness':8}}}))
    resolver=ConstraintResolver(sidecar,board_rules=data['rules'])
    data['project_context']=resolver.snapshot({})
    source.write_text(json.dumps(data))
    output=tmp_path/'delivered.kicad_pcb'; project=output.with_suffix('.kicad_pro')
    pcb_export.write_native(source,pcb_model.load(source),output,project=project,allow_missing_footprints=True)
    saved=json.loads(project.read_text())
    assert saved['net_settings']==net_settings
    assert saved['schematic']['drawing']=={'default_wire_thickness':8,'default_bus_thickness':12,'default_junction_size':40}
    delivered=ConstraintResolver(project)
    assert delivered.netclass_members('A')==('WideClear','Signal')
    assert delivered.nominal_routing('A')==resolver.nominal_routing('A')


def test_native_export_remaps_class_membership_with_net_names(tmp_path):
    from kicad_scene.constraints import ConstraintResolver
    data=board_data(); source=tmp_path/'input.json'; source.write_text(json.dumps(data))
    sidecar=source.with_suffix('.kicad_pro')
    sidecar.write_text(json.dumps({'net_settings':{'classes':[{'name':'Default'},{'name':'Signal','track_width':.3}],
        'netclass_assignments':{},'netclass_patterns':[{'pattern':'A','netclass':'Signal'}]}}))
    data['project_context']=ConstraintResolver(sidecar,board_rules=data['rules']).snapshot({})
    saved=pcb_export._export_project_data(source,data,None,tmp_path/'out.kicad_pcb',{}, {'A':'native_A'})
    assert saved['net_settings']['netclass_assignments']['native_A']==['Signal']
    sidecar.unlink()
    data['project_context']['project']['net_settings']['netclass_patterns'].append({'pattern':'native_*','netclass':'Unexpected'})
    with pytest.raises(ValueError,match='changes net-class policy'):
        pcb_export._export_project_data(source,data,None,tmp_path/'out.kicad_pcb',{}, {'A':'native_A'})


def test_native_backside_transform_and_strict_geometry_parity(tmp_path):
    native = '''(footprint "Asymmetric" (layer "F.Cu")
      (fp_rect (start -1 -1.2) (end 2 1) (stroke (width .05) (type default)) (fill none) (layer "F.CrtYd"))
      (pad "1" smd rect (at .7 -.3) (size .4 .8) (layers "F.Cu" "F.Paste" "F.Mask"))
      (pad "2" smd rect (at -.5 .7) (size .4 .8) (layers "F.Cu" "F.Paste" "F.Mask")))'''
    data = board_data()
    data['native_source'] = {'name': 'original.kicad_pcb'}
    data['parts'] = [{'id':'J1','origin':[5,5],'angle':90,'layer':'B.Cu','fixed':True,
                      'footprint':'Test:Asymmetric','footprint_native':native,
                      'envelope':{'kind':'rect','bounds':[3.8,4,6,7]}}]
    data['pads'] = [dict(id=f'J1:{i}',part='J1',pin=str(i),at=[x,y],net=net,
                         layers=['B.Cu'],drill_mm=0,plated=False,
                         shape={'kind':'rect','bounds':[x-.4,y-.2,x+.4,y+.2]})
                    for i,(x,y,net) in enumerate([(4.7,5.7,'A'),(5.7,4.5,'B')],1)]
    data['tracks'] = data['vias'] = data['regions'] = []
    source = tmp_path/'source.json'; source.write_text(json.dumps(data))
    output = tmp_path/'board.kicad_pcb'
    report = pcb_export.write_native(source, pcb_model.load(source), output)
    assert report['native_placement_geometry_parity']['status']=='passed'
    actual = pcb_model.load(output)
    assert all(p.layers == ('B.Cu',) and p.mask_layers == ('B.Mask',) for p in actual.pads)
    assert actual.pads[0].at == pytest.approx([4.7,5.7])
    assert actual.pads[1].at == pytest.approx([5.7,4.5])
    assert '(layer "B.CrtYd")' in output.read_text()
    assert '(layer "F.Cu")' in (tmp_path/'libraries/footprints/Test.pretty/Asymmetric.kicad_mod').read_text()
    data['pads'][0]['at'] = [4.8,5.7]
    source.write_text(json.dumps(data))
    previous = output.read_bytes()
    with pytest.raises(ValueError,match='native geometry parity: pad'):
        pcb_export.write_native(source,pcb_model.load(source),output)
    assert output.read_bytes()==previous
    data['pads'][0]['at'] = [4.7,5.7]
    data['parts'][0]['envelope']['bounds'][0] += .1
    source.write_text(json.dumps(data))
    with pytest.raises(ValueError,match='native geometry parity: footprint'):
        pcb_export.write_native(source,pcb_model.load(source),output)
