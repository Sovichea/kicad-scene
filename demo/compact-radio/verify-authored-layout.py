"""Check the recovered source output against the reviewed design fingerprints.

UUIDs, node ordering and derived zone fill are not design geometry. Retain
ordered points, stack layers and repeated same-tag nodes. This is not a DRC.
"""
import argparse
import hashlib
import json
from pathlib import Path
from kicad_scene import sexpr


def canonical(node):
    if not isinstance(node, list):
        return node
    scalar = [v for v in node if not isinstance(v, list)]
    children = [canonical(v) for v in node if isinstance(v, list)
                and v[0] not in ('uuid', 'filled_polygon')]
    children.sort(key=lambda v: v[0])
    return scalar + children


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def fingerprints(directory):
    board = sexpr.parse_file(directory / 'radio.kicad_pcb')
    tags = ('general', 'paper', 'layers', 'setup', 'footprint', 'segment', 'via', 'zone', 'gr_rect', 'embedded_fonts')
    result = {'schematic': {p.name: digest(sexpr.parse_file(p)) for p in sorted(directory.glob('*.kicad_sch'))},
              'project_settings': digest(json.loads((directory / 'radio.kicad_pro').read_text())),
              'board': {tag: digest(sorted((canonical(n) for n in sexpr.child_all(board, tag)), key=lambda n: json.dumps(n))) for tag in tags}}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    expected = json.loads((Path(__file__).parent / 'layout-source' / 'reviewed-fingerprints.json').read_text())
    observed = fingerprints(args.output)
    if observed != expected:
        raise SystemExit('Reviewed design fingerprint mismatch: ' + json.dumps(observed, indent=2))
    print('Reviewed schematic, project settings and unfilled PCB geometry: exact canonical match.')
