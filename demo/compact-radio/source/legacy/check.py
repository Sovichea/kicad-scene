"""Fail-closed acceptance for the exact rendered compact radio candidate."""
import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(root / 'src'))
from kicad_scene.routing import audit

def check(out):
    def read(name):
        return json.loads((out / name).read_text())
    board, intent, report = read('routed.json'), read('intent.json'), read('routing-report.json')
    a = audit(board)
    if report.get('candidate_digest') not in (None, a['digest']):
        raise ValueError('routing report candidate digest does not match the board')
    completed = report.get('completed_links', report.get('audit', {}).get('joined_links'))
    required = report.get('required_links', report.get('audit', {}).get('required_links'))
    if report['status'] != 'accepted' or completed != required or any(v['components'] > 1 for v in a['nets'].values()):
        raise ValueError('open connections: ' + str({n:v['groups'] for n,v in a['nets'].items() if v['components'] > 1}))
    if a['findings'] or a['baseline_pad_findings'] or a['fixed_overlap']:
        raise ValueError('geometry findings')
    pins = {(p['ref'], str(pin)):net for p in intent['parts'] for pin,net in p['pins'].items()}
    actual = {(p['part'], p['pin']) for p in board['pads'] if p['net'] is not None}
    if actual != {k for k,n in pins.items() if n is not None}:
        raise ValueError('schematic-to-pad coverage mismatch')
    for p in board['pads']:
        if p['net'] != pins.get((p['part'], p['pin'])):
            raise ValueError('pad net mismatch: ' + p['id'])
    s = read('schematic-report.json')
    if s['crossings'] or s['connected'] + s['nc'] != s['physicalPins'] or s['connected'] != len(actual):
        raise ValueError('schematic coverage or crossings')
    rf = set(intent['rfNets'])
    if any(t['net'] in rf and t['layer'] != 'F.Cu' for t in board['tracks']) or any(v['net'] in rf for v in board['vias']):
        raise ValueError('RF or clock routing constraint violated')
    for n,l in intent['planes'].items():
        if not any(z['net'] == n and z['layer'] == l for z in board['regions']):
            raise ValueError('missing plane: ' + n)
    for name in ('top','bottom','ground','power'):
        if read(name+'-warnings.json') or not (out/(name+'.svg')).is_file():
            raise ValueError('renderer acceptance: '+name)
    print('accepted:', a['joined_links'], '/', a['required_links'], 'links, zero geometry findings')

if __name__ == '__main__':
    check(Path(sys.argv[1]))
