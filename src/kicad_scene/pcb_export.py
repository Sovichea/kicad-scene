"""Deterministic native KiCad export for the internal PCB authoring model."""
from __future__ import annotations

import copy
import json
import math
import re
import shutil
import tempfile
from hashlib import sha256
from pathlib import Path

from shapely.geometry import Polygon

from . import pcb, pcb_model, rules, sexpr, zone_fill
from .geom import Box, rotate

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
    if pad.get("drill_slot") is not None:
        raise ValueError("slot export requires the original native footprint definition")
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


_ATOM = r'"(?:\\.|[^"\\])*"|[^\s()]+'
_ROOT = re.compile(r"(?s)^\s*\((footprint|module)\s+(" + _ATOM + r")")


def _unquote(value):
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return json.loads(value)
    return value


def _quote(value):
    return json.dumps(str(value))


def _node_spans(text, tag):
    pattern = re.compile(r"\(" + re.escape(tag) + r"(?=[\s)])")
    for match in pattern.finditer(text):
        start = match.start()
        depth = 0
        quoted = False
        escaped = False
        for index in range(start, len(text)):
            char = text[index]
            if quoted:
                if escaped:
                    escaped = False
                elif char == "\\":
                    escaped = True
                elif char == '"':
                    quoted = False
                continue
            if char == '"':
                quoted = True
            elif char == "(":
                depth += 1
            elif char == ")":
                depth -= 1
                if depth == 0:
                    yield start, index + 1, text[start:index + 1]
                    break


def _direct_children(text, start):
    depth = 0
    quoted = False
    escaped = False
    child_start = None
    for index in range(start, len(text)):
        char = text[index]
        if quoted:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                quoted = False
            continue
        if char == '"':
            quoted = True
        elif char == "(":
            depth += 1
            if depth == 2:
                child_start = index
        elif char == ")":
            depth -= 1
            if depth == 1 and child_start is not None:
                yield child_start, index + 1
                child_start = None
            elif depth == 0:
                return


def _tag(node):
    match = re.match(r"\(\s*(" + _ATOM + r")", node)
    return _unquote(match.group(1)) if match else ""


def _root_end(text):
    stripped = text.rstrip()
    return len(stripped) - 1 if stripped.endswith(")") else len(text)


def _replace_footprint_header(text, library_id, layer, x, y, angle, uuid, fixed=False):
    """Rewrite a library footprint as a placed board footprint.

    Positive KiCad footprint angles run counter-clockwise on screen while the
    authoring model uses clockwise angles, so the exported angle is negated.
    """
    match = _ROOT.match(text)
    if not match:
        raise ValueError("footprint definition has no footprint header")
    root_start = text.index("(", match.start())
    root_end = _root_end(text)
    name_end = match.end()
    skip = []
    for start, end in _direct_children(text, root_start):
        node = text[start:end]
        if _tag(node) in {"at", "uuid", "layer", "locked"}:
            skip.append((start, end))
    body = text[name_end:root_end]
    for start, end in reversed(skip):
        body = body[:start - name_end] + body[end - name_end:]
    placed_angle = -float(angle) % 360
    header = (
        f'(footprint {_quote(library_id)} (layer {_quote(layer)}) '
        f'(at {_num(x)} {_num(y)} {_num(placed_angle)}) (uuid "{uuid}")'
    )
    if fixed:
        header += " (locked yes)"
    return text[:root_start] + header + body + ")" + text[root_end + 1:]


def _set_property(text, name, value):
    escaped = re.escape(_quote(name))
    pattern = rf'(\(property\s+{escaped}\s+)("(?:\\.|[^"\\])*"|[^\s()]+)'
    changed, count = re.subn(pattern, lambda m: m.group(1) + _quote(value), text, count=1)
    if count:
        return changed
    pattern = rf'(\(fp_text\s+{re.escape(name.lower())}\s+)("(?:\\.|[^"\\])*"|[^\s()]+)'
    changed, count = re.subn(pattern, lambda m: m.group(1) + _quote(value), text, count=1)
    if count:
        return changed
    layer = "F.SilkS" if name == "Reference" else "F.Fab"
    match = _ROOT.match(text)
    if not match:
        return text
    return (
        text[:match.end()]
        + f' (property {_quote(name)} {_quote(value)} (at 0 0 0) (layer "{layer}"))'
        + text[match.end():]
    )


def _set_pad_net(node, net, net_id, uuid, placed_angle):
    children = list(_direct_children(node, 0))
    header = (node[:children[0][0]] if children else node[:-1]).rstrip()
    kept = []
    for start, end in children:
        token = node[start:end]
        tag = _tag(token)
        if tag in {"net", "uuid"}:
            continue
        if tag == "at":
            values = [value for value in token[1:-1].split() if value != "at"]
            if len(values) >= 2:
                local_angle = float(values[2]) if len(values) > 2 else 0.0
                angle = (local_angle + placed_angle) % 360
                token = f'(at {values[0]} {values[1]} {_num(angle)})'
        kept.append(token)
    if net is not None and net in net_id:
        kept.append(f'(net {net_id[net]} {_quote(net)})')
    kept.append(f'(uuid "{uuid}")')
    return header + " " + " ".join(kept) + ")"


def _flip_library_footprint(text):
    """Mirror a front-library definition in local Y before board rotation.

    KiCad stores back-side footprint coordinates already mirrored. Keep the
    packaged library unmodified; only the placed instance is transformed.
    Fail closed on asymmetric pad/graphic forms not covered by this adapter.
    """
    root = sexpr.parse(text)
    if sexpr.value(root, "layer") != "F.Cu":
        raise ValueError("back-side export requires a front-side library footprint")
    replacements = []
    for start, end in _direct_children(text, text.index("(")):
        node = text[start:end]
        tag = _tag(node)
        if tag == "pad":
            parsed = sexpr.parse(node)
            if parsed[3] not in {"rect", "circle", "oval", "roundrect"} or any(
                sexpr.find(parsed, key) is not None for key in
                ("offset", "chamfer", "chamfer_ratio", "padstack", "rect_delta", "primitives")
            ):
                raise ValueError("unsupported asymmetric back-side pad geometry")
        elif tag in {"zone", "group", "image"} or (tag.startswith("fp_") and tag not in {
            "fp_line", "fp_rect", "fp_circle", "fp_arc", "fp_poly", "fp_curve", "fp_text"
        }):
            raise ValueError(f"unsupported back-side footprint primitive: {tag}")
        elif tag != "property" and not tag.startswith("fp_"):
            continue
        # Coordinates in these objects are in footprint-local screen space.
        # Library pad angles are relative; mirror their sign before adding
        # the native board footprint angle in _set_pad_net.
        def reflect(match):
            kind, x, y, angle = match.groups()
            return f'({kind} {x} {_num(-float(y))}' + (
                f' {_num(-float(angle))}' if angle is not None else "") + ")"
        node = re.sub(r"\((at|start|end|mid|center|xy)\s+([-+\d.eE]+)\s+([-+\d.eE]+)(?:\s+([-+\d.eE]+))?\s*\)", reflect, node)
        def swap_layers(match):
            return re.sub(r'"([FB])\.([^"\s]+)"',
                          lambda m: '"' + ('B' if m[1] == 'F' else 'F') + '.' + m[2] + '"',
                          match[0])
        node = re.sub(r"\(layers?\s+[^()]+\)", swap_layers, node)
        if tag in {"property", "fp_text"}:
            # A local-Y reflection exchanges top/bottom justification. Back
            # text requires mirror justification for native display.
            def justify(match):
                tokens = match[1].split()
                tokens = [{"top":"bottom", "bottom":"top"}.get(t, t) for t in tokens]
                if "mirror" not in tokens:
                    tokens.append("mirror")
                return "(justify " + " ".join(tokens) + ")"
            if re.search(r"\(justify\s+[^()]+\)", node):
                node = re.sub(r"\(justify\s+([^()]+)\)", justify, node)
            elif re.search(r"\(effects\b", node):
                node = re.sub(r"\(effects\b", "(effects (justify mirror)", node, count=1)
            else:
                node = node[:-1] + " (effects (justify mirror)))"
        replacements.append((start, end, node))
    for start, end, node in reversed(replacements):
        text = text[:start] + node + text[end:]
    return text


def _instantiate_footprint(part, pads, net_ids, library_id):
    text = str(part["footprint_native"])
    expected = part.get("footprint_sha256")
    if expected and sha256(text.encode("utf-8")).hexdigest() != expected:
        raise ValueError(
            f"footprint definition hash mismatch for {part.get('id')}: "
            "the board and catalog definitions disagree"
        )
    ref = str(part.get("id", ""))
    origin = part.get("origin", [0, 0])
    angle = float(part.get("angle", 0.0))
    layer = "B.Cu" if str(part.get("layer", "F.Cu")) == "B.Cu" else "F.Cu"
    if layer == "B.Cu":
        text = _flip_library_footprint(text)
    text = _replace_footprint_header(
        text, library_id, layer, origin[0], origin[1], angle, _uuid(ref + ":footprint"),
        fixed=part.get("fixed", False),
    )
    text = _set_property(text, "Reference", ref)
    text = _set_property(text, "Value", str(part.get("value", "")))
    pin_nets = {}
    for pad in pads:
        number = str(pad.get("pin", ""))
        net = pad.get("net")
        if number and net:
            pin_nets[number] = net
        elif number and number not in pin_nets:
            pin_nets[number] = None
    placed_angle = -float(part.get("angle", 0.0)) % 360
    replacements = []
    for index, (start, end, node) in enumerate(_node_spans(text, "pad")):
        number_match = re.match(r"\(\s*pad\s+(" + _ATOM + r")", node)
        number = _unquote(number_match.group(1)) if number_match else ""
        net = pin_nets.get(number)
        node = _set_pad_net(node, net, net_ids,
                            _uuid(ref + ":pad:" + str(index)), placed_angle)
        replacements.append((start, end, node))
    for start, end, node in reversed(replacements):
        text = text[:start] + node + text[end:]
    children = list(_direct_children(text, text.index("(")))
    for index, (start, end) in reversed(list(enumerate(children))):
        node = text[start:end]
        if _tag(node) not in {"property", "zone"} and not _tag(node).startswith("fp_"):
            continue
        identity = f' (uuid "{_uuid(f"{ref}:child:{index}")}")'
        for left, right in _direct_children(node, 0):
            if _tag(node[left:right]) == "uuid":
                node = node[:left] + node[right:]
                break
        text = text[:start] + node[:-1] + identity + ")" + text[end:]
    return text


def _library_definition(text, name):
    match = _ROOT.match(text)
    if not match:
        raise ValueError("footprint definition has no footprint header")
    return f"(footprint {_quote(name)}" + text[match.end():].lstrip()


_SYMBOL = re.compile(r"\(\s*symbol\s+(" + _ATOM + r")")


def schematic_tree(schematic, destination):
    """Resolve child sheets before writing; preserve their relative paths."""
    source_root = Path(schematic).resolve()
    source_dir = source_root.parent
    target_root = Path(destination).resolve()
    target_dir = target_root.parent
    visited = {}
    active = set()
    destinations = set()

    def visit(source, target):
        source, target = source.resolve(), target.resolve()
        if source in active:
            raise ValueError(f"schematic hierarchy cycle at {source}")
        if source in visited:
            if visited[source] != target:
                raise ValueError(f"schematic referenced at multiple output locations: {source}")
            return
        if target in destinations:
            raise ValueError(f"schematic destination collision: {target}")
        if not source.is_file():
            raise ValueError(f"missing hierarchical schematic: {source}")
        if not source.is_relative_to(source_dir) or not target.is_relative_to(target_dir):
            raise ValueError("hierarchical sheets must remain inside the project directory")
        active.add(source)
        visited[source] = target
        destinations.add(target)
        node = sexpr.parse_file(source)
        if sexpr.tag(node) != "kicad_sch":
            raise ValueError(f"not a native schematic: {source}")
        for sheet in sexpr.child_all(node, "sheet"):
            filename = next((p[2] for p in sexpr.child_all(sheet, "property")
                             if len(p) > 2 and p[1].casefold() == "sheetfile"), None)
            if not filename:
                raise ValueError(f"sheet has no Sheetfile property in {source}")
            rel = Path(filename)
            if rel.is_absolute() or "\\" in filename or ":" in filename or "$" in filename:
                raise ValueError(f"unsupported hierarchical sheet path: {filename}")
            visit(source.parent / rel, target.parent / rel)
        active.remove(source)

    visit(source_root, target_root)
    return visited


def _export_symbol_libraries(schematics, project_dir, project_stem):
    """Write project-local symbol libraries from the schematic's lib_symbols.

    The authored schematic already embeds fully resolved symbol definitions.
    Extracting them keeps the exported project reproducible and avoids
    resolving an existing design against a newer installed library.
    """
    libraries: dict[str, list[tuple[str, str]]] = {}
    used: dict[tuple[str, str], str] = {}
    definitions = {}
    for schematic in schematics:
        text = Path(schematic).read_text(encoding="utf-8")
        block = next((node for _start, _end, node in _node_spans(text, "lib_symbols")), None)
        if block is None:
            continue
        for start, end in _direct_children(block, 0):
            node = block[start:end]
            match = _SYMBOL.match(node)
            if not match:
                continue
            identifier = _unquote(match.group(1))
            parsed = sexpr.parse(node)
            if identifier in definitions:
                if parsed != definitions[identifier]:
                    raise ValueError(f"conflicting embedded symbol definitions for {identifier}")
                continue
            definitions[identifier] = parsed
            library, name = identifier.split(":", 1) if ":" in identifier else ("project", identifier)
            safe_library = _safe_component(library)
            safe_name = _safe_component(name)
            key = (safe_library, safe_name)
            if key in used and used[key] != identifier:
                index = 2
                while (safe_library, f"{safe_name}_{index}") in used:
                    index += 1
                safe_name = f"{safe_name}_{index}"
                key = (safe_library, safe_name)
            used[key] = identifier
            body = f"(symbol {_quote(safe_name)}" + node[match.end():]
            libraries.setdefault(safe_library, []).append((safe_name, body))
    if not libraries:
        return {}, []
    paths = {}
    issues = []
    for library, symbols in sorted(libraries.items()):
        path = project_dir / "libraries" / "symbols" / f"{library}.kicad_sym"
        path.parent.mkdir(parents=True, exist_ok=True)
        content = (
            "(kicad_symbol_lib (version 20241229) (generator kicad_scene)\n"
            + "\n".join(body for _name, body in symbols)
            + "\n)\n"
        )
        try:
            path.write_text(content, encoding="utf-8", newline="\n")
        except OSError as error:
            issues.append(f"could not write symbol library {library}: {error}")
            continue
        paths[library] = str(path)
    table_path = project_dir / "sym-lib-table"
    if paths:
        entries = [
            (library, (
                f'  (lib (name "{library}") (type "KiCad") '
                f'(uri "${{KIPRJMOD}}/{Path(path).relative_to(project_dir).as_posix()}") (options "") '
                f'(descr "kicad-scene exported symbols"))'
            ))
            for library, path in sorted(paths.items())
        ]
        if table_path.is_file():
            table_text = table_path.read_text(encoding="utf-8")
            existing = set(re.findall(r'\(lib\s+\(name\s+"([^"]+)"', table_text))
            missing = [entry for library, entry in entries if library not in existing]
            if missing:
                position = table_text.rfind(")")
                table_text = (
                    table_text[:position] + "\n".join(missing) + "\n" + table_text[position:]
                )
                table_path.write_text(table_text, encoding="utf-8", newline="\n")
        else:
            table_path.write_text(
                "(sym_lib_table\n" + "\n".join(entry for _library, entry in entries) + "\n)\n",
                encoding="utf-8", newline="\n",
            )
    return paths, issues


def _safe_component(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", value).strip(" .")
    return value or "footprint"


def project_rules(resolver) -> dict:
    """Flatten resolved constraints into KiCad project-rule keys.

    KiCad project rules cannot express object-pair conditions. Store the
    least restrictive applicable value for those kinds; standalone DRC keeps
    the conditional resolution and remains authoritative.
    """
    result = {}
    for kind, key in (
        ("clearance", "min_clearance"), ("track_width", "min_track_width"),
        ("via_diameter", "min_via_diameter"), ("via_drill", "min_via_drill"),
        ("via_ring", "min_via_annular_width"),
        ("pth_drill", "min_through_hole_diameter"),
        ("pth_ring", "min_through_hole_annular_width"),
        ("hole_clearance", "min_hole_clearance"),
        ("hole_to_hole", "min_hole_to_hole"),
        ("edge_clearance", "min_copper_edge_clearance"),
    ):
        conditional = any(rule.get("kind") == kind and rule.get("condition")
                          for rule in resolver.rules)
        if conditional:
            values = [float(rule["min"]) for rule in resolver.rules
                      if rule.get("kind") == kind
                      and isinstance(rule.get("min"), (int, float))]
            if values:
                result[key] = min(values)
            continue
        effective = resolver.minimum(kind)
        if effective is not None:
            result[key] = effective.value
        if kind == "pth_drill":
            via = resolver.minimum("via_drill")
            if via is not None:
                result[key] = min(result[key], via.value)
    return result


def stackup_setup(stackup, layers, copper_finish=None):
    """Serialize a normalized manufacturer stackup without inventing dielectric data.

    The current JLCPCB dataset has 1 oz finished outer copper, 0.5 oz inner
    copper and a nominal coating allowance. Explicit copper_mm/mask_mm can
    override those dataset conventions in a future catalog.
    """
    if stackup.get("layers") != len(layers) or len(layers) < 2:
        raise ValueError("stackup layer count does not match board")
    if list(layers) != ["F.Cu", *[f"In{i}.Cu" for i in range(1,len(layers)-1)], "B.Cu"]:
        raise ValueError("stackup requires ordered native copper layer names")
    gaps, weights = stackup.get("gaps", []), stackup.get("copper_oz", [])
    if len(gaps) != len(layers)-1 or len(weights) != len(layers):
        raise ValueError("stackup gap or copper count mismatch")
    copper = stackup.get("copper_mm")
    if copper is None:
        if any(w not in (0.5, 1) for w in weights):
            raise ValueError("explicit copper_mm required for this copper weight")
        copper = [0.035 if w == 1 else 0.0152 for w in weights]
    if len(copper) != len(layers):
        raise ValueError("invalid copper thickness count")

    def positive(value):
        if type(value) not in (int,float) or not math.isfinite(value) or value <= 0:
            raise ValueError("invalid physical stackup dimension")
        return value

    mask = positive(stackup.get("mask_mm", 0.03048))
    total = 2*mask
    lines = ['    (stackup',
             '      (layer "F.SilkS" (type "Top Silk Screen"))',
             '      (layer "F.Paste" (type "Top Solder Paste"))',
             f'      (layer "F.Mask" (type "Top Solder Mask") (thickness {_num(mask)}))']
    for index, (layer, thickness) in enumerate(zip(layers,copper)):
        total += positive(thickness)
        lines.append(f'      (layer "{layer}" (type "copper") (thickness {_num(thickness)}))')
        if index == len(gaps):
            continue
        gap = gaps[index]
        if not gap or any(p.get("kind") not in ("core","prepreg") for p in gap):
            raise ValueError("unsupported or empty dielectric gap")
        if len({p["kind"] for p in gap}) != 1:
            raise ValueError("mixed core/prepreg within a gap requires explicit native representation")
        lines.append(f'      (layer "dielectric {index+1}" (type "{gap[0]["kind"]}")')
        for ply_index, ply in enumerate(gap):
            if ply_index:
                lines.append("        addsublayer")
            thickness = positive(ply["thickness"])
            total += thickness
            if not ply.get("material"):
                raise ValueError("missing dielectric material")
            record = f'        (thickness {_num(thickness)}) (material {_quote(ply["material"])})'
            if ply.get("er") is not None:
                record += f' (epsilon_r {_num(positive(ply["er"]))})'
            if ply.get("df") is not None:
                loss = ply["df"]
                if type(loss) not in (int,float) or not math.isfinite(loss) or loss < 0:
                    raise ValueError("invalid dielectric loss tangent")
                record += f' (loss_tangent {_num(loss)})'
            lines.append(record)
        lines.append("      )")
    lines += [f'      (layer "B.Mask" (type "Bottom Solder Mask") (thickness {_num(mask)}))',
              '      (layer "B.Paste" (type "Bottom Solder Paste"))',
              '      (layer "B.SilkS" (type "Bottom Silk Screen"))',
              f'      (copper_finish {_quote(copper_finish or "None")})',
              '      (dielectric_constraints no)', '    )']
    expected = stackup.get("calculated_total_mm")
    if expected is not None and abs(total-positive(expected)) > 0.02:
        raise ValueError("stackup physical sum differs from dataset calculated thickness")
    return "\n".join(lines), round(total,6)


def apply_native_net_names(data, netlist_path):
    """Translate authored names using KiCad's schematic pin partitions."""
    native = {}
    for net in sexpr.child_all(sexpr.child(sexpr.parse_file(netlist_path), "nets"), "net"):
        name = sexpr.value(net, "name")
        for node in sexpr.child_all(net, "node"):
            key = (sexpr.value(node, "ref"), sexpr.value(node, "pin"))
            if key in native:
                raise ValueError(f"duplicate schematic pin {key}")
            native[key] = (name, "no_connect" in str(sexpr.value(node, "pintype", "")))
    aliases = {}
    reverse = {}
    isolated = set()
    for pad in data.get("pads", []):
        if not pad.get("pin"):
            continue
        key = (pad["part"], str(pad["pin"]))
        original = pad.get("net")
        expected = native.get(key)
        if expected is None and original is None:
            continue
        if expected is None:
            raise ValueError(f"no native schematic net for {key}")
        name, no_connect = expected
        if original is None and no_connect:
            isolated.add(name)
        elif (not original or no_connect or aliases.setdefault(original, name) != name
              or reverse.setdefault(name, original) != original):
            raise ValueError(f"native schematic net partition disagrees at {key}")
        pad["net"] = name
    for family in ("tracks", "vias", "regions"):
        for item in data.get(family, []):
            item["net"] = aliases.get(item.get("net"), item.get("net"))
    names = [aliases.get(net, net) for net in data["nets"]]
    if len(set(names)) != len(names) or set(names) & isolated:
        raise ValueError("native schematic net names collide with authored nets")
    data["nets"] = names + sorted(isolated)
    return aliases


def place_silkscreen_references(path, parts, outline, *, front_body_boxes=()):
    """Fit visible reference fields around native pads and footprint artwork."""
    scene = pcb.load(path)
    if scene.errors:
        raise ValueError("cannot place reference fields on an unreadable PCB")
    items = scene.items
    references = {item.ref: item for item in items if item.kind == "text"
                  and item.meta.get("field") == "Reference"
                  and item.layer in rules._SILK_LAYERS and not item.hidden}
    obstacles = rules.Grid([item for item in items
                      if item.kind in {"silk", "pad"} or
                      (item.kind == "text" and item.layer in rules._SILK_LAYERS
                       and not item.hidden and item.meta.get("field") != "Reference")])
    board_box = Box(*outline["bounds"])
    offsets = [(x / 4, y / 4) for x in range(-28, 29) for y in range(-28, 29)]
    offsets.sort(key=lambda p: (p[0] ** 2 + p[1] ** 2, abs(p[1]), p))
    placements = {}
    for part in parts:
        ref = part["id"]
        if ref not in references:
            continue
        field = references[ref]
        preferred = part.get("reference_at", field.box.center)
        width = max(field.size * (len(ref) + 0.5), field.box.width)
        height = max(field.size * 1.3, field.box.height)
        for dx, dy in offsets:
            x, y = preferred[0] + dx, preferred[1] + dy
            label = Box(x - width / 2, y - height / 2, x + width / 2, y + height / 2)
            clearance = label.expand(0.2)
            if not all(board_box.x0 <= px <= board_box.x1 and
                       board_box.y0 <= py <= board_box.y1
                       for px, py in ((clearance.x0, clearance.y0), (clearance.x1, clearance.y1))):
                continue
            if any(layer == field.layer and label.intersects(other, 0.2)
                   for _, layer, other in placements.values()):
                continue
            if field.layer == "F.SilkS" and any(
                label.intersects(body, 0.1) for body in front_body_boxes
            ):
                continue
            if any(
                (item.kind == "pad" and rules._same_side_pad(field, item)
                 and clearance.intersects(item.box))
                or (item.layer == field.layer and rules._distance_box_item(clearance, item) <= 0)
                for item in obstacles.query(clearance, 0)
            ):
                continue
            origin = part["origin"]
            local = rotate((x - origin[0], y - origin[1]), part["angle"])
            placements[ref] = (local, field.layer, label)
            break
        else:
            raise ValueError(f"no clear silkscreen position for {ref}")
    text = path.read_text(encoding="utf-8")
    for start, end, footprint in reversed(list(_node_spans(text, "footprint"))):
        for left, right, prop in _node_spans(footprint, "property"):
            node = sexpr.parse(prop)
            if node[1] != "Reference" or node[2] not in placements:
                continue
            local, _, _ = placements[node[2]]
            replacement = f"(at {_num(local[0])} {_num(local[1])} 0)"
            at_start, at_end, _ = next(_node_spans(prop, "at"))
            updated = prop[:at_start] + replacement + prop[at_end:]
            text = text[:start + left] + updated + text[start + right:]
            break
    path.write_text(text, encoding="utf-8", newline="\n")



def _export_project_data(source, data, schematic, output, project_rules, aliases):
    """Retain source project policy rather than synthesize a Default-only table.

    A portable routing context takes precedence for rule inputs. The source
    schematic project supplies non-routing settings (drawing, sheet metadata,
    text variables). Remap exact assignments if the PCB nets were translated
    by physical pin partition; refuse ambiguous pattern changes.
    """
    from .constraints import ConstraintResolver

    context = data.get("project_context")
    metadata = {}
    candidates = [source.with_suffix(".kicad_pro")]
    if schematic is not None:
        candidates.append(schematic.with_suffix(".kicad_pro"))
    for path in dict.fromkeys(candidates):
        if path.is_file():
            value = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(value, dict):
                raise ValueError(f"invalid source project: {path}")
            # Schematic metadata comes from the source project, not stale output.
            metadata.update(value)
    result = copy.deepcopy(metadata)
    captured = (context or {}).get("project", {})
    if captured:
        existing_settings = result.get("net_settings", {})
        captured_settings = captured.get("net_settings", {})
        for key in ("classes", "netclass_patterns"):
            if (existing_settings.get(key) and captured_settings.get(key)
                    and existing_settings[key] != captured_settings[key]):
                raise ValueError("source project and routed constraint context disagree: " + key)
        if captured_settings:
            result["net_settings"] = copy.deepcopy(captured_settings)
        if captured.get("board"):
            result.setdefault("board", {}).setdefault("design_settings", {}).update(
                copy.deepcopy(captured["board"].get("design_settings", {})))
    rules = data.get("rules", {})
    settings = result.setdefault("board", {}).setdefault("design_settings", {})
    merged = {"min_clearance": rules.get("clearance_mm", 0.2),
              "min_track_width": rules.get("track_width_mm", 0.2),
              "min_through_hole_diameter": rules.get("min_through_hole_diameter", 0.2),
              "min_hole_clearance": rules.get("hole_clearance_mm", 0.2),
              "min_copper_edge_clearance": rules.get("edge_clearance_mm", 0.2)}
    merged.update(settings.get("rules", {}))
    merged.update(project_rules or {})
    settings["rules"] = merged
    result.setdefault("meta", {}).update(filename=output.with_suffix(".kicad_pro").name)
    result["meta"].setdefault("version", 3)
    net_settings = result.setdefault("net_settings", {})
    if not isinstance(net_settings, dict):
        raise ValueError("invalid source net settings")
    if not net_settings.get("classes"):
        net_settings["classes"] = [{"name": "Default", "clearance": rules.get("clearance_mm", 0.2),
                                    "track_width": rules.get("track_width_mm", 0.2),
                                    "via_diameter": 0.6, "via_drill": 0.3,
                                    "wire_width": 6, "bus_width": 12}]
    net_settings.setdefault("meta", {"version": 5})
    # Context assignments use the input board names. Schematic sidecar
    # assignments, absent a context, already use native names and need not
    # be translated. Only translate exact names, never rewrite glob patterns.
    if aliases and captured.get("net_settings"):
        original = copy.deepcopy(context)
        previous = ConstraintResolver(board_rules=original["board_rules"], project_context=original)
        assignments = net_settings.get("netclass_assignments", {})
        if not isinstance(assignments, dict):
            raise ValueError("invalid net-class assignments in portable context")
        remapped = {}
        for net, values in assignments.items():
            new = aliases.get(net, net)
            if new in remapped and remapped[new] != values:
                raise ValueError("net-class assignment collision after native naming")
            remapped[new] = values
        net_settings["netclass_assignments"] = remapped
        # Compare effective membership for every renamed net. Preserve a
        # pattern-derived membership using a native exact assignment if the
        # new name no longer matches; reject newly acquired classes.
        for old, new in aliases.items():
            test = copy.deepcopy(context)
            test["project"]["net_settings"] = copy.deepcopy(net_settings)
            current = ConstraintResolver(board_rules=test["board_rules"], project_context=test)
            expected = set(previous.netclass_members(old))
            actual = set(current.netclass_members(new))
            if actual - expected:
                raise ValueError(f"native naming changes net-class policy for {old}: {sorted(actual-expected)}")
            if expected - actual:
                names = remapped.get(new, [])
                names = [names] if isinstance(names, str) else names
                remapped[new] = sorted(set(names) | (expected-actual))
    drawing = result.setdefault("schematic", {}).setdefault("drawing", {})
    for key, value in (("default_wire_thickness", 6), ("default_bus_thickness", 12),
                       ("default_junction_size", 40)):
        drawing.setdefault(key, value)
    if schematic is not None:
        for sheet in result["schematic"].get("top_level_sheets", []):
            if sheet.get("filename") == schematic.name:
                sheet["filename"] = output.with_suffix(".kicad_sch").name
    result.setdefault("sheets", [])
    return result


def _verify_native_geometry(data, text):
    """Fail closed before publication for exact native-derived inventories.

    Compare actual serialized pad and courtyard geometry, not merely pin names.
    Native IDs are regenerated, so match pads by physical owner, pin and pose.
    """
    from .routing.geometry import shape
    from .routing.native_input import _courtyard

    tolerance = .002  # accommodates bounded native polygon tessellation
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "candidate.kicad_pcb"
        path.write_text(text, encoding="utf-8")
        native = pcb_model.load(path)
        expected = pcb_model._from_pcb_geometry(data, path)
        root = sexpr.parse_file(path)
    def same_geometry(a, b):
        return (a is None and b is None) or (a is not None and b is not None
                                             and a.hausdorff_distance(b) <= tolerance)
    if len(native.parts) != len(data["parts"]) or len(native.pads) != len(expected.pads):
        raise ValueError("native geometry parity: footprint or pad count differs")
    parts = {p["id"]: p for p in native.parts}
    nodes = {pcb._property(node, "Reference"): node for node in sexpr.child_all(root, "footprint")}
    for p in data["parts"]:
        ref = p["id"]
        q = parts.get(ref)
        if (q is None or p.get("layer", "F.Cu") != q["layer"]
                or math.dist(p["origin"], q["at"]) > 1e-5
                or abs((p.get("angle", 0) + q["angle"] + 180) % 360 - 180) > 1e-5
                or not same_geometry(shape(p["envelope"]), shape(_courtyard(nodes[ref], q)))):
            raise ValueError(f"native geometry parity: footprint pose or courtyard differs: {ref}")
    remaining = list(native.pads)
    for p in expected.pads:
        matches = [q for q in remaining if (p.part, p.number, p.net, p.layers, p.plated) ==
                   (q.part, q.number, q.net, q.layers, q.plated)
                   and math.dist(p.at, q.at) <= 1e-5
                   and abs(p.drill_mm-q.drill_mm) <= 1e-5
                   and same_geometry(p.geometry, q.geometry)
                   and same_geometry(p.drill_geometry, q.drill_geometry)]
        if not matches:
            raise ValueError(f"native geometry parity: pad copper, drill, layer or net differs: {p.id}")
        remaining.remove(matches[0])
    if not same_geometry(expected.outline, native.outline):
        raise ValueError("native geometry parity: board outline differs")
    if len(native.tracks) != len(expected.tracks) or len(native.vias) != len(expected.vias):
        raise ValueError("native geometry parity: track or via count differs")
    native_tracks = {t.id: t for t in native.tracks}
    for t in expected.tracks:
        other = native_tracks.get(_uuid(t.id))
        if (other is None or (t.net,t.layer,t.arc) != (other.net,other.layer,other.arc)
                or abs(t.width-other.width) > 1e-5 or not same_geometry(t.geometry,other.geometry)):
            raise ValueError(f"native geometry parity: track differs: {t.id}")
    native_vias = {v.id: v for v in native.vias}
    for v in expected.vias:
        other = native_vias.get(_uuid(v.id))
        if (other is None or (v.net,v.layers) != (other.net,other.layers)
                or abs(v.diameter-other.diameter) > 1e-5 or abs(v.drill-other.drill) > 1e-5
                or not same_geometry(v.geometry,other.geometry) or not same_geometry(v.drill_geometry,other.drill_geometry)):
            raise ValueError(f"native geometry parity: via differs: {v.id}")
    native_zones = {z.id: z for z in native.zones}
    for entry in data.get("pour_exclusions", []):
        rule = native_zones.get(_uuid(entry["id"]))
        if (rule is None or set(rule.layers) != set(entry["layers"])
                or rule.name != entry.get("name", "")
                or rule.keepout.get("copperpour") != "not_allowed"
                or any(value != "allowed" for kind, value in rule.keepout.items() if kind != "copperpour")
                or not same_geometry(rule.outline, shape(entry["shape"]))):
            raise ValueError(f'native geometry parity: pour exclusion differs: {entry["id"]}')
    return {"status": "passed", "pads": len(expected.pads), "courtyards": len(parts),
            "tracks":len(expected.tracks),"vias":len(expected.vias),"geometry_tolerance_mm": tolerance}


def write_native(source, board: pcb_model.Board, output, *, schematic=None,
                 project=None, title="kicad-scene export",
                 project_rules=None, allow_missing_footprints=False,
                 stackup=None, copper_finish=None, rules_file=None,
                 native_netlist=None, place_references=False) -> dict:
    source = Path(source)
    output = Path(output)
    schematic = Path(schematic) if schematic is not None else None
    project = Path(project) if project is not None else None
    data = json.loads(source.read_text(encoding="utf-8"))
    aliases = apply_native_net_names(data, native_netlist) if native_netlist is not None else {}
    nets = [str(net) for net in data.get("nets", [])]
    net_ids = {net: index + 1 for index, net in enumerate(nets)}
    layers = [str(layer) for layer in data.get("layers", board.copper_layers)]
    if project is not None and (project.parent.resolve() != output.parent.resolve()
                                or project.stem != output.stem):
        raise ValueError("project and board must share directory and basename")
    sheets = schematic_tree(schematic, output.with_suffix(".kicad_sch")) if schematic else {}
    if rules_file is None and project is not None and (data.get("project_context") or {}).get("custom_rules"):
        candidates = [source.with_suffix(".kicad_dru")]
        if schematic is not None:
            candidates.append(schematic.with_suffix(".kicad_dru"))
        rules_file = next((path for path in candidates if path.is_file()), None)
        if rules_file is None:
            raise ValueError("portable custom rules require the original .kicad_dru for native delivery")
    project_data = (_export_project_data(source, data, schematic, output, project_rules, aliases)
                    if project is not None else None)
    if rules_file is not None:
        rules_file = Path(rules_file)
        if rules_file.suffix.lower() != ".kicad_dru" or not rules_file.is_file():
            raise ValueError("rules_file must be an existing .kicad_dru")
    setup = '  (setup (pad_to_mask_clearance 0))'
    thickness = data.get("thickness_mm", 1.6) or 1.6
    if stackup is not None:
        stack_text, thickness = stackup_setup(stackup, layers, copper_finish)
        setup = '  (setup\n' + stack_text + '\n    (pad_to_mask_clearance 0))'
    layer_lines = []
    for layer in layers:
        number, kind = LAYER_ORDER.get(layer, (len(layer_lines) + 1, "signal"))
        layer_lines.append(f'    ({number} "{layer}" {kind})')
    layer_lines.append('    (44 "Edge.Cuts" user)')
    layer_lines.append('    (49 "F.Fab" user)')
    layer_lines.append('    (37 "F.SilkS" user)')
    if stackup is not None:
        layer_lines.extend(['    (34 "B.Paste" user)', '    (35 "F.Paste" user)',
                            '    (36 "B.SilkS" user)', '    (38 "B.Mask" user)',
                            '    (39 "F.Mask" user)'])
    net_lines = ['  (net 0 "")'] + [f'  (net {net_ids[net]} {_quote(net)})' for net in nets]

    pad_by_part = {}
    for pad in data.get("pads", []):
        pad_by_part.setdefault(str(pad.get("part", "")), []).append(pad)
    project_dir = (project.parent if project is not None else output.parent)
    project_stem = project.stem if project is not None else output.stem
    library_dirs: dict[str, Path] = {}
    library_files: dict[tuple[str, str], str] = {}
    used_ids: dict[str, str] = {}
    footprints = []
    missing_footprints = []
    footprint_inventory = []
    for part in data.get("parts", []):
        ref = str(part.get("id", part.get("reference", "")))
        origin = part.get("origin", [0, 0])
        angle = float(part.get("angle", 0.0))
        if part.get("footprint_native"):
            identifier = str(part.get("footprint") or "project:footprint")
            library, name = identifier.split(":", 1) if ":" in identifier else ("project", identifier)
            safe_library = _safe_component(library)
            safe_name = _safe_component(name)
            library_id = f"{safe_library}:{safe_name}"
            if library_id in used_ids and used_ids[library_id] != identifier:
                index = 2
                while f"{library_id}_{index}" in used_ids:
                    index += 1
                library_id = f"{library_id}_{index}"
                safe_name = library_id.split(":", 1)[1]
            used_ids[library_id] = identifier
            library_dirs.setdefault(
                safe_library,
                project_dir / "libraries" / "footprints" / f"{safe_library}.pretty")
            footprints.append("  " + _instantiate_footprint(
                part, pad_by_part.get(ref, []), net_ids, library_id
            ))
            key = (safe_library, safe_name)
            if key not in library_files:
                library_files[key] = _library_definition(
                    str(part["footprint_native"]), safe_name
                )
            footprint_inventory.append({
                "reference": ref,
                "footprint": part.get("footprint"),
                "library_id": library_id,
                "normalized_id": library_id != identifier,
                "sha256": part.get("footprint_sha256"),
                "source": part.get("footprint_source"),
                "catalog_id": part.get("catalog_id"),
            })
            continue
        missing_footprints.append(ref)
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
        net_text = f' (net {_quote(net)})' if net in net_ids else ""
        tracks.append(
            f'  ({"arc" if "mid" in track else "segment"} (start {_num(track["a"][0])} {_num(track["a"][1])}) '
            + (f'(mid {_num(track["mid"][0])} {_num(track["mid"][1])}) ' if "mid" in track else "")
            + f'(end {_num(track["b"][0])} {_num(track["b"][1])}) '
            f'(width {_num(track["width_mm"])}) (layer "{track["layer"]}"){net_text} '
            f'(uuid "{_uuid(str(track.get("id", "track")))}"))'
        )
    vias = []
    for via in data.get("vias", []):
        net = via.get("net")
        net_text = f' (net {_quote(net)})' if net in net_ids else ""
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
        net_text = f' (net {_quote(net)})' if net in net_ids else " (net 0)"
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
    for entry in data.get("pour_exclusions", []):
        shape = _shape_polygon(entry["shape"])
        if shape is None or shape.interiors or not shape.is_valid:
            raise ValueError("unrepresentable pour-only rule area")
        layers = entry["layers"]
        layer_text = (f'(layer {_quote(layers[0])})' if len(layers) == 1 else
                      '(layers ' + ' '.join(_quote(layer) for layer in layers) + ')')
        zones.append(
            f'  (zone (net 0) {layer_text} (uuid "{_uuid(entry["id"])}") (hatch edge 0.5)\n'
            f'    (name {_quote(entry.get("name", ""))})\n'
            '    (keepout (tracks allowed) (vias allowed) (pads allowed) '
            '(copperpour not_allowed) (footprints allowed))\n'
            f'    (polygon (pts {_points(list(shape.exterior.coords)[:-1])}))\n  )'
        )
    legends = []
    for index, legend in enumerate(data.get("silkscreen", [])):
        x, y = legend["at"]
        size = float(legend.get("size_mm", 1))
        stroke_thickness = float(legend.get("thickness_mm", 0.15))
        if not (math.isfinite(size) and math.isfinite(stroke_thickness)
                and 0 < stroke_thickness <= size):
            raise ValueError("invalid silkscreen legend dimensions")
        legends.append(
            f'  (gr_text {_quote(legend["text"])} (at {_num(x)} {_num(y)} 0) '
            f'(layer "F.SilkS") (uuid "{_uuid("legend:" + str(index))}") '
            f'(effects (font (size {_num(size)} {_num(size)}) '
            f'(thickness {_num(stroke_thickness)}))))'
        )
    text = "\n".join([
        '(kicad_pcb (version 20240108) (generator kicad_scene)',
        f'  (general (thickness {_num(thickness)}))',
        '  (paper "A4")',
        f'  (title_block (title {_quote(title)}) (rev "kicad-scene"))',
        '  (layers',
        *layer_lines,
        '  )',
        *net_lines,
        setup,
        _outline(board),
        *footprints,
        *legends,
        *tracks,
        *vias,
        *zones,
        '  (embedded_fonts no)',
        ')',
        '',
    ])
    if missing_footprints and not allow_missing_footprints:
        raise ValueError(
            "missing native footprint definitions for: "
            + ", ".join(sorted(set(missing_footprints)))
            + " (pass allow_missing_footprints=True only for a diagnostic "
              "pad-only export)"
        )
    geometry_parity = _verify_native_geometry(data, text) if (data.get("native_source") or data.get("authoring_geometry") == "native-footprint-projection/1") and not missing_footprints else None
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(text, encoding="utf-8", newline="\n")
    if place_references:
        place_silkscreen_references(output, data["parts"], data["outline"])
    table_path = None
    if library_files:
        for (library, _name), native in library_files.items():
            directory = library_dirs[library]
            directory.mkdir(parents=True, exist_ok=True)
            (directory / f"{_name}.kicad_mod").write_text(
                native if native.endswith("\n") else native + "\n",
                encoding="utf-8", newline="\n",
            )
        table_path = project_dir / "fp-lib-table"
        entries = [
            (library, (
                f'  (lib (name "{library}") (type "KiCad") '
                f'(uri "${{KIPRJMOD}}/{directory.relative_to(project_dir).as_posix()}") '
                f'(options "") (descr "kicad-scene exported footprints"))'
            ))
            for library, directory in sorted(library_dirs.items())
        ]
        if table_path.is_file():
            table_text = table_path.read_text(encoding="utf-8")
            existing = set(re.findall(r'\(lib\s+\(name\s+"([^"]+)"', table_text))
            missing = [entry for library, entry in entries if library not in existing]
            if missing:
                position = table_text.rfind(")")
                table_text = (
                    table_text[:position] + "\n".join(missing) + "\n" + table_text[position:]
                )
                table_path.write_text(table_text, encoding="utf-8", newline="\n")
        else:
            table_path.write_text(
                "(fp_lib_table\n" + "\n".join(entry for _library, entry in entries) + "\n)\n",
                encoding="utf-8", newline="\n",
            )
    symbol_libraries = {}
    symbol_issues = []
    if sheets:
        symbol_libraries, symbol_issues = _export_symbol_libraries(
            sheets.keys(), project_dir, project_stem
        )
        for original, destination in sheets.items():
            destination.parent.mkdir(parents=True, exist_ok=True)
            if original != destination:
                shutil.copyfile(original, destination)
    rule_output = None
    if rules_file is not None:
        rule_output = output.with_suffix(".kicad_dru")
        if rules_file.resolve() != rule_output.resolve():
            shutil.copyfile(rules_file, rule_output)
    if project is not None:
        project.write_text(json.dumps(project_data, indent=2) + "\n", encoding="utf-8")
    return {
        "schema": SCHEMA,
        "native_placement_geometry_parity": geometry_parity,
        "output": str(output),
        "footprints": len(footprints),
        "pads": sum(len(items) for items in pad_by_part.values()),
        "tracks": len(tracks),
        "vias": len(vias),
        "zones": len(zones),
        "layers": layers,
        "project_libraries": {
            library: str(directory) for library, directory in sorted(library_dirs.items())
        },
        "project_library": str(next(iter(library_dirs.values()))) if library_dirs else None,
        "fp_lib_table": str(table_path) if table_path is not None else None,
        "missing_footprints": sorted(set(missing_footprints)),
        "footprint_inventory": footprint_inventory,
        "symbol_libraries": symbol_libraries,
        "symbol_issues": symbol_issues,
        "schematic_files": [str(path) for path in sheets.values()],
        "custom_rules": str(rule_output) if rule_output is not None else None,
        "stackup": stackup.get("id") if stackup else None,
        "physical_thickness_mm": thickness,
        "nominal_thickness_mm": stackup.get("nominal_mm") if stackup else None,
    }
