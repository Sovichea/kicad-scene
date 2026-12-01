"""Generate the BRD4270B-inspired schematic from the part/net table.

Run from this directory with the system Python:

    python gen_schematic.py

The output is a label-driven schematic: every pin has a short stub and a local
label.  This keeps connectivity and review text explicit and is easy to
inspect with kicad-scene.
"""

from __future__ import annotations

import json
import math
import uuid
from pathlib import Path

from parts import PARTS, SYMBOLS, Pin, Rect, SymbolDef

HERE = Path(__file__).resolve().parent
PROJECT = "brd4270b"
ROOT_UUID = str(uuid.uuid5(uuid.NAMESPACE_URL, "kicad-scene/brd4270b/root"))
POWER_NETS = {"GND", "VMCU", "+5V"}
PASSIVE_SYMBOLS = {"R", "C", "L", "Crystal2", "Crystal4", "SMF5_0A"}
FONT = 0.8
LABEL_FONT = 0.8


def uid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"kicad-scene/brd4270b/{key}"))


def f(value: float) -> str:
    text = f"{value:.4f}".rstrip("0").rstrip(".")
    return text if text else "0"


def esc(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def symbol_node(defn: SymbolDef, library: bool) -> str:
    name = defn.name if library else f"{PROJECT}:{defn.name}"
    head = f'  (symbol "{name}"'
    if defn.power:
        head += " (power global)"
    head += " (pin_names (offset 0)"
    if defn.pin_names_hidden:
        head += " (hide yes)"
    head += ")"
    if defn.pin_numbers_hidden:
        head += " (pin_numbers (hide yes))"
    head += " (exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) (duplicate_pin_numbers_are_jumpers no)"
    lines = [head]
    reference = defn.prefix
    value = defn.name
    lines.append(f'    (property "Reference" "{reference}" (at 0 0 0) (show_name no) (do_not_autoplace no) (effects (font (size 1.27 1.27))))')
    lines.append(f'    (property "Value" "{esc(value)}" (at 0 0 0) (show_name no) (do_not_autoplace no) (effects (font (size 1.27 1.27))))')
    lines.append('    (property "Footprint" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 1.27 1.27))))')
    lines.append('    (property "Datasheet" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 1.27 1.27))))')
    lines.append('    (property "Description" "" (at 0 0 0) (show_name no) (do_not_autoplace no) (hide yes) (effects (font (size 1.27 1.27))))')
    lines.append(f'    (symbol "{defn.name}_0_1"')
    for rect in defn.rects:
        lines.append(
            f'      (rectangle (start {f(rect.x0)} {f(rect.y0)}) (end {f(rect.x1)} {f(rect.y1)}) '
            f'(stroke (width 0.254) (type default)) (fill (type background)))'
        )
    if defn.power:
        if defn.name == "GND":
            lines.append('      (polyline (pts (xy 0 0) (xy 0 -1.27)) (stroke (width 0.254) (type default)) (fill (type none)))')
            lines.append('      (polyline (pts (xy -1.27 -1.27) (xy 1.27 -1.27)) (stroke (width 0.254) (type default)) (fill (type none)))')
            lines.append('      (polyline (pts (xy -0.762 -1.905) (xy 0.762 -1.905)) (stroke (width 0.254) (type default)) (fill (type none)))')
            lines.append('      (polyline (pts (xy -0.254 -2.54) (xy 0.254 -2.54)) (stroke (width 0.254) (type default)) (fill (type none)))')
        elif defn.name == "PWR_FLAG":
            lines.append('      (polyline (pts (xy 0 0) (xy 0 1.524) (xy -1.016 2.032) (xy 0 2.54) (xy 1.016 2.032) (xy 0 1.524)) '
                         '(stroke (width 0.254) (type default)) (fill (type none)))')
            lines.append('      (text "PWR" (at 0 3.302 0) (effects (font (size 0.6 0.6))))')
        else:
            lines.append('      (polyline (pts (xy 0 0) (xy 0 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))')
            lines.append('      (polyline (pts (xy -1.016 1.27) (xy 1.016 1.27)) (stroke (width 0.254) (type default)) (fill (type none)))')
    lines.append("    )")
    lines.append(f'    (symbol "{defn.name}_1_1"')
    for pin in defn.pins:
        hide = " (hide yes)" if pin.hide else ""
        pin_name = "" if defn.power else pin.name
        lines.append(
            f'      (pin {pin.etype} line (at {f(pin.x)} {f(pin.y)} {f(pin.angle)}) (length {f(pin.length)}){hide}'
        )
        lines.append(f'        (name "{esc(pin_name)}" (effects (font (size {FONT} {FONT}))))')
        lines.append(f'        (number "{esc(pin.number)}" (effects (font (size {FONT} {FONT}))))')
        lines.append("      )")
    lines.append("    )")
    lines.append("    (embedded_fonts no)")
    lines.append("  )")
    return "\n".join(lines)


def write_library() -> None:
    lines = [
        '(kicad_symbol_lib (version 20251024) (generator "kicad_symbol_editor") (generator_version "10.0")'
    ]
    for defn in SYMBOLS.values():
        lines.append(symbol_node(defn, library=True))
    lines.append(")")
    (HERE / f"{PROJECT}.kicad_sym").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def transform(pin: Pin, part) -> tuple[float, float]:
    x, y = pin.x, -pin.y
    angle = math.radians(part.rotation)
    cos, sin = math.cos(angle), math.sin(angle)
    gx = x * cos + y * sin
    gy = -x * sin + y * cos
    return (part.at[0] + gx, part.at[1] + gy)


def outward(pin: Pin, part) -> tuple[float, float]:
    # Outward is opposite the pin's own direction (pins point into the body).
    angle = math.radians(pin.angle)
    vx, vy = math.cos(angle), -math.sin(angle)
    theta = math.radians(part.rotation)
    cos, sin = math.cos(theta), math.sin(theta)
    gx = vx * cos + vy * sin
    gy = -vx * sin + vy * cos
    gx, gy = -gx, -gy
    if abs(gx) >= abs(gy):
        return (1.0 if gx >= 0 else -1.0, 0.0)
    return (0.0, 1.0 if gy >= 0 else -1.0)


def pin_def(part, number: str) -> Pin:
    for pin in SYMBOLS[part.symbol].pins:
        if pin.number == number:
            return pin
    raise KeyError(f"{part.ref} pin {number}")


def wire(x1, y1, x2, y2) -> str:
    return (
        f'  (wire (pts (xy {f(x1)} {f(y1)}) (xy {f(x2)} {f(y2)})) '
        f'(stroke (width 0) (type default)) (uuid "{uid(f"wire/{x1:.3f}/{y1:.3f}/{x2:.3f}/{y2:.3f}")}"))'
    )


def label(text: str, x, y, angle, justify) -> str:
    return (
        f'  (label "{esc(text)}" (at {f(x)} {f(y)} {f(angle)}) '
        f'(effects (font (size {LABEL_FONT} {LABEL_FONT})) (justify {justify})) '
        f'(uuid "{uid(f"label/{text}/{x:.3f}/{y:.3f}")}"))'
    )


def no_connect(x, y) -> str:
    return f'  (no_connect (at {f(x)} {f(y)}) (uuid "{uid(f"nc/{x:.3f}/{y:.3f}")}"))'


def property_node(field: str, value: str, x, y, angle=0, hide=False, justify="left", size=1.0) -> str:
    hide_text = " (hide yes)" if hide else ""
    justify_text = "" if justify == "center" else f" (justify {justify})"
    return (
        f'    (property "{esc(field)}" "{esc(value)}" (at {f(x)} {f(y)} {f(angle)}){hide_text} '
        f'(show_name no) (do_not_autoplace no) (effects (font (size {size} {size})){justify_text}))'
    )


def instance_node(part, lib_id: str, value: str, ref_prefix: str) -> str:
    x, y = part.at
    angle = part.rotation
    lines = [
        f'  (symbol (lib_id "{lib_id}") (at {f(x)} {f(y)} {f(angle)}) (unit 1) (body_style 1) '
        f'(exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) (dnp no) '
        f'(uuid "{uid(f"part/{part.ref}")}")'
    ]
    if part.symbol == "EFR32FG25":
        ref_at = (x - 25.4, y - 41.91)
        val_at = (x - 25.4, y + 41.91)
    elif part.symbol in ("Crystal4", "SMA"):
        ref_at = (x - 14.0, y - 10.0)
        val_at = (x - 14.0, y + 12.0)
    elif part.symbol in ("MX25R8035F", "TPS79933", "BALUN_0900BL15C050"):
        ref_at = (x - 14.0, y - 10.0)
        val_at = (x - 14.0, y + 10.0)
    elif part.symbol == "SWD_2x05":
        ref_at = (x - 14.0, y - 12.0)
        val_at = (x - 14.0, y + 12.0)
    elif part.rotation == 90:
        ref_at = (x + 5.0, y - 2.0)
        val_at = (x - 5.0, y - 2.0)
    else:
        ref_at = (x, y - (5.0 if part.symbol in ("R", "C", "L", "Crystal2") else 7.0))
        val_at = (x, y + (5.0 if part.symbol in ("R", "C", "L", "Crystal2") else 7.0))
    lines.append(property_node("Reference", part.ref, ref_at[0], ref_at[1], justify="left"))
    lines.append(property_node("Value", value, val_at[0], val_at[1], justify="left"))
    lines.append(property_node("Footprint", part.footprint, x, y, hide=True))
    lines.append(property_node("Datasheet", "", x, y, hide=True))
    lines.append(property_node("Description", "", x, y, hide=True))
    for pin in SYMBOLS[part.symbol].pins:
        lines.append(f'    (pin "{esc(pin.number)}" (uuid "{uid(f"pin/{part.ref}/{pin.number}")}"))')
    lines.append(
        f'    (instances (project "{PROJECT}" (path "/{ROOT_UUID}" (reference "{part.ref}") (unit 1))))'
    )
    lines.append("  )")
    return "\n".join(lines)


def power_instance(net: str, x: float, y: float, index: int, hide_value: bool = True) -> str:
    ref = f"#PWR{index:04d}"
    lines = [
        f'  (symbol (lib_id "{PROJECT}:{net}") (at {f(x)} {f(y)} 0) (unit 1) (body_style 1) '
        f'(exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) (dnp no) '
        f'(uuid "{uid(f"pwr/{net}/{x:.3f}/{y:.3f}")}")'
    ]
    lines.append(property_node("Reference", ref, x, y, hide=True))
    lines.append(property_node("Value", net, x, y + (3.81 if net != "GND" else -3.81), hide=hide_value, justify="center"))
    lines.append(property_node("Footprint", "", x, y, hide=True))
    lines.append(property_node("Datasheet", "", x, y, hide=True))
    lines.append(property_node("Description", "", x, y, hide=True))
    lines.append(f'    (pin "1" (uuid "{uid(f"pwrpin/{net}/{x:.3f}/{y:.3f}")}"))')
    lines.append(f'    (instances (project "{PROJECT}" (path "/{ROOT_UUID}" (reference "{ref}") (unit 1))))')
    lines.append("  )")
    return "\n".join(lines)


def flag_instance(x: float, y: float, index: int) -> str:
    ref = f"#FLG{index:04d}"
    lines = [
        f'  (symbol (lib_id "{PROJECT}:PWR_FLAG") (at {f(x)} {f(y)} 0) (unit 1) (body_style 1) '
        f'(exclude_from_sim no) (in_bom yes) (on_board yes) (in_pos_files yes) (dnp no) '
        f'(uuid "{uid(f"flag/{x:.3f}/{y:.3f}")}")'
    ]
    lines.append(property_node("Reference", ref, x, y, hide=True))
    lines.append(property_node("Value", "PWR_FLAG", x, y + 3.81, hide=True, justify="center"))
    lines.append(property_node("Footprint", "", x, y, hide=True))
    lines.append(property_node("Datasheet", "", x, y, hide=True))
    lines.append(property_node("Description", "", x, y, hide=True))
    lines.append(f'    (pin "1" (uuid "{uid(f"flagpin/{x:.3f}/{y:.3f}")}"))')
    lines.append(f'    (instances (project "{PROJECT}" (path "/{ROOT_UUID}" (reference "{ref}") (unit 1))))')
    lines.append("  )")
    return "\n".join(lines)


def text_item(value: str, x: float, y: float, size: float = 1.6) -> str:
    return (
        f'  (text "{esc(value)}" (exclude_from_sim no) (at {f(x)} {f(y)} 0) '
        f'(effects (font (size {size} {size})) (justify left)) (uuid "{uid(f"text/{value}")}"))'
    )


def dashed_box(x0, y0, x1, y1) -> str:
    return (
        f'  (rectangle (start {f(x0)} {f(y0)}) (end {f(x1)} {f(y1)}) '
        f'(stroke (width 0.2) (type dash)) (fill (type none)) (uuid "{uid(f"box/{x0:.1f}/{y0:.1f}")}"))'
    )


def schematic_lines(stage: int = 9) -> list[str]:
    lines = [
        "(kicad_sch (version 20260306) (generator \"eeschema\") (generator_version \"10.0\")",
        f'  (uuid "{ROOT_UUID}") (paper "A2")',
        '  (title_block (title "EFR32FG25 915 MHz Radio Board (BRD4270B-inspired demo)") (date "2026-12-01") (rev "POC") (comment 1 "4-layer JLCPCB stackup; 0402 passives; no ID chip or test points"))',
        "  (lib_symbols",
    ]
    for defn in SYMBOLS.values():
        lines.append(symbol_node(defn, library=False))
    lines.append("  )")

    # Frame and block headings.
    if stage >= 6:
        lines.append(dashed_box(30, 20, 200, 180))
        lines.append(text_item("POWER AND USB", 35, 16, 1.6))
        lines.append(dashed_box(30, 210, 210, 350))
        lines.append(text_item("SERIAL FLASH AND SWD", 35, 206, 1.6))
        lines.append(dashed_box(245, 60, 400, 235))
        lines.append(text_item("EFR32FG25 CORE", 250, 56, 1.6))
        lines.append(dashed_box(250, 270, 390, 380))
        lines.append(text_item("SUPPLY FILTERS", 255, 266, 1.6))
        lines.append(dashed_box(425, 60, 583, 235))
        lines.append(text_item("915 MHZ RF", 430, 56, 1.6))
        lines.append(dashed_box(435, 270, 555, 370))
        lines.append(text_item("CRYSTALS", 440, 266, 1.6))

    for part in PARTS:
        lines.append(instance_node(part, f"{PROJECT}:{part.symbol}", part.value, SYMBOLS[part.symbol].prefix))

    vertical_counts: dict[tuple[str, int], int] = {}
    for part in PARTS:
        for pin in SYMBOLS[part.symbol].pins:
            net = part.nets.get(pin.number)
            ex, ey = transform(pin, part)
            if net is None:
                if stage >= 4:
                    lines.append(no_connect(ex, ey))
                continue
            if stage < 3:
                continue
            dx, dy = outward(pin, part)
            stub = 2.54 if part.symbol in PASSIVE_SYMBOLS else 5.08
            if dx < 0:
                sx, sy = ex - stub, ey
                lines.append(wire(ex, ey, sx, sy))
                lines.append(label(net, sx, sy, 0, "right bottom"))
            elif dx > 0:
                sx, sy = ex + stub, ey
                lines.append(wire(ex, ey, sx, sy))
                lines.append(label(net, sx, sy, 0, "left bottom"))
            else:
                # Stagger multiple pins that leave the same side so their
                # labels occupy different rows (SMA ground pins, for example).
                key = (part.ref, 1 if dy > 0 else -1)
                step = vertical_counts.get(key, 0)
                vertical_counts[key] = step + 1
                base = 2.54 if part.symbol in PASSIVE_SYMBOLS else 5.08
                mx, my = ex, ey + dy * (base + 2.54 * step)
                lines.append(wire(ex, ey, mx, my))
                lines.append(wire(mx, my, mx + 2.54, my))
                justify = "left top" if dy > 0 else "left bottom"
                lines.append(label(net, mx + 2.54, my, 0, justify))

    if stage >= 5:
        # PWR_FLAG marks GND as a driven net for ERC.  VMCU is driven by the
        # LDO output and +5V by the USB connector, so those need no flag.
        lines.append(flag_instance(40.64, 165.1, 1))
        lines.append(wire(40.64, 165.1, 43.18, 165.1))
        lines.append(label("GND", 43.18, 165.1, 0, "left bottom"))

    lines.append('  (sheet_instances (path "/" (page "1")))')
    lines.append("  (embedded_fonts no)")
    lines.append(")")
    return lines


def write_schematic() -> None:
    (HERE / f"{PROJECT}.kicad_sch").write_text("\n".join(schematic_lines(9)) + "\n", encoding="utf-8", newline="\n")


def write_tables() -> None:
    (HERE / "sym-lib-table").write_text(
        '(sym_lib_table (lib (name "brd4270b")(type "KiCad")(uri "${KIPRJMOD}/brd4270b.kicad_sym")(options "")(descr "BRD4270B demo symbols")))\n',
        encoding="utf-8",
        newline="\n",
    )
    (HERE / "fp-lib-table").write_text(
        '(fp_lib_table)\n',
        encoding="utf-8",
        newline="\n",
    )


def write_project() -> None:
    project = {
        "meta": {"filename": f"{PROJECT}.kicad_pro", "version": 1},
        "schematic": {
            "top_level_sheets": [{"filename": f"{PROJECT}.kicad_sch", "name": PROJECT, "uuid": ROOT_UUID}],
            "legacy_lib_list": [],
            "legacy_lib_dir": "",
        },
        "board": {
            "design_settings": {
                "rules": {
                    "min_clearance": 0.1,
                    "min_copper_edge_clearance": 0.3,
                    "min_hole_clearance": 0.2,
                    "min_hole_to_hole": 0.2,
                    "min_through_hole_diameter": 0.2,
                    "min_track_width": 0.1,
                    "min_via_diameter": 0.4,
                    "min_via_drill": 0.2,
                    "min_text_height": 0.8,
                    "min_text_thickness": 0.08,
                }
            }
        },
        "net_settings": {"classes": [{"name": "Default", "clearance": 0.1, "track_width": 0.15, "via_diameter": 0.45, "via_drill": 0.2}]},
        "text_variables": {},
    }
    (HERE / f"{PROJECT}.kicad_pro").write_text(json.dumps(project, indent=1), encoding="utf-8", newline="\n")


def main() -> None:
    write_library()
    write_schematic()
    write_tables()
    write_project()
    print(f"wrote {PROJECT}.kicad_sym, {PROJECT}.kicad_sch, tables and project")


if __name__ == "__main__":
    main()
