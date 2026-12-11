"""Focused read-only PCB copper diagnostics using the canonical physical model."""
from __future__ import annotations

from hashlib import sha256
from collections import Counter
import json
from pathlib import Path

from shapely.ops import unary_union

from . import pcb_model, pcb_connectivity

SCHEMA = 'kicad-scene-pcb-diagnostics/1'


def summarize(board, name, *, limit=20):
    if not 1 <= limit <= 1000:
        raise ValueError('limit must be 1..1000')
    if name not in board.nets and not any(o.net == name for o in board.copper):
        raise ValueError(f'unknown PCB net {name!r}')
    copper = [o for o in board.copper_objects() if o.net == name and o.kind != 'copper_graphic']
    # Existing canonical connectivity indexes by object ID. Legacy malformed
    # files lacking unique IDs cannot support a reliable physical result.
    duplicates = [key for key, n in Counter(o.id for o in board.copper_objects()).items() if n > 1]
    result = None if duplicates else pcb_connectivity.analyze(board)
    net = result.nets.get(name) if result else None
    components = [c for c in result.components if name in c.nets] if result else None
    layers = [layer for layer in board.copper_layers if any(layer in o.layers for o in copper)]
    zones = [z for z in board.zones if z.net == name and not z.is_keepout]
    tracks = [t for t in board.tracks if t.net == name]
    pads = [p for p in board.pads if p.net == name]
    vias = [v for v in board.vias if v.net == name]
    union = unary_union([o.geometry for o in copper]); reasons = sorted(set(board.unsupported + (result.unsupported if result else [f"duplicate copper identity {key!r}" for key in duplicates])))
    stored_fill = [{'id': z.id, 'layers': list(z.layers), 'status': z.status, 'filled_layers': sorted(set(z.fill_layers))} for z in zones]
    coverage = 'incomplete' if reasons or any(not z.fills for z in zones) else 'stored-copper' if zones else 'parsed-copper'
    return {'schema': SCHEMA, 'net': name, 'coverage': coverage, 'source': str(board.path),
            'source_sha256': sha256(board.path.read_bytes()).hexdigest() if board.path.is_file() else None,
            'counts': {'pads': len(pads), 'tracks': len(tracks), 'vias': len(vias), 'zones': len(zones), 'copper_objects': len(copper)},
            'layers': layers, 'bounds_mm': [round(x, 6) for x in union.bounds] if not union.is_empty else None,
            'min_track_width_mm': min((t.width for t in tracks), default=None),
            'filled_zone_area_mm2_by_layer': {layer: round(unary_union([o.geometry for o in copper if o.kind == 'zone' and layer in o.layers]).area, 6) for layer in layers},
            'physical_components': len(components) if components is not None else None, 'terminal_connectivity': None if net is None else {'status': net.status, 'terminal_count': len(net.terminals), 'required_connections': net.required, 'missing_connections': net.missing, 'groups': [group[:limit] for group in net.components[:limit]], 'groups_truncated': len(net.components) > limit or any(len(g) > limit for g in net.components)},
            'shorts': [{'id': s['id'], 'nets': s['nets'], 'position': s['position'], 'objects': s['objects'][:limit], 'objects_truncated': len(s['objects']) > limit} for s in (result.shorts if result else []) if name in s['nets']][:limit],
            'short_count': sum(name in s['nets'] for s in result.shorts) if result else None, 'zones': stored_fill[:limit], 'zones_truncated': len(zones) > limit,
            'unsupported': reasons[:limit], 'unsupported_count': len(reasons), 'approximations': board.approximations[:limit],
            'note': 'Stored copper only; no refill, freshness, clearance, neck-width or current-capacity qualification. Run full DRC and fill checks.'}


def cmd(args):
    board = pcb_model.load(args.input)
    report = summarize(board, args.net, limit=args.limit)
    if args.format == 'json':
        text = json.dumps(report, indent=2)
    else:
        text = '\n'.join([f"{report['net']}: {report['coverage']}", f"Copper: {report['counts']}", f"Layers: {', '.join(report['layers'])}; min track width: {report['min_track_width_mm']} mm", f"Physical components: {report['physical_components']}; shorts: {report['short_count']}", f"Terminal connectivity: {report['terminal_connectivity']}", report['note']])
    if args.output:
        Path(args.output).write_text(text + '\n', encoding='utf-8')
    else:
        print(text)
    return 0


def add_parsers(sub):
    p = sub.add_parser('pcb-diagnose', help='summarize actual PCB copper and physical connectivity of one net')
    p.add_argument('input', help='.kicad_pcb or pcb-geometry JSON'); p.add_argument('--net', required=True); p.add_argument('--summary', action='store_true', help='summary is the default'); p.add_argument('--limit', type=int, default=20); p.add_argument('--format', choices=('text', 'json'), default='text'); p.add_argument('-o', '--output'); p.set_defaults(func=cmd)
