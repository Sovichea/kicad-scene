"""Author the compact-radio board from explicit placement and copper.

Run after generate-schematic.mjs. No prior KiCad project or board is an input.
This reproduces the authored placement and copper. Plane fills
are intentionally regenerated separately.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import shutil
from kicad_scene import sexpr
from kicad_scene.pcb_export import _direct_children, _tag, _quote, _num, _uuid

SOURCE = Path(__file__).resolve().parent / 'layout-source'


def read(name):
    return json.loads((SOURCE / name).read_text())


def children(text):
    return [text[a:b] for a, b in _direct_children(text, 0)]


def coords(values):
    return ' '.join(_num(v) for v in values)


def identity(text, key):
    return text.rstrip()[:-1] + f' (uuid "{_uuid("compact-radio:" + key)}"))'


def rotate_local_at(text, angle, omit_zero=False):
    node = next(n for n in children(text) if _tag(n) == 'at')
    at = sexpr.parse(node)
    rotation = ((float(at[3]) if len(at) > 3 else 0) + angle) % 360
    position = ' '.join(at[1:3])
    tail = '' if rotation == 0 and omit_zero else ' ' + _num(rotation)
    return text.replace(node, f'(at {position}{tail})', 1)


def footprint(part, models):
    ref = part['ref']
    template = SOURCE / 'footprints' / (part['geometry'] + '.kicad_mod')
    items = children(template.read_text())
    pose = part['at_mm'] + ([part['angle_deg']] if part['angle_deg'] else [])
    result = [f'(layer {_quote(part["side"])})', f'(at {coords(pose)})',
              f'(path {_quote(part["schematic_path"])})']
    if part['locked']:
        result.append('(locked yes)')
    for i, field in enumerate(part['fields']):
        result.append(identity(field, f'{ref}:field:{i}'))
    pads = iter(part['pad_nets'])
    for i, item in enumerate(items):
        tag = _tag(item)
        if tag in ('version', 'generator', 'layer', 'model'):
            continue
        if tag == 'pad':
            item = rotate_local_at(item, part['angle_deg'], omit_zero=True)
            net = next(pads)
            if net is not None:
                item = item[:-1] + f' (net {_quote(net)}))'
        elif tag == 'fp_text':
            item = rotate_local_at(item, part['angle_deg'])
        if tag == 'pad' or tag.startswith('fp_'):
            item = identity(item, f'{ref}:geometry:{i}')
        result.append(item)
    if next(pads, ...) is not ...:
        raise ValueError('unused pad-net assignments: ' + ref)
    result.extend(models[part['footprint']])
    return identity(f'(footprint {_quote(part["footprint"])}\n' + '\n'.join(result) + ')', ref)


def write_board(output):
    placement = read('placement.json')['parts']
    library = SOURCE.parent / 'library'
    models = {}
    for root in (library / 'pinned' / 'footprints', library / 'footprints'):
        for item in sorted(root.glob('*.pretty/*.kicad_mod')):
            identifier = f'{item.parent.stem}:{item.stem}'
            models[identifier] = [node for node in children(item.read_text(encoding='utf-8'))
                                  if _tag(node) == 'model']
    if missing := sorted({part['footprint'] for part in placement if not models.get(part['footprint'])}):
        raise ValueError(f'missing 3D model references: {", ".join(missing)}')
    shutil.copytree(library / 'models', output / 'models')
    copper = read('copper.json')
    settings = read('board-settings.json')['settings']
    if len({p['ref'] for p in placement}) != len(placement):
        raise ValueError('duplicate component reference')
    items = ['(version 20260206)', '(generator "kicad_scene_author")', '(generator_version "0.1")']
    items += [settings[key] for key in ('general', 'paper', 'layers', 'setup')]
    items += [footprint(p, models) for p in placement]
    items.append(identity(settings['gr_rect'], 'outline'))
    for i, t in enumerate(copper['tracks']):
        items.append(identity(f'(segment (start {coords(t["start_mm"])}) (end {coords(t["end_mm"])}) '
                              f'(width {_num(t["width_mm"])}) (layer {_quote(t["layer"])}) (net {_quote(t["net"])}))', f'track:{i}'))
    for i, v in enumerate(copper['vias']):
        layers = ' '.join(map(_quote, v['layers']))
        items.append(identity(f'(via (at {coords(v["at_mm"])}) (size {_num(v["diameter_mm"])}) '
                              f'(drill {_num(v["drill_mm"])}) (layers {layers}) (net {_quote(v["net"])}))', f'via:{i}'))
    for i, z in enumerate(copper['planes']):
        points = ' '.join(f'(xy {coords(p)})' for p in z['outline_mm'])
        items.append(identity(f'(zone (net {_quote(z["net"])}) (layer {_quote(z["layer"])}) (hatch edge 0.5) '
                              f'(connect_pads yes (clearance {_num(z["clearance_mm"])})) '
                              f'(min_thickness {_num(z["minimum_thickness_mm"])}) '
                              f'(fill yes (thermal_gap {_num(z["thermal_gap_mm"])}) (thermal_bridge_width {_num(z["thermal_bridge_width_mm"])}) '
                              f'(island_removal_mode {z["island_removal_mode"]})) (polygon (pts {points})))', f'plane:{i}'))
    items.append(settings['embedded_fonts'])
    (output / 'radio.kicad_pcb').write_text('(kicad_pcb\n' + '\n'.join(items) + '\n)\n')
    project_path = output / 'radio.kicad_pro'
    project = json.loads(project_path.read_text())
    project.update(read('project-rules.json'))
    project_path.write_text(json.dumps(project, indent=2) + '\n')
    print(f'Authored {len(placement)} footprints, {len(copper["tracks"])} segments, {len(copper["vias"])} vias, {len(copper["planes"])} plane outlines.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='directory containing the newly authored radio schematic')
    args = parser.parse_args()
    if not (args.output / 'radio.kicad_sch').is_file():
        parser.error('generate the hierarchical schematic first')
    if (args.output / 'radio.kicad_pcb').exists():
        parser.error('refusing to overwrite an existing board')
    write_board(args.output)


if __name__ == '__main__':
    main()
