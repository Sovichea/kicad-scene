"""Add exact verified escape copper to a native PCB without rebuilding it."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from .. import drc, sexpr
from .fanout_audit import materialize, placement_key, require_materialized, verify
from .native_input import prepare_native


def native_candidate(source, output, board, plan, saved_report, saved_svg):
    """Stage an additive native candidate and independently re-read its geometry.

    Currently qualified for zone-free boards only.
    Never edit the source, copy stale filled polygons into a changed zone, or
    synthesize destination project rules. Native boards with zones need a separate transactional fill implementation.
    """
    source, output = Path(source), Path(output)
    if source.suffix.lower() not in ('.kicad_pcb', '.kicad_pro') or output.suffix.lower() != '.kicad_pcb':
        raise ValueError('native materialization requires a native source and PCB output')
    if output.exists():
        raise ValueError('native materialization requires a new output')
    source_board, _ = drc._resolve(source, None)
    if not board.get('native_source') or prepare_native(source, preserve_fill=True) != board:
        raise ValueError('stale native materialization source')
    draft = materialize(board, plan, saved_report, saved_svg)
    if draft['regions'] or board['regions'] or plan.get('refill_regions'):
        raise ValueError('native materialization with changed zone fills is not supported; author and qualify the zones separately')
    require_materialized(draft, plan)
    previous = {r['id'] for kind in ('tracks', 'vias') for r in board[kind]}
    nodes = []
    text = source_board.read_bytes().decode('utf-8')
    tree = sexpr.parse(text)
    net_ids = {str(n[2]): str(n[1]) for n in sexpr.child_all(tree, 'net') if len(n) >= 3}
    quote = lambda v: json.dumps(str(v), ensure_ascii=False)
    num = lambda v: format(v, '.6f').rstrip('0').rstrip('.')
    def point(v):
        return ' '.join(num(x) for x in v)
    def net(r):
        return net_ids.get(r['net'], quote(r['net']))
    def identity(r):
        if str(UUID(r['id'])) != r['id']:
            raise ValueError('native materialization requires canonical UUID reservations')
        return quote(r['id'])
    for r in draft['tracks']:
        if r['id'] in previous:
            continue
        middle = f' (mid {point(r["mid"])})' if 'mid' in r else ''
        nodes.append(f'  ({"arc" if middle else "segment"} (start {point(r["a"])}){middle} (end {point(r["b"])}) (width {num(r["width_mm"])}) (layer {quote(r["layer"])}) (net {net(r)}) (uuid {identity(r)}))')
    for r in draft['vias']:
        if r['id'] in previous:
            continue
        if r['layers'] != board['layers']:
            raise ValueError('native materialization requires full-stack through vias')
        nodes.append(f'  (via (at {point(r["at"])}) (size {num(r["diameter_mm"])}) (drill {num(r["drill_mm"])}) (layers "F.Cu" "B.Cu") (net {net(r)}) (uuid {identity(r)}))')
    trimmed = text.rstrip()
    payload = (trimmed[:-1] + '\n' + '\n'.join(nodes) + '\n)' + text[len(trimmed):]).encode('utf-8') if nodes else text.encode('utf-8')
    with TemporaryDirectory(prefix='kicad-scene-fanout-native-') as directory:
        staged = Path(directory)/output.name
        staged.write_bytes(payload)
        actual = prepare_native(output, board_path=staged, preserve_fill=True)
        if placement_key(actual) != placement_key(board) or any(actual[k] != draft[k] for k in ('tracks','vias','regions')):
            raise ValueError('native materialization readback differs from verified witness or destination rules')
        require_materialized(actual, plan)
        report, svg = verify(actual, plan)
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open('xb') as stream:
            stream.write(payload)
    return report, svg
