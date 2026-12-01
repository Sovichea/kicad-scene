"""Compare the schematic netlist with PCB pad nets."""

from __future__ import annotations

import sys
from pathlib import Path

import pcbnew

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "src"))
from kicad_scene import sexpr

NETLIST = HERE / "outputs" / "brd4270b.net"
BOARD = HERE / "brd4270b.kicad_pcb"

# Footprint pads that consolidate several symbol pins.
PIN_ALIASES = {
    "J1": {"2": "2", "3": "2", "4": "2", "5": "2"},
    "J2": {"6": "SH"},
}

tree = sexpr.parse_file(NETLIST)
nets = sexpr.find(tree, "nets")
expected: dict[tuple[str, str], str] = {}
for net in sexpr.child_all(nets, "net"):
    name = str(sexpr.value(net, "name")).lstrip("/")
    if name.startswith("unconnected-"):
        continue
    for node in sexpr.child_all(net, "node"):
        ref = str(sexpr.value(node, "ref"))
        pin = str(sexpr.value(node, "pin"))
        expected[(ref, pin)] = name

board = pcbnew.LoadBoard(str(BOARD))
footprints = {fp.GetReference(): fp for fp in board.GetFootprints()}

missing = []
wrong = []
checked = 0
for (ref, pin), net in sorted(expected.items()):
    if ref.startswith("#"):
        continue
    fp = footprints.get(ref)
    if fp is None:
        missing.append((ref, pin, net, "no footprint"))
        continue
    pad_name = PIN_ALIASES.get(ref, {}).get(pin, pin)
    pads = {p.GetPadName(): p for p in fp.Pads()}
    pad = pads.get(pad_name)
    if pad is None:
        missing.append((ref, pin, net, f"no pad {pad_name}"))
        continue
    checked += 1
    actual = pad.GetNetname() if pad.GetNet() else ""
    if actual != net:
        wrong.append((ref, pin, net, actual))

extra = []
for fp in board.GetFootprints():
    for pad in fp.Pads():
        name = pad.GetPadName()
        if not pad.GetNetname():
            continue
        if not name:
            if pad.GetNetname() != "GND":
                extra.append((fp.GetReference(), "", pad.GetNetname()))
            continue
        if (fp.GetReference(), name) not in expected and not (
            fp.GetReference() in PIN_ALIASES and name in ("SH", "2")
        ):
            extra.append((fp.GetReference(), name, pad.GetNetname()))

print(f"checked {checked} schematic pins")
print("missing:", missing or "none")
print("wrong:", wrong or "none")
print("unexpected pad nets:", extra or "none")
print(f"board nets: {board.GetNetCount()}, schematic netlist nets: {len(sexpr.child_all(nets, 'net'))}")
