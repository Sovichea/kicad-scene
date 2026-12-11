import json
from pathlib import Path

from kicad_scene import pcb_model
from kicad_scene.pcb_diagnostics import summarize
from kicad_scene.cli import main

FIXTURE = Path(__file__).resolve().parent / 'fixtures/native/minimal.kicad_pcb'


def test_pcb_diagnostics_refuses_duplicate_native_copper_ids():
    result = summarize(pcb_model.load(FIXTURE), 'SIG')
    assert result['coverage'] == 'incomplete'
    assert result['terminal_connectivity'] is None
    assert result['physical_components'] is None
    assert 'duplicate copper identity' in str(result['unsupported'])


def test_net_summary_actual_geometry_and_stored_zone(tmp_path, capsys):
    # The legacy fixture omits UUIDs. Assign distinct track/via IDs.
    path = tmp_path / 'board.kicad_pcb'
    text = FIXTURE.read_text().replace('(width 0.25) (layer "F.Cu") (net 1))', '(width 0.25) (layer "F.Cu") (net 1) (uuid "track"))').replace('(layers "F.Cu" "B.Cu") (net 1))', '(layers "F.Cu" "B.Cu") (net 1) (uuid "via"))')
    path.write_text(text)
    result = summarize(pcb_model.load(path), 'SIG', limit=1)
    assert result['counts'] == {'pads': 2, 'tracks': 1, 'vias': 1, 'zones': 1, 'copper_objects': 5}
    assert result['min_track_width_mm'] == 0.25
    assert result['filled_zone_area_mm2_by_layer']['In1.Cu'] == 144
    assert result['terminal_connectivity']['status'] == 'connected'
    assert result['coverage'] == 'stored-copper'
    assert result['terminal_connectivity']['groups_truncated']
    assert main(['pcb-diagnose', str(path), '--net', 'SIG', '--format', 'json']) == 0
    assert json.loads(capsys.readouterr().out)['counts'] == result['counts']
    assert main(['pcb-diagnose', str(path), '--net', 'MISSING']) == 2
    assert path.read_text() == text
