"""Deterministic KiCad schematic/project generation from stock symbols.

Policy: use a KiCad library symbol whenever one exists.  The selected symbol
is embedded in the schematic with its original pin names, numbers, electrical
types and 100 mil geometry.  Symbols are never redrawn as anonymous blocks.
Footprints follow the same rule and use millimetre library geometry directly.

Only the standard library is used, so this module runs with the system Python.
Boards are generated separately with KiCad's bundled ``pcbnew``.
"""

from __future__ import annotations

import json
import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from kicad_stock import StockSymbol, load_symbol

FONT = 0.8
LABEL_FONT = 0.8


def uid(project: str, key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"kicad-scene/{project}/{key}"))


def f(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text not in ("", "-0") else "0"


def esc(text: str) -> str:
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


_NUMBER = re.compile(r"^[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?$")
_UNQUOTED = {
    "yes", "no", "true", "false", "none", "default", "background", "outline",
    "passive", "input", "output", "bidirectional", "tri_state", "power_in",
    "power_out", "open_collector", "open_emitter", "unconnected", "unspecified",
    "line", "inverted", "clock", "non_logic", "left", "right", "top", "bottom",
    "both", "through_hole", "smd", "mounting", "hide", "show", "always", "never",
}
_QUOTE_VALUE_TAGS = {
    "symbol", "property", "number", "name", "lib_id", "uuid", "project", "path",
    "reference", "value", "title", "date", "rev", "comment", "text", "label",
    "paper", "layer", "generator", "pinfunction", "pintype", "footprint",
    "datasheet", "description", "keywords", "fp_filters", "net", "net_name",
}


def _atom(value: str, tag: bool = False, quote: bool = False) -> str:
    if value == "":
        return '""'
    if tag or (not quote and (_NUMBER.match(value) or value in _UNQUOTED)):
        return value
    return f'"{esc(value)}"'


def _dump(node, level: int = 0, parent_tag: str | None = None) -> str:
    """Deterministic s-expression output for a parsed KiCad node.

    Structural tags and KiCad enum atoms stay bare; names, values, layers and
    UUIDs are quoted like native KiCad output.  Numeric fields stay numeric,
    except inside string-valued tags such as pin numbers and property values.
    """
    if not isinstance(node, list):
        return _atom(str(node), quote=(parent_tag in _QUOTE_VALUE_TAGS))
    tag = str(node[0])
    quote = tag in _QUOTE_VALUE_TAGS
    simple = all(not isinstance(item, list) for item in node)
    if simple:
        return "(" + " ".join(
            _atom(str(item), tag=(index == 0), quote=(quote and index > 0))
            for index, item in enumerate(node)
        ) + ")"
    pad = "  " * level
    inner = "  " * (level + 1)
    lines = ["(" + _atom(tag, tag=True)]
    index = 1
    # Keep simple leading fields on the opening line, e.g. (symbol "Device:R".
    while index < len(node) and not isinstance(node[index], list):
        lines[0] += " " + _atom(str(node[index]), quote=quote)
        index += 1
    for item in node[index:]:
        if isinstance(item, list):
            lines.append(inner + _dump(item, level + 1, tag))
        else:
            lines.append(inner + _atom(str(item), quote=quote))
    lines.append(pad + ")")
    return "\n".join(lines)


@dataclass(frozen=True)
class Part:
    ref: str
    value: str
    footprint: str
    lib_id: str
    pins: dict[str, str | None]
    at: tuple[float, float] = (0.0, 0.0)
    rotation: float = 0.0
    description: str = ""


def _instance(project: str, part: Part, symbol: StockSymbol, x: float, y: float) -> str:
    if abs(part.rotation) > 1e-9:
        raise ValueError("stock-symbol placement currently supports rotation 0 only")
    lines = [
        f'  (symbol (lib_id "{part.lib_id}") (at {f(x)} {f(y)} 0) (unit 1) (body_style 1)',
        "    (exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) (dnp no)",
        f'    (uuid "{uid(project, f"part/{part.ref}")}")',
    ]
    x0, y0, x1, y1 = symbol.bounds
    lines.append(f'    (property "Reference" "{esc(part.ref)}" (at {f(x)} {f(y - y1 - 2.0)} 0) '
                 f'(show_name no) (do_not_autoplace no) (effects (font (size 0.9 0.9))))')
    lines.append(f'    (property "Value" "{esc(part.value)}" (at {f(x)} {f(y - y0 + 2.0)} 0) '
                 f'(show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 0.9 0.9))))')
    lines.append(f'    (property "Footprint" "{esc(part.footprint)}" (at {f(x)} {f(y)} 0) '
                 f'(show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 0.9 0.9))))')
    lines.append(f'    (property "Datasheet" "~" (at {f(x)} {f(y)} 0) '
                 f'(show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 0.9 0.9))))')
    lines.append(f'    (property "Description" "{esc(part.description)}" (at {f(x)} {f(y)} 0) '
                 f'(show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 0.9 0.9))))')
    for pin in symbol.pins:
        lines.append(f'    (pin "{esc(pin.number)}" (uuid "{uid(project, f"pin/{part.ref}/{pin.number}")}"))')
    lines.append(f'    (instances (project "{project}" (path "/{uid(project, "root")}" '
                 f'(reference "{part.ref}") (unit 1))))')
    lines.append("  )")
    return "\n".join(lines)


def _wire(project: str, x1: float, y1: float, x2: float, y2: float) -> str:
    return (
        f'  (wire (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y2)})) '
        f'(stroke (width 0) (type default)) '
        f'(uuid "{uid(project, f"wire/{x1:.3f}/{y1:.3f}/{x2:.3f}/{y2:.3f}")}"))'
    )


def _label(project: str, text: str, x: float, y: float, justify: str) -> str:
    return (
        f'  (label "{esc(text)}" (at {f(x)} {f(y)} 0) '
        f'(effects (font (size {LABEL_FONT} {LABEL_FONT})) (justify {justify})) '
        f'(uuid "{uid(project, f"label/{text}/{x:.3f}/{y:.3f}")}"))'
    )


def _pin_side(angle: int) -> str:
    # A pin's angle is the direction in which it extends from its connection
    # point.  The wire leaves opposite that direction.
    return {0: "left", 180: "right", 90: "bottom", 270: "top"}.get(angle, "left")


def write_schematic(path: Path, project: str, title: str, parts: list[Part], description: str = "") -> None:
    symbols: dict[str, StockSymbol] = {}
    for part in parts:
        symbols.setdefault(part.lib_id, load_symbol(part.lib_id))
    rows = (len(parts) + 3) // 4
    lines = [
        '(kicad_sch (version 20260306) (generator "eeschema") (generator_version "10.0")',
        f'  (uuid "{uid(project, "root")}") (paper "A2")',
        f'  (title_block (title "{esc(title)}") (date "2026-12-02") (rev "1.0") '
        f'(comment 1 "{esc(description)}"))',
        "  (lib_symbols",
    ]
    for lib_id in sorted(symbols):
        lines.append(_dump(symbols[lib_id].node, 2))
    lines.append("  )")
    lines.append(f'  (text "{esc(title)}" (exclude_from_sim no) (at 30 20 0) '
                 f'(effects (font (size 2.0 2.0)) (justify left)) (uuid "{uid(project, "title")}"))')
    if description:
        lines.append(f'  (text "{esc(description)}" (exclude_from_sim no) (at 30 25 0) '
                     f'(effects (font (size 1.2 1.2)) (justify left)) (uuid "{uid(project, "desc")}"))')

    for index, part in enumerate(parts):
        column = index % 4
        row = index // 4
        x = 50.8 + column * 127.0
        y = 50.8 + row * 95.25
        symbol = symbols[part.lib_id]
        lines.append(_instance(project, part, symbol, x, y))
        for pin in symbol.pins:
            gx, gy = x + pin.x, y - pin.y
            net = part.pins.get(pin.number)
            if not net:
                lines.append(f'  (no_connect (at {f(gx)} {f(gy)}) '
                             f'(uuid "{uid(project, f"nc/{part.ref}/{pin.number}")}"))')
                continue
            side = _pin_side(pin.angle)
            if side == "left":
                ex, ey = gx - 5.08, gy
                lines.append(_wire(project, gx, gy, ex, ey))
                lines.append(_label(project, net, ex, ey, "right bottom"))
            elif side == "right":
                ex, ey = gx + 5.08, gy
                lines.append(_wire(project, gx, gy, ex, ey))
                lines.append(_label(project, net, ex, ey, "left bottom"))
            elif side == "top":
                mx, my = gx, gy - 5.08
                ex, ey = gx + 5.08, my
                lines.append(_wire(project, gx, gy, mx, my))
                lines.append(_wire(project, mx, my, ex, ey))
                lines.append(_label(project, net, ex, ey, "left bottom"))
            else:  # bottom
                mx, my = gx, gy + 5.08
                ex, ey = gx + 5.08, my
                lines.append(_wire(project, gx, gy, mx, my))
                lines.append(_wire(project, mx, my, ex, ey))
                lines.append(_label(project, net, ex, ey, "left bottom"))

    lines.append('  (sheet_instances (path "/" (page "1")))')
    lines.append("  (embedded_fonts no)")
    lines.append(")")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def write_project(path: Path, project: str, board_rules: dict | None = None) -> None:
    rules = {
        "min_clearance": 0.15,
        "min_copper_edge_clearance": 0.3,
        "min_hole_clearance": 0.25,
        "min_hole_to_hole": 0.25,
        "min_through_hole_diameter": 0.2,
        "min_track_width": 0.15,
        "min_via_diameter": 0.45,
        "min_via_drill": 0.2,
        "min_text_height": 0.8,
        "min_text_thickness": 0.08,
    }
    if board_rules:
        rules.update(board_rules)
    data = {
        "meta": {"filename": f"{project}.kicad_pro", "version": 1},
        "schematic": {
            "top_level_sheets": [{"filename": f"{project}.kicad_sch", "name": project, "uuid": uid(project, "root")}],
            "legacy_lib_list": [],
            "legacy_lib_dir": "",
        },
        "board": {"design_settings": {"rules": rules}},
        "net_settings": {
            "classes": [
                {
                    "name": "Default",
                    "clearance": rules["min_clearance"],
                    "track_width": 0.2,
                    "via_diameter": 0.6,
                    "via_drill": 0.3,
                }
            ]
        },
        "text_variables": {},
    }
    path.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8", newline="\n")


def write_tables(directory: Path) -> None:
    # Global KiCad libraries provide the symbols and footprints; the used
    # symbols are embedded in the schematic and the board carries its
    # footprints.  No project-local look-alike library is generated.
    (directory / "sym-lib-table").write_text("(sym_lib_table)\n", encoding="utf-8", newline="\n")
    (directory / "fp-lib-table").write_text("(fp_lib_table)\n", encoding="utf-8", newline="\n")


def write_design(directory: Path, project: str, title: str, parts: list[Part], description: str = "",
                 board_rules: dict | None = None) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for part in parts:
        load_symbol(part.lib_id)  # fail early with a precise missing-library error
    write_schematic(directory / f"{project}.kicad_sch", project, title, parts, description)
    write_project(directory / f"{project}.kicad_pro", project, board_rules)
    write_tables(directory)
