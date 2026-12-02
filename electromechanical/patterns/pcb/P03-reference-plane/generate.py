"""Generate the P03 continuous-versus-slotted reference-plane pattern.

The only controlled difference is the rectangular hole in the B.Cu reference
plane.  The top microstrip line, board outline, stackup and all ports are
identical.  Full-wave evidence is generated from the actual copper geometry.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "generators"))

from board_common import BoardBuilder, pcbnew  # noqa: E402
from kicad_common import Part, write_design  # noqa: E402

PROJECT = "p03_reference_plane"
TITLE = "P03 reference-plane continuity"
DESCRIPTION = "20 mm, 50-ohm-class microstrip over a continuous or slotted B.Cu reference plane."

PARTS = [
    Part("J1", "RF", "TestPoint:TestPoint_Pad_D1.0mm", "Connector:TestPoint", {"1": "RF"},
         description="Top-side RF launch test point."),
    Part("J2", "RF", "TestPoint:TestPoint_Pad_D1.0mm", "Connector:TestPoint", {"1": "RF"},
         description="Top-side RF receive test point."),
    Part("J3", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "GND", "2": "GND"},
         description="Through-hole ground reference connection."),
]

LINE_WIDTH = 3.0
LINE_Y = 6.0
LINE_X0 = 0.5
LINE_X1 = 29.5
SLOT = (14.0, 2.0, 16.0, 10.0)


def generate_variant(name: str, slotted: bool) -> None:
    directory = HERE / "design" / name
    variant_project = f"p03_{name}"
    write_design(directory, variant_project, TITLE, PARTS, DESCRIPTION)
    builder = BoardBuilder(variant_project, directory / f"{variant_project}.kicad_pcb", copper_layers=2)
    builder.add_outline(30, 12)
    builder.footprint("TestPoint", "TestPoint_Pad_D1.0mm", "J1", "RF", 3, LINE_Y,
                      pad_nets={"1": "RF"})
    builder.footprint("TestPoint", "TestPoint_Pad_D1.0mm", "J2", "RF", 27, LINE_Y,
                      pad_nets={"1": "RF"})
    builder.footprint("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "J3", "GND", 3, 9.5,
                      rotation=90, pad_nets={"1": "GND", "2": "GND"})
    # The signal line is an actual filled F.Cu zone so its full 3 mm width is
    # represented as copper geometry, not as an inflated track bounding box.
    builder.zone("RF", pcbnew.F_Cu, [
        (LINE_X0, LINE_Y - LINE_WIDTH / 2),
        (LINE_X1, LINE_Y - LINE_WIDTH / 2),
        (LINE_X1, LINE_Y + LINE_WIDTH / 2),
        (LINE_X0, LINE_Y + LINE_WIDTH / 2),
    ])
    holes = []
    if slotted:
        x0, y0, x1, y1 = SLOT
        holes.append([(x0, y0), (x0, y1), (x1, y1), (x1, y0)])
    builder.zone("GND", pcbnew.B_Cu, [(0.5, 0.5), (29.5, 0.5), (29.5, 11.5), (0.5, 11.5)],
                 holes=holes)
    builder.text("P03 " + ("SLOT" if slotted else "CONTINUOUS"), 10, 0.8, size=0.8)
    builder.fill()
    builder.save()


def main() -> int:
    generate_variant("continuous", False)
    generate_variant("slot", True)
    print("P03 generated: continuous and slotted reference planes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
