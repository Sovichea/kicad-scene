"""Deterministic native KiCad export for the internal PCB authoring model."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import shutil

from shapely.geometry import Polygon

from . import pcb_model, zone_fill
from .geom import rotate

SCHEMA = "kicad-scene-native-export/1"
LAYER_ORDER = {
    "F.Cu": (0, "signal"), "B.Cu": (31, "signal"),
    "In1.Cu": (1, "power"), "In2.Cu": (2, "power"),
    "In3.Cu": (3, "power"), "In4.Cu": (4, "power"),
    "In5.Cu": (5, "power"), "In6.Cu": (6, "power"),
    "In7.Cu": (7, "power"), "In8.Cu": (8, "power"),
}


def _uuid(value: str) -> str:
    digest = sha256(("kicad-scene:" + value).encode()).hexdigest()
    return f"{digest[:8]}-{digest[8:12]}-{digest[12:16]}-{digest[16:20]}-{digest[20:32]}"


def _num(value: float) -> str:
    return f"{float(value):.6f}".rstrip("0").rstrip(".")


def _points(points) -> str:
    return " ".join(f"(xy {_num(x)} {_num(y)})" for x, y in points)


def _shape_polygon(shape: dict) -> Polygon | None:
    if shape.get("kind") == "rect":
        b = shape["bounds"]
        return Polygon([(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])])
    if shape.get("kind") == "polygon":
        return Polygon(shape["outer"], shape.get("holes", []))
    if shape.get("kind") == "circle":
        from shapely.geometry import Point
        return Point(*shape["at"]).buffer(shape["diameter"] / 2, quad_segs=48)
    return None


def _outline(board: pcb_model.Board) -> str:
    polygons = zone_fill._polygons(board.outline)
    if not polygons:
        raise ValueError("board outline is required for native export")
    polygon = max(polygons, key=lambda item: item.area)
    x0, y0, x1, y1 = polygon.bounds
    if abs(polygon.area - (x1 - x0) * (y1 - y0)) < 1e-6:
        return (f'  (gr_rect (start {_num(x0)} {_num(y0)}) (end {_num(x1)} {_num(y1)})\n'
                '    (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))')
    return (f'  (gr_poly (pts {_points(list(polygon.exterior.coords)[:-1])})\n'
            '    (stroke (width 0.05) (type default)) (fill none) (layer "Edge.Cuts"))')


def _pad(pad: dict, layers: tuple[str, ...], net_ids: dict[str, int]) -> str:
    shape = pad.get("shape", {})
    kind = shape.get("kind")
    at = pad.get("at", [0, 0])
    size = (0.0, 0.0)
    if kind == "rect":
        b = shape["bounds"]
        size = (b[2] - b[0], b[3] - b[1])
        kicad_shape = "rect"
        body = f'(size {_num(size[0])} {_num(size[1])})'
    elif kind == "circle":
        size = (shape["diameter"], shape["diameter"])
        kicad_shape = "circle"
        body = f'(size {_num(size[0])} {_num(size[1])})'
    elif kind == "polygon":
        polygon = Polygon(shape["outer"], shape.get("holes", []))
        b = polygon.bounds
        size = (b[2] - b[0], b[3] - b[1])
        kicad_shape = "custom"
        body = (f'(size {_num(size[0])} {_num(size[1])}) '
                f'(primitives (gr_poly (pts {_points(shape["outer"])}) '
                '(stroke (width 0) (type default)) (fill solid)))')
    else:
        raise ValueError(f"unsupported pad shape {kind!r}")
    pad_type = "thru_hole" if pad.get("plated") else "np_thru_hole" if pad.get("drill_mm") else "smd"
    layers_text = " ".join(f'"{layer}"' for layer in pad.get("layers", []))
    drill = pad.get("drill_mm") or 0
    drill_text = f" (drill {_num(drill)})" if drill else ""
    net = pad.get("net")
    net_text = f' (net {net_ids[net]} "{net}")' if net in net_ids else ""
    number = str(pad.get("pin", ""))
    return (f'    (pad "{number}" {pad_type} {kicad_shape} '
            f'(at {_num(at[0])} {_num(at[1])}) {body}{drill_text} '
            f'(layers {layers_text}){net_text} (uuid "{_uuid(str(pad.get("id", number)))}"))')


def write_native(source, board: pcb_model.Board, output, *, schematic=None,
                 project=None, title="kicad-scene export",
                 project_rules=None) -> dict:
    source = Path(source)
    output = Path(output)
    schematic = Path(schematic) if schematic is not None else None
    project = Path(project) if project is not None else None
    data = json.loads(source.read_text(encoding="utf-8"))
    nets = [str(net) for net in data.get("nets", [])]
    net_ids = {net: index + 1 for index, net in enumerate(nets)}
    layers = [str(layer) for layer in data.get("layers", board.copper_layers)]
    layer_lines = []
    for layer in layers:
        number, kind = LAYER_ORDER.get(layer, (len(layer_lines) + 1, "signal"))
        layer_lines.append(f'    ({number} "{layer}" {kind})')
    layer_lines.append('    (44 "Edge.Cuts" user)')
    layer_lines.append('    (49 "F.Fab" user)')
    layer_lines.append('    (50 "F.SilkS" user)')
    net_lines = ['  (net 0 "")'] + [f'  (net {net_ids[net]} "{net}")' for net in nets]

    pad_by_part = {}
    for pad in data.get("pads", []):
        pad_by_part.setdefault(str(pad.get("part", "")), []).append(pad)
    footprints = []
    for part in data.get("parts", []):
        ref = str(part.get("id", part.get("reference", "")))
        origin = part.get("origin", [0, 0])
        angle = float(part.get("angle", 0.0))
        pads = []
        for pad in pad_by_part.get(ref, []):
            global_at = pad.get("at", [0, 0])
            local = rotate((global_at[0] - origin[0], global_at[1] - origin[1]), -angle)
            local_pad = dict(pad)
            local_pad["at"] = [round(local[0], 6), round(local[1], 6)]
            pads.append(_pad(local_pad, board.copper_layers, net_ids))
        reference_at = part.get("reference_at", [origin[0], origin[1] - 2])
        ref_local = rotate(
            (reference_at[0] - origin[0], reference_at[1] - origin[1]), -angle
        )
        library = str(part.get("footprint", "kicad-scene:part"))
        value = str(part.get("value", ""))
        footprints.append(
            f'  (footprint "{library}" (layer "F.Cu") (at {_num(origin[0])} {_num(origin[1])} {_num(angle)})\n'
            f'    (property "Reference" "{ref}" (at {_num(ref_local[0])} {_num(ref_local[1])} 0) (layer "F.SilkS"))\n'
            f'    (property "Value" "{value}" (at 0 0 0) (layer "F.Fab"))\n'
            f'    (attr smd)\n' + "\n".join(pads) + "\n  )"
        )

    tracks = []
    for track in data.get("tracks", []):
        net = track.get("net")
        net_text = f' (net "{net}")' if net in net_ids else ""
        tracks.append(
            f'  (segment (start {_num(track["a"][0])} {_num(track["a"][1])}) '
            f'(end {_num(track["b"][0])} {_num(track["b"][1])}) '
            f'(width {_num(track["width_mm"])}) (layer "{track["layer"]}"){net_text} '
            f'(uuid "{_uuid(str(track.get("id", "track")))}"))'
        )
    vias = []
    for via in data.get("vias", []):
        net = via.get("net")
        net_text = f' (net "{net}")' if net in net_ids else ""
        vias.append(
            f'  (via (at {_num(via["at"][0])} {_num(via["at"][1])}) '
            f'(size {_num(via["diameter_mm"])}) (drill {_num(via["drill_mm"])}) '
            f'(layers "F.Cu" "B.Cu"){net_text} (uuid "{_uuid(str(via.get("id", "via")))}"))'
        )
    zones = []
    zone_by_id = {zone.id: zone for zone in board.zones}
    for entry in data.get("regions", []):
        zone_id = str(entry.get("id", ""))
        zone = zone_by_id.get(zone_id)
        shape = _shape_polygon(entry.get("shape", {}))
        if shape is None or zone is None:
            continue
        net = entry.get("net")
        net_text = f' (net "{net}")' if net in net_ids else " (net 0)"
        fills = []
        for layer in zone.layers:
            geometry = zone_fill._union([
                item for item, item_layer in zip(zone.fills, zone.fill_layers) if item_layer == layer
            ])
            for item in zone_fill.serialize_geometry(geometry, layer):
                fills.append(
                    f'    (filled_polygon (layer "{layer}") '
                    f'(pts {_points(item["points"])}))'
                )
        zones.append(
            f'  (zone{net_text} (layer "{entry.get("layer", "F.Cu")}") '
            f'(uuid "{_uuid(zone_id)}") (hatch edge 0.5)\n'
            f'    (connect_pads yes (clearance {_num(zone.connect_clearance)}))\n'
            f'    (min_thickness {_num(zone.min_thickness)})\n'
            f'    (fill yes (thermal_gap {_num(zone.thermal_gap)}) '
            f'(thermal_bridge_width {_num(zone.thermal_bridge)}))\n'
            f'    (polygon (pts {_points(list(shape.exterior.coords)[:-1])}))\n'
            + ("\n".join(fills) + "\n" if fills else "") + "  )"
        )
    for entry in data.get("keepouts", []):
        shape = _shape_polygon(entry.get("shape", {}))
        if shape is None:
            continue
        zones.append(
            f'  (zone (net 0) (layer "{entry.get("layers", ["F.Cu"])[0]}") '
            f'(uuid "{_uuid(str(entry.get("id", "keepout")))}") (hatch edge 0.5)\n'
            '    (keepout (copperpour not_allowed) (tracks not_allowed) '
            '(vias not_allowed) (pads not_allowed))\n'
            f'    (polygon (pts {_points(list(shape.exterior.coords)[:-1])}))\n  )'
        )
    text = "\n".join([
        '(kicad_pcb (version 20240108) (generator kicad_scene)',
        f'  (general (thickness {_num(data.get("thickness_mm", 1.6) or 1.6)}))',
        '  (paper "A4")',
        '  (title_block (title "%s") (rev "kicad-scene"))' % title.replace('"', "'"),
        '  (layers',
        *layer_lines,
        '  )',
        *net_lines,
        '  (setup (pad_to_mask_clearance 0))',
        _outline(board),
        *footprints,
        *tracks,
        *vias,
        *zones,
        '  (embedded_fonts no)',
        ')',
        '',
    ])
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8", newline="\n")
    if schematic is not None:
        shutil.copyfile(schematic, output.with_suffix(schematic.suffix))
    if project is not None:
        rules = data.get("rules", {})
        merged_rules = {
            "min_clearance": rules.get("clearance_mm", 0.2),
            "min_track_width": rules.get("track_width_mm", 0.2),
            "min_through_hole_diameter": rules.get("min_through_hole_diameter", 0.2),
            "min_hole_clearance": rules.get("hole_clearance_mm", 0.2),
            "min_copper_edge_clearance": rules.get("edge_clearance_mm", 0.2),
        }
        merged_rules.update(project_rules or {})
        project_data = {
            "board": {"design_settings": {"rules": merged_rules}},
            "meta": {"filename": output.with_suffix(".kicad_pro").name, "version": 3},
            "net_settings": {"classes": [{
                "name": "Default", "clearance": rules.get("clearance_mm", 0.2),
                "track_width": rules.get("track_width_mm", 0.2),
                "via_diameter": 0.6, "via_drill": 0.3,
            }], "meta": {"version": 5}},
            "sheets": [],
        }
        project.write_text(json.dumps(project_data, indent=2) + "\n", encoding="utf-8")
    return {
        "schema": SCHEMA,
        "output": str(output),
        "footprints": len(footprints),
        "pads": sum(len(items) for items in pad_by_part.values()),
        "tracks": len(tracks),
        "vias": len(vias),
        "zones": len(zones),
        "layers": layers,
    }
