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
