"""Load and embed stock KiCad symbols instead of inventing look-alikes.

KiCad's symbol library is the authority.  The generator copies the selected
library symbol into the schematic's ``lib_symbols`` block, keeps its pin names,
pin numbers and electrical types, and uses the library geometry for wiring.
Coordinates in the stock library are on the KiCad 100 mil pin grid.
"""

from __future__ import annotations

import copy
import os
import sys
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(_ROOT / "src"))

from kicad_scene import sexpr  # noqa: E402

MIL = 0.0254
SYMBOL_ROOT = Path(r"C:/Program Files/KiCad/10.0/share/kicad/symbols")
if not SYMBOL_ROOT.is_dir():
    for candidate in (
        Path(os.environ.get("KICAD10_SYMBOL_DIR", "")),
        Path(r"C:/Program Files/KiCad/9.0/share/kicad/symbols"),
        Path("/usr/share/kicad/symbols"),
    ):
        if candidate.is_dir():
            SYMBOL_ROOT = candidate
            break


@dataclass(frozen=True)
class StockPin:
    number: str
    name: str
    x: float
    y: float
    angle: int
    length: float
    etype: str


@dataclass
class StockSymbol:
    lib_id: str
    node: list
    pins: list[StockPin]
    bounds: tuple[float, float, float, float]


def _property(node: list, name: str) -> str:
    for prop in sexpr.child_all(node, "property"):
        if len(prop) >= 3 and prop[1] == name:
            return str(prop[2])
    return ""


def _bounds(node: list) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for rect in sexpr.find_all(node, "rectangle"):
        start = sexpr.floats(rect, "start")
        end = sexpr.floats(rect, "end")
        if len(start) >= 2 and len(end) >= 2:
            xs += [start[0], end[0]]
            ys += [start[1], end[1]]
    for circle in sexpr.find_all(node, "circle"):
        center = sexpr.floats(circle, "center")
        radius = sexpr.floats(circle, "radius")
        if len(center) >= 2 and radius:
            xs += [center[0] - radius[0], center[0] + radius[0]]
            ys += [center[1] - radius[0], center[1] + radius[0]]
    for poly in sexpr.find_all(node, "polyline"):
        for xy in sexpr.find_all(poly, "xy"):
            if len(xy) >= 3:
                xs.append(float(xy[1]))
                ys.append(float(xy[2]))
    for pin in sexpr.find_all(node, "pin"):
        at = sexpr.floats(pin, "at")
        if len(at) >= 2:
            xs.append(at[0])
            ys.append(at[1])
    if not xs or not ys:
        return (-2.54, -2.54, 2.54, 2.54)
    return (min(xs), min(ys), max(xs), max(ys))


def load_symbol(lib_id: str) -> StockSymbol:
    if ":" not in lib_id:
        raise ValueError(f"expected library:symbol, got {lib_id!r}")
    library, name = lib_id.split(":", 1)
    path = SYMBOL_ROOT / f"{library}.kicad_sym"
    if not path.is_file():
        raise FileNotFoundError(f"stock symbol library not found: {path}")
    root = sexpr.parse_file(path)
    node = next((entry for entry in sexpr.find_all(root, "symbol")
                 if len(entry) > 1 and entry[1] == name), None)
    if node is None:
        raise KeyError(f"symbol {name!r} not found in {path}")
    embedded = copy.deepcopy(node)
    embedded[1] = lib_id
    pins = []
    for pin in sexpr.find_all(embedded, "pin"):
        at = sexpr.floats(pin, "at")
        length = sexpr.floats(pin, "length")
        name_node = sexpr.find(pin, "name")
        number_node = sexpr.find(pin, "number")
        pins.append(
            StockPin(
                number=str(number_node[1]) if number_node and len(number_node) > 1 else "",
                name=str(name_node[1]) if name_node and len(name_node) > 1 else "",
                x=at[0] if len(at) >= 1 else 0.0,
                y=at[1] if len(at) >= 2 else 0.0,
                angle=int(at[2]) if len(at) >= 3 else 0,
                length=length[0] if length else 0.0,
                etype=str(pin[1]) if len(pin) > 1 else "passive",
            )
        )
    return StockSymbol(lib_id, embedded, pins, _bounds(embedded))


def symbol_text(lib_id: str) -> str:
    """Return the embedded symbol s-expression with deterministic formatting."""
    symbol = load_symbol(lib_id)
    # The scene/ERC only need the node; a compact one-line form is valid.
    from kicad_common import _dump  # local import avoids a cycle at module import

    return _dump(symbol.node, indent=4)
