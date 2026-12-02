"""Generate the P05 symmetric-versus-asymmetric differential via pattern.

The stackup, trace widths, gap, ground-via pattern and net names are identical.
The only controlled variable is the position of the N signal via and the
corresponding trace ends.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "generators"))

from board_common import BoardBuilder, pcbnew  # noqa: E402
from kicad_common import Part, write_design  # noqa: E402

TITLE = "P05 differential via transition"
DESCRIPTION = "Edge-coupled differential pair through a four-layer via transition; only the N via offset changes."

PARTS = [
    Part("J1", "RF_P", "TestPoint:TestPoint_Pad_D1.0mm", "Connector:TestPoint", {"1": "RF_P"}),
    Part("J2", "RF_N", "TestPoint:TestPoint_Pad_D1.0mm", "Connector:TestPoint", {"1": "RF_N"}),
    Part("J3", "RF_P", "TestPoint:TestPoint_Pad_D1.0mm", "Connector:TestPoint", {"1": "RF_P"}),
    Part("J4", "RF_N", "TestPoint:TestPoint_Pad_D1.0mm", "Connector:TestPoint", {"1": "RF_N"}),
    Part("J5", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "GND", "2": "GND"}),
]

WIDTH = 0.45
HALF = WIDTH / 2
GAP = 0.25
Y_P = 10.0 - (WIDTH + GAP) / 2
Y_N = 10.0 + (WIDTH + GAP) / 2
X0 = 3.5
X1 = 26.5
VIA_X_P = 15.0
VIA_X_N_SYM = 15.0
VIA_X_N_ASYM = 15.5
GROUND_VIAS = [(13.8, 8.6), (13.8, 11.4), (16.2, 8.6), (16.2, 11.4)]
STITCH = [(2.0, 2.0), (28.0, 2.0), (2.0, 18.0), (28.0, 18.0)]


def add_pair(builder: BoardBuilder, net: str, y: float, x_start: float, x_end: float, layer: int) -> None:
    builder.zone(net, layer, [
        (x_start, y - HALF), (x_end, y - HALF), (x_end, y + HALF), (x_start, y + HALF)
    ])


def generate_variant(name: str, asymmetric: bool) -> None:
    directory = HERE / "design" / name
    project = f"p05_{name}"
    write_design(directory, project, TITLE, PARTS, DESCRIPTION)
    builder = BoardBuilder(project, directory / f"{project}.kicad_pcb", copper_layers=4)
    builder.add_outline(30, 20)
    launch_p, launch_n = 8.5, 11.5
    builder.footprint("TestPoint", "TestPoint_Pad_D1.0mm", "J1", "RF_P", 1.5, launch_p,
                      pad_nets={"1": "RF_P"})
    builder.footprint("TestPoint", "TestPoint_Pad_D1.0mm", "J2", "RF_N", 1.5, launch_n,
                      pad_nets={"1": "RF_N"})
    builder.footprint("TestPoint", "TestPoint_Pad_D1.0mm", "J3", "RF_P", 28.5, launch_p,
                      pad_nets={"1": "RF_P"}, flip=True)
    builder.footprint("TestPoint", "TestPoint_Pad_D1.0mm", "J4", "RF_N", 28.5, launch_n,
                      pad_nets={"1": "RF_N"}, flip=True)
    builder.footprint("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "J5", "GND",
                      20, 17, rotation=90, pad_nets={"1": "GND", "2": "GND"})

    x_n = VIA_X_N_ASYM if asymmetric else VIA_X_N_SYM
    add_pair(builder, "RF_P", Y_P, X0, VIA_X_P, pcbnew.F_Cu)
    add_pair(builder, "RF_N", Y_N, X0, x_n, pcbnew.F_Cu)
    add_pair(builder, "RF_P", Y_P, VIA_X_P, X1, pcbnew.B_Cu)
    add_pair(builder, "RF_N", Y_N, x_n, X1, pcbnew.B_Cu)

    # The signal pair is edge-coupled in the middle; short fanouts connect the
    # larger test pads at the board ends without changing the via spacing.
    builder.track("RF_P", pcbnew.F_Cu, WIDTH, [(1.5, launch_p), (X0, launch_p), (X0, Y_P)])
    builder.track("RF_N", pcbnew.F_Cu, WIDTH, [(1.5, launch_n), (X0, launch_n), (X0, Y_N)])
    builder.track("RF_P", pcbnew.B_Cu, WIDTH, [(X1, Y_P), (X1, launch_p), (28.5, launch_p)])
    builder.track("RF_N", pcbnew.B_Cu, WIDTH, [(X1, Y_N), (X1, launch_n), (28.5, launch_n)])
    builder.via("RF_P", VIA_X_P, Y_P, drill=0.2, diameter=0.45)
    builder.via("RF_N", x_n, Y_N, drill=0.2, diameter=0.45)
    for x, y in GROUND_VIAS + STITCH:
        builder.via("GND", x, y, drill=0.3, diameter=0.6)

    holes = []
    for x, y in ((VIA_X_P, Y_P), (x_n, Y_N)):
        holes.append([(x - 0.6, y - 0.6), (x - 0.6, y + 0.6), (x + 0.6, y + 0.6), (x + 0.6, y - 0.6)])
    for layer in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        builder.zone("GND", layer, [(0.5, 0.5), (29.5, 0.5), (29.5, 19.5), (0.5, 19.5)], holes=holes)
    builder.text("P05 " + ("ASYM" if asymmetric else "SYM"), 8, 2.0, size=1.0)
    builder.fill()
    builder.save()


def main() -> int:
    generate_variant("symmetric", False)
    generate_variant("asymmetric", True)
    print("P05 generated: symmetric and asymmetric via transitions")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
