"""Native routing projection and portable verification regressions."""
import json

from kicad_scene import constraint_bundle, drc, pcb_model
from kicad_scene.routing.native_input import prepare_native
from kicad_scene.routing.checkpoint import verify_checkpoint
from kicad_scene.routing.constraints import apply
from test_drc import board_data


def _native(tmp_path):
    path = tmp_path / "radio.kicad_pcb"
    def fp(ref, x, y, net, margin=""):
        return f'''(footprint "Test:Pad" (layer "F.Cu") (at {x} {y})
            (property "Reference" "{ref}")
            (fp_rect (start -0.3 -0.3) (end 0.3 0.3) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
            (pad "1" smd rect (at 0 0) (size 0.5 0.5) (layers "F.Cu" "F.Mask") (net {net}) {margin}))'''
    path.write_text('''(kicad_pcb (version 20240108) (generator pcbnew)
    (general (thickness 1.6)) (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user))
    (setup (pad_to_mask_clearance 0)) (net 1 "A") (net 2 "B")
    (gr_rect (start 0 0) (end 20 20) (stroke (width 0.05) (type solid)) (fill none) (layer "Edge.Cuts"))
    ''' + fp('R1', 2, 2, '1 "A"') + fp('R2', 10, 2, '1 "A"')
        + fp('R3', 5, 2.56, '2 "B"', '(solder_mask_margin 0.08)') + ')')
    path.with_suffix('.kicad_pro').write_text(json.dumps({"board": {"design_settings": {"rules": {
        "min_clearance": 0.15, "min_track_width": 0.2, "min_copper_edge_clearance": 0.2,
        "min_hole_clearance": 0.2, "min_hole_to_hole": 0.25,
        "min_via_diameter": 0.5, "min_through_hole_diameter": 0.25,
        "min_via_annular_width": 0.1, "solder_mask_to_copper_clearance": 0.2,
    }}}}))
    return path


def test_native_projection_preserves_rules_and_mask_in_checkpoint(tmp_path):
    source = _native(tmp_path)
    raw = prepare_native(source)
    assert len(raw['parts']) == 3
    pad = next(p for p in raw['pads'] if p['part'] == 'R3')
    assert pad['mask_margin_mm'] == 0.08
    assert pad['mask_layers'] == ['F.Mask']
    _, original = constraint_bundle.load_context(source)
    isolated = tmp_path / 'isolated'
    isolated.mkdir()
    path = isolated / 'board.json'
    path.write_text(json.dumps(raw))
    _, reloaded = constraint_bundle.load_context(path)
    assert original['fingerprint'] == reloaded['fingerprint'] == raw['constraints_fingerprint']
    candidate = json.loads(json.dumps(raw))
    candidate['tracks'].append({'id': 'new', 'net': 'A', 'layer': 'F.Cu', 'a': [2, 2], 'b': [10, 2], 'width_mm': 0.2})
    path.write_text(json.dumps(candidate))
    report = drc.check(path)
    assert any(f['rule'] == 'DRC-MASK-COPPER' for f in report['findings']), report
    assert not any(f['rule'] == 'DRC-CLEARANCE' for f in report['findings'])
    verification = verify_checkpoint(candidate, raw, allowed_nets={'A'})
    assert verification['status'] == 'rejected', verification
    assert any(f['rule'] == 'DRC-MASK-COPPER' for f in verification['non_open_findings'])
    # A changed project rule invalidates the original snapshot's fingerprint.
    project = source.with_suffix('.kicad_pro')
    data = json.loads(project.read_text())
    data['board']['design_settings']['rules']['solder_mask_to_copper_clearance'] = 0.25
    project.write_text(json.dumps(data))
    _, changed = constraint_bundle.load_context(source)
    assert changed['fingerprint'] != original['fingerprint']


def test_json_sidecar_rule_context_survives_relocation(tmp_path):
    path = tmp_path / 'board.json'
    raw = board_data()
    path.write_text(json.dumps(raw))
    path.with_suffix('.kicad_pro').write_text(json.dumps({'board': {'design_settings': {'rules': {'min_track_width': 0.32}}}}))
    board, resolver = constraint_bundle.resolver_context(path)
    context = constraint_bundle.snapshot_context(path, resolver)
    bundle = constraint_bundle.build(board, resolver)
    raw = apply(raw, bundle)
    raw['project_context'] = context
    new = tmp_path / 'checkpoint.json'
    new.write_text(json.dumps(raw))
    _, new_bundle = constraint_bundle.load_context(new)
    assert new_bundle['fingerprint'] == bundle['fingerprint']
    assert new_bundle['routing']['track_width_mm'] == bundle['routing']['track_width_mm']


def test_resume_filled_native_zone_with_new_signal_vias(tmp_path):
    """A stored plane is derived copper, not an immutable solid obstacle."""
    import copy
    from shapely.geometry import Point
    from kicad_scene.routing.geometry import audit, copper, region_copper

    source = _native(tmp_path)
    text = source.read_text().rstrip()
    zone = '''(zone (net 2) (net_name "B") (layer "B.Cu")
        (uuid "8ad6d748-e286-41f6-adb1-17a7c5415a1e")
        (hatch edge 0.5) (connect_pads yes (clearance 0.2))
        (min_thickness 0.2) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3))
        (polygon (pts (xy 0.5 0.5) (xy 19.5 0.5) (xy 19.5 19.5) (xy 0.5 19.5)))
        {stored})'''
    anchor = '''(footprint "Test:Through" (layer "F.Cu") (at 7 9)
        (property "Reference" "J1")
        (fp_rect (start -0.6 -0.6) (end 0.6 0.6) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
        (pad "1" thru_hole circle (at 0 0) (size 1 1) (drill 0.5) (layers "*.Cu" "*.Mask") (net 2 "B")))'''
    def write_native(stored):
        source.write_text(text[:-1] + anchor + zone.format(stored=stored) + ')')
    write_native('(filled_polygon (layer "B.Cu") (pts (xy 0.5 0.5) (xy 19.5 0.5) (xy 19.5 19.5) (xy 0.5 19.5)))')
    raw = prepare_native(source)
    assert raw['regions'][0]['fill_status'] == 'unfilled'
    assert not raw['regions'][0].get('fills')
    assert not any(row[3] == 'region' for row in copper(raw)['B.Cu'])
    before_fill = list(region_copper(raw, actual=True))[0][2]
    assert before_fill.covers(Point(2, 3))
    assert not audit(raw)['findings']
    candidate = copy.deepcopy(raw)
    for i, x in enumerate((2, 10)):
        candidate['tracks'].append(dict(id=f'top{i}', net='A', layer='F.Cu', a=[x, 2], b=[x, 3], width_mm=.2))
        candidate['vias'].append(dict(id=f'via{i}', net='A', at=[x, 3], diameter_mm=.6, drill_mm=.3, layers=raw['layers']))
    candidate['tracks'].append(dict(id='back', net='A', layer='B.Cu', a=[2, 3], b=[10, 3], width_mm=.2))
    result = verify_checkpoint(candidate, raw, allowed_nets={'A'})
    assert result['status'] == 'checkpoint-accepted', result
    after_fill = list(region_copper(candidate, actual=True))[0][2]
    assert not after_fill.intersects(Point(2, 3).buffer(.3))
    assert after_fill.distance(Point(2, 3).buffer(.3)) >= .2 - 1e-5
    assert before_fill.area > after_fill.area
    # Same outline and rules whether the native source has a derived fill or not.
    write_native('')
    unfilled = prepare_native(source)
    assert unfilled['regions'] == raw['regions']
    assert audit(unfilled)['nets'] == audit(raw)['nets']
    # A reservation affects search only; it must not invent conducting copper.
    reserved = copy.deepcopy(candidate)
    reserved['regions'][0]['reserve_outline'] = True
    assert any(row[3] == 'region' for row in copper(reserved)['B.Cu'])
    assert audit(reserved)['nets'] == audit(candidate)['nets']
    assert not audit(reserved)['findings']


def test_empty_stored_fill_never_falls_back_to_zone_outline(tmp_path):
    from kicad_scene.routing.geometry import copper, region_copper
    raw = board_data()
    raw['regions'] = [{"id": "empty", "net": "A", "layer": "F.Cu", "fill_status": "generated", "fills": [],
                       "shape": {"kind": "rect", "bounds": [1, 1, 14, 14]}}]
    path = tmp_path / 'empty.json'
    path.write_text(json.dumps(raw))
    b = pcb_model.load(path)
    assert not b.zones[0].fills
    assert not list(region_copper(raw, actual=True))
    assert not any(row[3] == 'region' for row in copper(raw)['F.Cu'])


def test_cli_prepare_without_default_router(tmp_path, monkeypatch):
    import subprocess
    import sys

    source = _native(tmp_path)
    out = tmp_path / 'prepared.json'
    before = source.read_bytes()
    monkeypatch.setenv('KICAD_SCENE_FREEROUTING', str(tmp_path / 'missing'))
    run = subprocess.run([sys.executable, '-m', 'kicad_scene', 'route', str(source),
                          '--prepare', '-o', str(out)],
                         capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    assert json.loads(out.read_text()) == prepare_native(source)
    assert source.read_bytes() == before


def test_native_footprint_keepout_uses_board_coordinates(tmp_path):
    from kicad_scene.routing.geometry import shape
    from shapely.geometry import box
    import pytest

    source = _native(tmp_path)
    text = source.read_text().rstrip()
    footprint = '''(footprint "Test:RF" (layer "F.Cu") (at 10 10 90)
        (property "Reference" "J9")
        (fp_rect (start -3 -3) (end 3 3) (stroke (width 0.05) (type solid)) (fill none) (layer "F.CrtYd"))
        (zone (layer "F.Cu") (uuid "local-keepout") (name "top_keepout")
          (keepout (tracks not_allowed) (vias not_allowed) (pads not_allowed)
                   (copperpour not_allowed) (footprints not_allowed))
          (placement (enabled no))
          (polygon (pts (xy 12 7) (xy 13 7) (xy 13 9) (xy 12 9)))))'''
    source.write_text(text[:-1]+footprint+')')
    baseline = source.read_bytes()
    raw = prepare_native(source)
    assert source.read_bytes() == baseline
    assert len(raw['keepouts']) == 1
    assert raw['keepouts'][0]['id'] == 'local-keepout'
    assert raw['keepouts'][0]['layers'] == ['F.Cu']
    assert shape(raw['keepouts'][0]['shape']).equals(box(12,7,13,9))
    assert raw['keepouts'][0]['owner_footprint'] == 'J9'
    assert raw['keepouts'][0]['blocks_footprints']
    from kicad_scene.routing.placement import moved_board
    with pytest.raises(ValueError, match='footprint placement rules'):
        moved_board(raw, {'R1': {'origin': [3,3]}}, {'R1'})
    contour = '(xy 12 7) (xy 13 7) (xy 13 9) (xy 12 9)'
    circle = '(arc (start 7 10) (mid 13 10) (end 7 10))'
    source.write_text(text[:-1]+footprint.replace(contour,circle)+')')
    from shapely.geometry import Point
    area = shape(prepare_native(source)['keepouts'][0]['shape'])
    assert area.covers(Point(10,10).buffer(3, quad_segs=256))
    assert area.bounds == pytest.approx((7,7,13,13),abs=.001)
    source.write_text(text[:-1]+footprint.replace(contour,contour+' '+circle)+')')
    with pytest.raises(ValueError, match='unsupported footprint-local keepout contour'):
        prepare_native(source)
    source.write_text((text[:-1]+footprint+')').replace('20240108','20260616'))
    with pytest.raises(ValueError, match='unsupported footprint-local zone'):
        prepare_native(source)
    source.write_text(text[:-1]+footprint.replace('(pads not_allowed)', '(pads allowed)')+')')
    with pytest.raises(ValueError, match='partial native keepout'):
        prepare_native(source)
    source.write_text(text[:-1]+footprint.replace('(enabled no)', '(enabled yes)')+')')
    with pytest.raises(ValueError, match='unsupported footprint-local zone'):
        prepare_native(source)


def test_staged_native_projection_uses_destination_rules(tmp_path):
    from kicad_scene.routing.fanout_audit import placement_key
    source = _native(tmp_path)
    staged = tmp_path / 'staged.kicad_pcb'
    staged.write_bytes(source.read_bytes())
    output = tmp_path / 'destination.kicad_pcb'
    project = output.with_suffix('.kicad_pro')
    project.write_bytes(source.with_suffix('.kicad_pro').read_bytes())
    original = prepare_native(source, preserve_fill=True)
    candidate = prepare_native(output, board_path=staged, preserve_fill=True)
    assert placement_key(candidate) == placement_key(original)
    assert not output.exists()
    changed = json.loads(project.read_text())
    changed['board']['design_settings']['rules']['min_track_width'] = .3
    project.write_text(json.dumps(changed))
    assert placement_key(prepare_native(output, board_path=staged, preserve_fill=True)) != placement_key(original)


def _replace_testpad(source, *, library='Generic:Pad',
                     geometry='circle', layers='"F.Cu" "F.Mask"', extra=''):
    text = source.read_text()
    a = text.index('(footprint "Test:Pad"')
    b = text.index('(footprint "Test:Pad"', a + 1)
    source.write_text(text[:a] + f'''
        (footprint "{library}" (layer "F.Cu") (at 2 2)
            (property "Reference" "TP1")
            {extra}
            (pad "1" smd {geometry} (at 0 0) (size 0.5 0.5)
                (layers {layers}) (net 1 "A")))
        ''' + text[b:])


def test_fixed_bare_testpad_uses_exact_copper_without_editing_native(tmp_path):
    import pytest
    from kicad_scene.routing.placement import moved_board

    source = _native(tmp_path)
    _replace_testpad(source)
    before = source.read_bytes()
    with pytest.raises(ValueError, match="missing or invalid courtyard: TP1"):
        prepare_native(source)
    raw = prepare_native(source, native_bare_testpads=["TP1"])
    part = next(p for p in raw['parts'] if p['id'] == 'TP1')
    pad = next(p for p in raw['pads'] if p['part'] == 'TP1')
    assert source.read_bytes() == before
    assert part['fixed'] is True
    assert part['envelope_origin'] == 'native_bare_testpad_copper'
    assert part['envelope'] == pad['shape']
    assert 'envelope_origin' not in next(p for p in raw['parts'] if p['id'] == 'R2')
    with pytest.raises(ValueError, match='fixed or unauthorized component'):
        moved_board(raw, {'TP1': {'origin': [3, 3]}}, {'TP1'})


def test_missing_or_invalid_courtyard_still_fails_closed(tmp_path):
    import pytest

    for changes, expected in [
        ({'geometry': 'rect'}, 'missing or invalid courtyard'),
        ({'layers': '"F.Cu" "F.Mask" "F.Paste"'}, 'missing or invalid courtyard'),
        ({'extra': '(model "physical-package.step")'}, 'missing or invalid courtyard'),
        ({'extra': '(fp_text user "silk text" (at 0 0) (layer "F.SilkS"))'},
         'missing or invalid courtyard'),
        ({'extra': '(fp_line (start 0 0) (end 1 1) (stroke (width 0.05) (type solid)) (layer "F.CrtYd"))'},
         'open or invalid courtyard'),
    ]:
        source = _native(tmp_path)
        _replace_testpad(source, **changes)
        with pytest.raises(ValueError, match=expected + ': TP1'):
            prepare_native(source, native_bare_testpads=["TP1"])


def test_reviewed_native_testpad_opt_in_is_explicit_and_prepare_only(tmp_path):
    import subprocess
    import sys
    import pytest

    source = _native(tmp_path)
    _replace_testpad(source)
    for refs, error in [(["TP2"], "unknown"), (["R2"], "unique list"), (["TP1", "TP1"], "unique list")]:
        with pytest.raises(ValueError, match=error):
            prepare_native(source, native_bare_testpads=refs)
    out = tmp_path / "prepared.json"
    args = [sys.executable, "-m", "kicad_scene", "route", str(source),
            "--native-bare-testpad", "TP1", "-o", str(out)]
    run = subprocess.run(args, capture_output=True, text=True, timeout=30)
    assert run.returncode == 2 and "requires --prepare" in run.stderr
    assert not out.exists()
    run = subprocess.run(args + ["--prepare"], capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stderr
    assert json.loads(out.read_text()) == prepare_native(source, native_bare_testpads=["TP1"])


def test_pour_only_native_rule_does_not_block_explicit_copper(tmp_path):
    from shapely.geometry import Point
    from kicad_scene.routing.geometry import region_copper

    source = _native(tmp_path)
    prefix = source.read_text().rstrip()[:-1]
    rule_id = "9df20842-faa1-4035-a956-894b1f24ee9c"
    rule = f'''(zone (net 0) (layer "B.Cu") (uuid "{rule_id}") (name "Pour stop")
      (hatch edge 0.5) (keepout (tracks allowed) (vias allowed) (pads allowed)
        (copperpour not_allowed) (footprints allowed))
      (polygon (pts (xy 4 5) (xy 8 5) (xy 8 9) (xy 4 9))))'''
    zone = '''(zone (net 2) (net_name "B") (layer "B.Cu")
      (uuid "7ad6d748-e286-41f6-adb1-17a7c5415a1e")
      (hatch edge 0.5) (connect_pads yes (clearance 0.2))
      (min_thickness 0.2) (fill yes (thermal_gap 0.3) (thermal_bridge_width 0.3) (island_removal_mode 1))
      (polygon (pts (xy 0.5 0.5) (xy 19.5 0.5) (xy 19.5 19.5) (xy 0.5 19.5))))'''
    source.write_text(prefix + zone + rule + ')')
    raw = prepare_native(source)
    assert not raw["keepouts"]
    assert raw["pour_exclusions"][0]["id"] == rule_id
    assert raw["pour_exclusions"][0]["name"] == "Pour stop"
    raw["tracks"].append({"id": "cross", "net": "A", "layer": "B.Cu",
                         "a": [3, 7], "b": [9, 7], "width_mm": 0.2})
    raw["vias"].append({"id": "cross_via", "net": "A", "at": [6, 7],
                       "layers": ["F.Cu", "B.Cu"], "diameter_mm": 0.5, "drill_mm": 0.25})
    snapshot = tmp_path / "snapshot.json"
    snapshot.write_text(json.dumps(raw))
    reconstructed = next(z for z in pcb_model.load(snapshot).zones if z.id == rule_id)
    assert reconstructed.keepout == {"copperpour": "not_allowed"}
    assert not any(f["rule"] == "DRC-KEEPOUT" for f in drc.check(snapshot)["findings"])
    copper = [g for _, _, g in region_copper(raw, actual=True)]
    assert any(g.covers(Point(3, 6)) for g in copper)
    assert not any(g.covers(Point(6, 6)) for g in copper)


def test_unsupported_partial_native_rule_still_fails(tmp_path):
    import pytest
    source = _native(tmp_path)
    rule = '''(zone (net 0) (layer "B.Cu") (uuid "9df20842-faa1-4035-a956-894b1f24ee9c")
      (hatch edge 0.5) (keepout (tracks not_allowed) (vias allowed) (pads allowed)
        (copperpour not_allowed) (footprints allowed))
      (polygon (pts (xy 4 5) (xy 8 5) (xy 8 9) (xy 4 9))))'''
    source.write_text(source.read_text().rstrip()[:-1] + rule + ')')
    with pytest.raises(ValueError, match="partial native keepout"):
        prepare_native(source)


def test_pour_only_exclusion_is_not_a_freerouting_keepout():
    from kicad_scene.routing.freerouting import export_design
    from test_freerouting import fixture

    raw, _, policy = fixture()
    raw["pour_exclusions"] = [{"id": "pour", "layers": ["F.Cu"],
                              "shape": {"kind": "rect", "bounds": [204, 301, 206, 305]}}]
    design, _ = export_design(raw, policy)
    assert "(keepout" not in design and "(via_keepout" not in design
