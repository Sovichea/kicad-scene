"""Add exact verified escape copper to a native PCB without rebuilding it."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID

from .. import constraint_bundle, drc, fill_io, sexpr, zone_fill
from .fanout_audit import _lost_partitions, materialize, placement_key, require_materialized, verify
from .geometry import audit, region_definition
from .native_input import prepare_native


def native_candidate(source, output, board, plan, saved_report, saved_svg):
    """Stage an additive native candidate and independently re-read its geometry.

    Existing authored zones may be refilled only under explicit reference
    window protection. Never edit the source, invent native zone settings,
    reuse stale fill, or synthesize destination project rules.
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
    definitions = lambda b: {r['id']: region_definition(r) for r in b['regions']}
    if definitions(draft) != definitions(board):
        raise ValueError('native materialization cannot author new or changed zone definitions')
    if board['regions'] and set(plan.get('refill_regions', [])) != set(definitions(board)):
        raise ValueError('native materialization requires explicit refill and reference protection for every existing zone')
    if fill_io.evidence_path(output).exists():
        raise ValueError('native materialization requires a new fill evidence path')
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
        if placement_key(actual) != placement_key(board) or any(actual[k] != draft[k] for k in ('tracks','vias')) or definitions(actual) != definitions(draft):
            raise ValueError('native materialization readback differs from verified witness or destination rules')
        targets = [output]
        if board['regions']:
            model, resolver = constraint_bundle.resolver_context(output, board_path=staged)
            fill = zone_fill.fill(model, resolver)
            if fill.status != 'complete' or fill.findings or fill.unsupported:
                raise ValueError('native materialization has incomplete or unresolved fill findings')
            filled = staged.parent / 'filled' / output.name
            serialization = fill_io.serialize_native(staged, model, fill, filled)
            if serialization['unsupported']:
                raise ValueError('native materialization fill serialization unsupported')
            actual = prepare_native(output, board_path=filled, preserve_fill=True)
            restored, resolver = constraint_bundle.resolver_context(output, board_path=filled)
            if (placement_key(actual) != placement_key(board) or
                    any(actual[k] != draft[k] for k in ('tracks','vias')) or
                    definitions(actual) != definitions(board) or
                    fill_io.freshness(restored, resolver, filled)['status'] != 'fresh'):
                raise ValueError('native materialization fill readback differs from verified witness or destination rules')
            if list(_lost_partitions(audit(board), audit(actual))):
                raise ValueError('native materialization lost existing pad connectivity')
            payload = filled.read_bytes()
            targets.append(fill_io.evidence_path(output))
            content = [payload, fill_io.evidence_path(filled).read_bytes()]
        else:
            content = [payload]
        require_materialized(actual, plan)
        report, svg = verify(actual, plan)
        output.parent.mkdir(parents=True, exist_ok=True)
        published = []
        try:
            for target, data in zip(targets, content):
                with target.open('xb') as stream:
                    published.append(target)
                    stream.write(data)
        except OSError:
            for target in published:
                target.unlink()
            raise
    return report, svg
