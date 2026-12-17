"""Read-only review of temporary terminal launches flagged by native KiCad."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from .. import native, sexpr
from .fanout_audit import placement_key
from .geometry import digest
from .native_input import prepare_native


def _tracks(board):
    rows = {r['id']: r for r in board['tracks']}
    if len(rows) != len(board['tracks']):
        raise ValueError('duplicate track identity')
    return rows


def classify(frozen, staged, routed, native_drc, *, temporary, protected_nets,
             protected_layers, locked=()):
    """Identify review candidates, never approve a deletion."""
    boards = (frozen, staged, routed)
    stamp = {(placement_key(b), b.get('constraints_fingerprint')) for b in boards}
    if len(stamp) != 1 or not frozen.get('constraints_fingerprint'):
        raise ValueError('frozen, staged and routed board placements/rules must match')
    frozen_tracks, staged_tracks, routed_tracks = map(_tracks, boards)
    if any(staged_tracks.get(k) != row or routed_tracks.get(k) != row
           for k, row in frozen_tracks.items()):
        raise ValueError('frozen tracks were changed, removed, or restamped')
    def segment_geometry(row):
        return (row['net'], row['layer'], row['width_mm'],
                tuple(sorted((tuple(row['a']), tuple(row['b'])))))
    frozen_segments = {segment_geometry(t) for t in frozen_tracks.values() if 'mid' not in t}
    temp = set(temporary)
    if len(temp) != len(temporary) or not temp <= staged_tracks.keys():
        raise ValueError('temporary track UUIDs must be distinct and present in the staged board')
    if not set(protected_nets) <= set(routed['nets']) or not set(protected_layers) <= set(routed['layers']):
        raise ValueError('unknown protected net or layer')
    marks = native_drc.get('violations')
    if not isinstance(marks, list) or any(not isinstance(native_drc.get(k), list)
                                         for k in ('unconnected_items', 'schematic_parity')):
        raise ValueError('incomplete native DRC/parity report')
    rows = []
    for mark in marks:
        if mark.get('type') != 'track_dangling':
            continue
        items = mark.get('items', [])
        key = items[0].get('uuid') if len(items) == 1 else None
        t = routed_tracks.get(key)
        if t is None or 'mid' in t or staged_tracks.get(key) != t:
            status = 'unmatched-or-changed'
        elif (key in frozen_tracks or key in locked or segment_geometry(t) in frozen_segments
              or t['net'] in protected_nets or t['layer'] in protected_layers):
            status = 'protected'
        elif key not in temp:
            status = 'not-declared-temporary'
        else:
            status = 'review-candidate'
        rows.append({'uuid': key, 'status': status, 'track': t})
    return {'schema': 'pcb-temporary-stub-review/1',
            'scope': 'Read-only. No track is authorized for removal by this report.',
            'board_digests': {k: digest(b) for k, b in zip(('frozen', 'staged', 'routed'), boards)},
            'candidates': sum(r['status'] == 'review-candidate' for r in rows),
            'findings': rows}


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cli(args):
    try:
        paths = [Path(getattr(args, key)).resolve() for key in ('frozen', 'staged', 'routed')]
        if len(set(paths)) != 3 or any(p.suffix != '.kicad_pcb' for p in paths):
            raise ValueError('supply distinct native frozen, staged and routed PCBs')
        routed = paths[-1]
        related = [p for board in paths for p in
                   (board.with_suffix('.kicad_pro'), board.with_suffix('.kicad_dru'), board.with_suffix('.kicad_sch'))
                   ]
        watched = set(paths + related)
        def snapshot():
            return {p: _sha(p) if p.is_file() else None for p in watched}
        before = snapshot()
        tool = native.discover(args.kicad_cli)
        if tool is None:
            raise ValueError('native KiCad CLI is required')
        boards = [prepare_native(p, preserve_fill=True) for p in paths]
        locked = set()
        for p in paths:
            tree = sexpr.parse(p.read_text(encoding='utf-8'))
            for t in sexpr.child_all(tree, 'segment'):
                if 'locked' in t or sexpr.has(t, 'locked'):
                    locked.add(sexpr.value(t, 'uuid') or sexpr.value(t, 'tstamp'))
        with TemporaryDirectory(prefix='kicad-scene-stub-review-') as temp:
            report = Path(temp) / 'native.json'
            result = subprocess.run([str(tool), 'pcb', 'drc', '--schematic-parity', '--format',
                                     'json', '-o', str(report), str(routed)],
                                    capture_output=True, text=True, timeout=60)
            if result.returncode != 0 or not report.is_file():
                raise ValueError('native DRC/parity did not produce a complete report')
            findings = json.loads(report.read_text(encoding='utf-8'))
        if snapshot() != before:
            raise ValueError('native inputs changed during review')
        verdict = classify(*boards, findings, temporary=args.temporary,
                           protected_nets=args.protected_net or [], protected_layers=args.protected_layer or [],
                           locked=locked)
        verdict['native_pcb_sha256'] = {k: before[p] for k,p in zip(('frozen','staged','routed'), paths)}
        output = Path(args.output)
        with output.open('x', encoding='utf-8') as stream:
            stream.write(json.dumps(verdict, ensure_ascii=False, indent=2) + '\n')
        print(f'{verdict["candidates"]} temporary stub candidates for review; no changes made')
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        print('fanout-stub-review: ' + str(exc), file=sys.stderr)
        return 2


def add_parser(sub):
    p = sub.add_parser('fanout-stub-review', help='read-only native review of explicitly temporary launch tracks')
    for name in ('frozen', 'staged', 'routed'):
        p.add_argument('--'+name, required=True)
    p.add_argument('--temporary', action='append', required=True, help='declared temporary straight segment UUID; repeatable')
    p.add_argument('--protected-net', action='append', help='approved protected net; repeatable')
    p.add_argument('--protected-layer', action='append', help='approved protected layer; repeatable')
    p.add_argument('--kicad-cli')
    p.add_argument('-o', '--output', required=True)
    p.set_defaults(func=cli)
