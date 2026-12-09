"""Read-only reference evidence probe; no placement or routing decisions.

Run with kicad-scene-reference installed. Only the experimental command imports it.
The engineering agent explicitly selects the source board, pattern, target anchor,
and net correspondence. Output cannot be applied as a placement patch.
"""
from __future__ import annotations
import argparse
import math
from pathlib import Path


def probe(catalog_path, board_id, pattern_id, geometry_path, poses_path, target_ref, net_map, expected_package):
    from kicad_scene_reference.catalog import Catalog
    from kicad_scene_reference.geometry import local_to_board
    from kicad_scene_reference.provenance import read_json, sha256_file
    from kicad_scene_reference.pattern_validation import validate_series_endpoints

    catalog = Catalog(catalog_path)
    if not catalog.package or catalog.manifest.get('package_id') != expected_package:
        raise ValueError('Require the explicitly pinned compressed catalog package')
    summary = catalog.board(board_id)
    placement = catalog.placement(board_id)
    pattern = next((p for p in catalog.patterns(board_id) if p['id'] == pattern_id), None)
    if pattern is None:
        raise ValueError('Unknown pattern')
    components = placement['components']
    if pattern['kind'] == 'series_termination':
        errors = validate_series_endpoints(pattern, components)
        if errors:
            raise ValueError('Source pattern semantic validation failed: ' + '; '.join(errors))
        raise ValueError('Series target role mapping is not implemented in this probe')
    if pattern['kind'] != 'bga_backside_decoupling':
        raise ValueError('Only BGA backside decoupling is supported by this probe')
    geometry = read_json(geometry_path)
    poses = read_json(poses_path)
    if geometry.get('schema') != 'routing-review-geometry/1' or geometry.get('units') != 'mm':
        raise ValueError('Unrecognized target geometry')
    src = next(c for c in components if c['reference'] == pattern['anchor']['reference'])
    pose = poses[target_ref]
    mirrored = pose['layer'] == 'B.Cu'
    if pose['layer'] not in ('F.Cu', 'B.Cu'):
        raise ValueError('Unrecognized anchor side')
    source_pads = {p['number']: p for p in src['pads']}
    target_list = [p for p in geometry['pads'] if p['part'] == target_ref]
    target_pads = {p['pin']: p for p in target_list}
    if len(source_pads) != len(src['pads']) or len(target_pads) != len(target_list) or set(source_pads) != set(target_pads):
        raise ValueError('Physical pin IDs are not a bijection')
    residuals = []
    for number, pad in sorted(source_pads.items()):
        position = local_to_board(tuple(pad['local_mm']), tuple(pose['at']), pose['angle'], mirrored)
        residuals.append(math.dist(position, target_pads[number]['at']))
        if pose['layer'] not in target_pads[number]['layers']:
            raise ValueError('Target anchor pad layer mismatch')
    if max(residuals, default=math.inf) > .002:
        raise ValueError('Physical pad geometry does not match')
    comp = {c['reference']: c for c in components}
    members = {m['reference']: m for m in pattern['members']}
    routing = catalog.routing(board_id)
    via = {v['id']:v for v in routing['vias']}
    hints = []
    for row in sorted(pattern['nets'], key=lambda r: r['capacitor']):
        number, power, ground = row['target_power_pad'], row['power_net'], row['ground_net']
        if power not in net_map or ground not in net_map or net_map[power] == net_map[ground]:
            raise ValueError('Explicit distinct power/ground mapping required')
        if source_pads[number]['net'] != power or target_pads[number]['net'] != net_map[power]:
            raise ValueError(f'Anchor power pin mismatch: {number}')
        member = members[row['capacitor']]
        cap = comp[row['capacitor']]
        if {p['net'] for p in cap['pads']} != {power, ground} or len(cap['pads']) != 2:
            raise ValueError('Source capacitor topology mismatch')
        if member['role'] != 'decoupling_capacitor' or member['side'] != cap['side']:
            raise ValueError('Source capacitor role or side mismatch')
        if row['return_path'] == 'via' and via.get(row['return_via'], {}).get('net') != ground:
            raise ValueError('Source return-via net mismatch')
        same = member['side_relation'] == 'same'
        if same != (src['side'] == cap['side']):
            raise ValueError('Source side relation mismatch')
        # A location to inspect, NOT a legal footprint pose. Actual target caps
        # and pad mapping, package, obstacles, escape and return path stay with engineer.
        at = local_to_board(tuple(member['offset_block_mm']), tuple(pose['at']), pose['angle'], mirrored)
        hints.append({'source_capacitor':cap['reference'],'source_footprint':cap['footprint'], 'source_value':cap['value'],
                      'target_power_pin':number,'target_power_net':net_map[power], 'target_ground_net':net_map[ground],
                      'inspect_at_mm':list(at),'inspect_side': ('B' if mirrored == same else 'F'),
                      'source_return_via':via.get(row.get('return_via')), 'source_distance_mm':row['target_to_capacitor_mm'],
                      'source_loop_proxy_mm':row['loop_perimeter_mm']})
    board_row = next(b for b in catalog.boards() if b['id']==board_id)
    return {'schema':'reference-engineering-probe/1','status':'advisory_only',
            'provenance':{'catalog_id':catalog.manifest['catalog_id'],'package_id':expected_package,'source':summary['source'],
                          'board_id':board_id,'pattern_id':pattern_id,
                          'artifact_sha256':{k:catalog.manifest['files'][v]['uncompressed_sha256'] for k,v in sorted(board_row['locators'].items())},
                          'target_geometry_sha256':sha256_file(geometry_path),'target_poses_sha256':sha256_file(poses_path)},
            'compatibility':{'target_ref':target_ref,'source_value':src['value'],'target_value':pose['value'],
                             'physical_pins_matched':len(residuals),'max_position_error_mm':max(residuals),
                             'power_pin_associations_matched':len(hints),'net_map':net_map},
            'inspection_hints':hints,'source_group_metrics':catalog.metrics(board_id)['patterns'][pattern_id],
            'policy':['Not placement instructions or approved target copper.','Agent must select actual capacitors, net/pin roles, legal placement regions and return-path constraints.',
                      'Do not import source footprints, traces, vias or layer assumptions into target.',
                      'Use existing deterministic candidate placement, protected copper and routing; accept only after independent target verification.']}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('catalog');p.add_argument('geometry',type=Path);p.add_argument('poses',type=Path)
    p.add_argument('--board',required=True);p.add_argument('--pattern',required=True);p.add_argument('--anchor',required=True)
    p.add_argument('--package-id',required=True);p.add_argument('--net',action='append',required=True,help='SOURCE=TARGET (explicit mapping)');p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();mapping=dict(x.split('=',1) for x in a.net)
    from kicad_scene_reference.provenance import write_json
    write_json(a.output,probe(a.catalog,a.board,a.pattern,a.geometry,a.poses,a.anchor,mapping,a.package_id))

if __name__=='__main__':main()
