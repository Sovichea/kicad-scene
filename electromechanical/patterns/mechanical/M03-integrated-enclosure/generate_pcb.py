"""Generate the populated M03 KiCad board used by the enclosure integration.

The board is deliberately compact: USB Micro-B power input, an SMA output, a
passive divider/load and a bypass capacitor.  It is the native geometry source
for the STEP, enclosure, interference and slicing checks, not a product
schematic.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "generators"))

from board_common import BoardBuilder, pcbnew  # noqa: E402
from kicad_common import Part, write_design  # noqa: E402

PROJECT = "m03_board"
TITLE = "M03 integrated PCB and enclosure"
DESCRIPTION = "Populated 50 x 35 mm board with USB, SMA, passive network and four M2.5 holes."

PARTS = [
    Part("J1", "USB", "Connector_USB:USB_Micro-B_Molex_47346-0001", "Connector:USB_B_Micro",
         {"1": "+5V", "2": None, "3": None, "4": None, "5": "GND", "SH": "GND"},
         description="USB Micro-B power input; data and ID pins are intentionally unconnected."),
    Part("J2", "RF", "Connector_Coaxial:SMA_Amphenol_132289_EdgeMount", "Connector:Conn_Coaxial",
         {"1": "RF_OUT", "2": "GND"}, description="Edge-mount SMA output."),
    Part("R1", "10k", "Resistor_SMD:R_0402_1005Metric", "Device:R", {"1": "+5V", "2": "RF_OUT"}),
    Part("R2", "10k", "Resistor_SMD:R_0402_1005Metric", "Device:R", {"1": "RF_OUT", "2": "GND"}),
    Part("C1", "100n", "Capacitor_SMD:C_0402_1005Metric", "Device:C", {"1": "+5V", "2": "GND"}),
]


def main() -> int:
    directory = HERE / "design"
    write_design(directory, PROJECT, TITLE, PARTS, DESCRIPTION,
                 board_rules={"min_copper_edge_clearance": 0.0})
    builder = BoardBuilder(PROJECT, directory / f"{PROJECT}.kicad_pcb", copper_layers=4)
    builder.board.GetDesignSettings().m_CopperEdgeClearance = pcbnew.FromMM(0.0)
    builder.add_outline(50, 35)
    builder.footprint("Connector_USB", "USB_Micro-B_Molex_47346-0001", "J1", "USB", 5, 17.5,
                      pad_nets={"1": "+5V", "2": None, "3": None, "4": None, "5": "GND", "SH": "GND"})
    builder.footprint("Connector_Coaxial", "SMA_Amphenol_132289_EdgeMount", "J2", "RF", 47.0, 17.5,
                      pad_nets={"1": "RF_OUT", "2": "GND"})
    builder.footprint("Resistor_SMD", "R_0402_1005Metric", "R1", "10k", 25, 12,
                      pad_nets={"1": "+5V", "2": "RF_OUT"})
    builder.footprint("Resistor_SMD", "R_0402_1005Metric", "R2", "10k", 25, 22,
                      pad_nets={"1": "RF_OUT", "2": "GND"})
    builder.footprint("Capacitor_SMD", "C_0402_1005Metric", "C1", "100n", 15, 24,
                      pad_nets={"1": "+5V", "2": "GND"})
    for index, (x, y) in enumerate(((6, 6), (44, 6), (6, 29), (44, 29)), 1):
        builder.mounting_hole(x, y, 2.5, f"H{index}")

    builder.track("+5V", pcbnew.F_Cu, 0.4, [(3.7, 16.04), (3.7, 12), (10, 12), (24.49, 12)])
    builder.track("+5V", pcbnew.F_Cu, 0.4, [(10, 12), (10, 24), (14.52, 24)])
    builder.track("RF_OUT", pcbnew.F_Cu, 0.3, [(25.51, 12), (30, 12), (30, 17.5), (47.0, 17.5)])
    builder.track("RF_OUT", pcbnew.F_Cu, 0.3, [(24.49, 22), (22, 22), (22, 17.5), (30, 17.5)])
    for x, y in ((8, 20), (26.0, 22), (16.0, 24), (45.0, 21.75),
                 (10, 6), (40, 6), (10, 29), (40, 29)):
        builder.via("GND", x, y, drill=0.3, diameter=0.6)
    builder.zone("GND", pcbnew.F_Cu, [(0.5, 0.5), (49.5, 0.5), (49.5, 34.5), (0.5, 34.5)])
    builder.zone("GND", pcbnew.In1_Cu, [(0.5, 0.5), (49.5, 0.5), (49.5, 34.5), (0.5, 34.5)])
    builder.zone("GND", pcbnew.B_Cu, [(0.5, 0.5), (49.5, 0.5), (49.5, 34.5), (0.5, 34.5)])
    builder.text("M03 INTEGRATED PCB", 12, 2.0, size=1.2)
    builder.fill()
    builder.save()
    print("M03 PCB generated")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
