"""Generate the P01 local-versus-remote decoupling pattern.

Run with KiCad's bundled Python:

    "C:/Program Files/KiCad/10.0/bin/python.exe" generate.py

The design reuses stock KiCad symbols and footprints.  Both variants share
the same schematic and differ only in the placement of C1 and the +5 V
routing to it.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "generators"))

from board_common import BoardBuilder, pcbnew  # noqa: E402
from kicad_common import Part, write_design  # noqa: E402

TITLE = "P01 local versus remote decoupling"
DESCRIPTION = "Actual 4-layer PDN coupon. C1 is the only controlled placement variable."

PARTS = [
    Part("J1", "PWR", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "+5V", "2": "GND"},
         description="2-pin power input header."),
    Part("C1", "100n", "Capacitor_SMD:C_0402_1005Metric", "Device:C",
         {"1": "+5V", "2": "GND"},
         description="Local decoupling capacitor whose placement is the variable."),
    Part("C2", "10u", "Capacitor_SMD:C_0805_2012Metric", "Device:C",
         {"1": "+5V", "2": "GND"},
         description="Bulk capacitor, fixed in both variants."),
    Part("R1", "10", "Resistor_SMD:R_0603_1608Metric", "Device:R",
         {"1": "+5V", "2": "GND"},
         description="Static load; the transient load is an external current source in the PDN model."),
]


def board_shell(project: str, board_name: str) -> BoardBuilder:
    builder = BoardBuilder(project, HERE / "design" / board_name / f"{project}.kicad_pcb", copper_layers=4)
    builder.add_outline(30, 20)
    builder.footprint("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "J1", "PWR", 3, 10,
                      pad_nets={"1": "+5V", "2": "GND"})
    builder.footprint("Capacitor_SMD", "C_0805_2012Metric", "C2", "10u", 15, 10,
                      pad_nets={"1": "+5V", "2": "GND"})
    builder.footprint("Resistor_SMD", "R_0603_1608Metric", "R1", "10", 24, 10,
                      pad_nets={"1": "+5V", "2": "GND"})
    # In1.Cu is the continuous return plane.  B.Cu is a second pour for a
    # low-impedance return and for the enclosure/thermal study.
    builder.zone("GND", pcbnew.In1_Cu, [(0.5, 0.5), (29.5, 0.5), (29.5, 19.5), (0.5, 19.5)])
    builder.zone("GND", pcbnew.B_Cu, [(0.5, 0.5), (29.5, 0.5), (29.5, 19.5), (0.5, 19.5)])
    return builder


def add_ground_vias(builder: BoardBuilder, c1: tuple[float, float]) -> None:
    builder.track("GND", pcbnew.F_Cu, 0.4, [(3, 12.54), (4.5, 12.54)])
    builder.via("GND", 4.5, 12.54)
    builder.track("GND", pcbnew.F_Cu, 0.4, [(15.95, 10), (17.2, 10)])
    builder.via("GND", 17.2, 10)
    builder.track("GND", pcbnew.F_Cu, 0.4, [(24.825, 10), (26.0, 10)])
    builder.via("GND", 26.0, 10)
    cx, cy = c1
    gx = cx + 0.48
    builder.track("GND", pcbnew.F_Cu, 0.35, [(gx, cy), (gx + 1.2, cy)])
    builder.via("GND", gx + 1.2, cy)
    for x, y in ((2, 2), (28, 2), (2, 18), (28, 18), (15, 2), (15, 18)):
        builder.via("GND", x, y)


def add_local_power(builder: BoardBuilder) -> None:
    builder.track("+5V", pcbnew.F_Cu, 0.5, [(3, 10), (14.05, 10), (14.05, 7.0), (20.02, 5.5)])
    builder.track("+5V", pcbnew.F_Cu, 0.5, [(20.02, 5.5), (20.02, 8.5), (23.175, 8.5), (23.175, 10.0)])


def add_remote_power(builder: BoardBuilder) -> None:
    builder.track("+5V", pcbnew.F_Cu, 0.5, [(3, 10), (14.05, 10), (14.05, 7.0), (20.02, 5.5)])
    builder.track("+5V", pcbnew.F_Cu, 0.5, [(20.02, 5.5), (20.02, 8.5), (23.175, 8.5), (23.175, 10.0)])
    builder.track("+5V", pcbnew.F_Cu, 0.3, [(14.05, 10), (14.05, 18.2), (6.52, 18.2), (6.52, 17.0)])


def generate_variant(name: str, local: bool) -> None:
    directory = HERE / "design" / name
    variant_project = f"p01_{name}"
    write_design(directory, variant_project, TITLE, PARTS, DESCRIPTION)
    builder = board_shell(variant_project, name)
    c1 = (20.5, 5.5) if local else (7.0, 17.0)
    builder.footprint("Capacitor_SMD", "C_0402_1005Metric", "C1", "100n", c1[0], c1[1],
                      pad_nets={"1": "+5V", "2": "GND"})
    if local:
        add_local_power(builder)
    else:
        add_remote_power(builder)
    add_ground_vias(builder, c1)
    builder.text("P01 " + ("LOCAL" if local else "REMOTE"), 8, 2.5, size=1.2)
    builder.fill()
    builder.save()


def main() -> int:
    generate_variant("local", True)
    generate_variant("remote", False)
    print("P01 generated: local and remote KiCad projects")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
