"""Populate an anchor-only native board from an approved KiCad S-expression netlist.

This is an inventory staging tool, not placement: new footprints are parked off-board.
Existing footprints, board outline, stackup, rules and schematic are immutable.
Run with native pcbnew Python and kicad-scene on PYTHONPATH.
"""
import argparse, hashlib, json, uuid, shutil, os, sys
from pathlib import Path
import pcbnew as p
sys.path.insert(0, os.environ.get("KICAD_SCENE_SRC", ""))
from kicad_scene.sexpr import parse_file, child, child_all, value


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stage(source, netlist, destination, stock, report):
    source, netlist, destination, stock, report = map(Path, (source, netlist, destination, stock, report))
    if destination.exists():
        raise ValueError('destination must not exist')
    root = parse_file(netlist)
    comps = {value(c, 'ref'): c for c in child_all(child(root, 'components'), 'comp')}
    if len(comps) != len(child_all(child(root, 'components'), 'comp')):
        raise ValueError('duplicate reference')
    terminals = {}
    for net in child_all(child(root, 'nets'), 'net'):
        for node in child_all(net, 'node'):
            key = value(node, 'ref'), value(node, 'pin')
            if key in terminals:
                raise ValueError(f'duplicate logical terminal {key}')
            terminals[key] = (value(net, 'name'), value(node, 'pinfunction', ''), value(node, 'pintype', ''))
    shutil.copytree(source.parent, destination)
    target = destination / source.name
    board = p.LoadBoard(str(target))
    original = {f.GetReference(): f for f in board.GetFootprints()}
    nets = {str(k): v for k, v in board.GetNetsByName().items()}
    created = []
    # Determine parking grid from the board's real bounding box; never interpret it as final placement.
    edge = board.GetBoardEdgesBoundingBox()
    x0, y0 = p.ToMM(edge.GetRight()) + 15, p.ToMM(edge.GetTop())
    for i, ref in enumerate(sorted(comps.keys() - original.keys(), key=lambda r: (value(child(comps[r], 'sheetpath'), 'names'), r))):
        comp = comps[ref]
        lib_id = value(comp, 'footprint')
        lib, name = lib_id.split(':', 1)
        local = destination / (lib + '.pretty')
        library = local if local.is_dir() else stock / (lib + '.pretty')
        mod = library / (name + '.kicad_mod')
        if not mod.is_file():
            raise FileNotFoundError(mod)
        fp = p.FootprintLoad(str(library), name)
        if fp is None:
            raise ValueError(f'failed to load {lib_id}')
        fp.SetFPIDAsString(lib_id)
        fp.SetReference(ref)
        fp.SetValue(value(comp, 'value'))
        path = p.KIID_PATH()
        for token in (value(child(comp, 'sheetpath'), 'tstamps').strip('/') + '/' + value(comp, 'tstamps')).strip('/').split('/'):
            path.push_back(p.KIID(token))
        fp.SetPath(path)
        fp.SetSheetname(value(child(comp, 'sheetpath'), 'names'))
        properties = {value(q, 'name'): value(q, 'value') for q in child_all(comp, 'property')}
        fp.SetSheetfile(properties.get('Sheetfile', ''))
        fp.SetDNP('dnp' in properties)
        fp.SetExcludedFromBOM('exclude_from_bom' in properties)
        fp.SetLocked(False)
        # Synchronize schematic BOM metadata, not just connectivity.
        for field in child_all(child(comp, 'fields'), 'field'):
            field_name = value(field, 'name')
            if field_name in ('Reference', 'Value', 'Footprint'):
                continue
            field_text = field[2] if len(field) > 2 else ''
            dst_field = fp.GetField(field_name)
            if dst_field is None:
                dst_field = p.PCB_FIELD(fp, p.FIELD_T_USER, field_name)
                fp.Add(dst_field)
            dst_field.SetText(field_text)
            dst_field.SetVisible(False)
        fp.SetPosition(p.VECTOR2I(p.FromMM(x0 + 20 * (i % 8)), p.FromMM(y0 + 20 * (i // 8))))
        board.Add(fp)
        # Stable IDs for all generated footprint entities (preserve existing IDs).
        namespace = uuid.UUID('b3c450dd-b536-4c31-bdee-e21e73c33756')
        for k, obj in enumerate([fp, *fp.Pads(), *fp.GetFields(), *fp.GraphicalItems(), *fp.Zones()]):
            obj.SetUuidDirect(p.KIID(str(uuid.uuid5(namespace, f'{path.AsString()}:{k}'))))
        physical = set()
        for pad in fp.Pads():
            number = pad.GetNumber()
            key = ref, number
            if pad.GetAttribute() == p.PAD_ATTRIB_NPTH or not number:
                continue
            physical.add(number)
            if key not in terminals:
                raise ValueError(f'unmapped physical pad {key}')
            name, pinfunc, pintype = terminals[key]
            if name not in nets:
                net = p.NETINFO_ITEM(board, name)
                board.Add(net)
                nets[name] = net
            pad.SetNet(nets[name])
            pad.SetPinFunction(pinfunc)
            pad.SetPinType(pintype)
        expected = {pin for (r, pin) in terminals if r == ref}
        if physical != expected:
            raise ValueError(f'{ref}: pad numbers differ: {physical ^ expected}')
        created.append({'reference': ref, 'footprint': lib_id, 'library_sha256': digest(mod), 'source': 'project' if local.is_dir() else 'stock', 'sheet': value(child(comp, 'sheetpath'), 'names')})
    p.SaveBoard(str(target), board)
    report.write_text(json.dumps({'schema':'staged-inventory/1', 'status':'UNPLACED', 'source_sha256':digest(source), 'board_sha256':digest(target), 'anchors':sorted(original), 'added':created, 'logical_nets':len(child_all(child(root, 'nets'), 'net')), 'logical_terminals':len(terminals)}, indent=2,sort_keys=True)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('source','netlist','destination','stock','report'):
        parser.add_argument(name,type=Path)
    args=parser.parse_args(); stage(**vars(args))
