"""Generate the P11 Kelvin-sense versus shared-current-sense pattern."""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "generators"))

from board_common import BoardBuilder, pcbnew  # noqa: E402
from kicad_common import Part, write_design  # noqa: E402

TITLE = "P11 Kelvin shunt sensing"
DESCRIPTION = "Four-terminal shunt with separate force and sense routing, compared with sense taps on the force traces."

PARTS_RECOMMENDED = [
    Part("J1", "FORCE", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "FORCE_P", "2": "FORCE_N"}),
    Part("R1", "10m", "Resistor_SMD:R_Shunt_Ohmite_LVK12", "Device:R_Shunt",
         {"1": "FORCE_P", "2": "SENSE_P", "3": "SENSE_N", "4": "FORCE_N"}),
    Part("J2", "SENSE", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "SENSE_P", "2": "SENSE_N"}),
]
PARTS_SHARED = [
    Part("J1", "FORCE", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "FORCE_P", "2": "FORCE_N"}),
    Part("R1", "10m", "Resistor_SMD:R_Shunt_Ohmite_LVK12", "Device:R_Shunt",
         {"1": "FORCE_P", "2": "SENSE_P", "3": "SENSE_N", "4": "FORCE_N"}),
    Part("J2", "SENSE", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical",
         "Connector_Generic:Conn_01x02", {"1": "FORCE_P", "2": "FORCE_N"}),
]

SHUNT = (15.0, 10.0)
PAD = {
    "1": (SHUNT[0] - 0.7, SHUNT[1] - 1.38),
    "2": (SHUNT[0] + 0.7, SHUNT[1] - 1.38),
    "3": (SHUNT[0] + 0.7, SHUNT[1] + 1.38),
    "4": (SHUNT[0] - 0.7, SHUNT[1] + 1.38),
}


def generate_variant(name: str, kelvin: bool) -> None:
    directory = HERE / "design" / name
    project = f"p11_{name}"
    parts = PARTS_RECOMMENDED if kelvin else PARTS_SHARED
    write_design(directory, project, TITLE, parts, DESCRIPTION)
    builder = BoardBuilder(project, directory / f"{project}.kicad_pcb", copper_layers=2)
    builder.add_outline(30, 20)
    builder.footprint("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "J1", "FORCE", 3, 6,
                      pad_nets={"1": "FORCE_P", "2": "FORCE_N"})
    builder.footprint("Resistor_SMD", "R_Shunt_Ohmite_LVK12", "R1", "10m", SHUNT[0], SHUNT[1],
                      pad_nets={"1": "FORCE_P", "2": "SENSE_P", "3": "SENSE_N", "4": "FORCE_N"})
    builder.footprint("Connector_PinHeader_2.54mm", "PinHeader_1x02_P2.54mm_Vertical", "J2", "SENSE", 27, 10,
                      pad_nets={"1": "SENSE_P" if kelvin else "FORCE_P",
                                "2": "SENSE_N" if kelvin else "FORCE_N"})
    # Force current path, identical in both variants.
    builder.track("FORCE_P", pcbnew.F_Cu, 1.0, [(3, 6), (8, 6), (8, PAD["1"][1]), PAD["1"]])
    builder.track("FORCE_N", pcbnew.F_Cu, 1.0, [(3, 8.54), (5, 15), (12, 15), (12, PAD["4"][1]), PAD["4"]])
    if kelvin:
        # Sense traces start at the shunt's dedicated sense pads.
        builder.track("SENSE_P", pcbnew.F_Cu, 0.2, [PAD["2"], (18, PAD["2"][1]), (18, 4), (27, 4), (27, 10)])
        builder.track("SENSE_N", pcbnew.F_Cu, 0.2, [PAD["3"], (18, PAD["3"][1]), (18, 17), (27, 17), (27, 12.54)])
    else:
        # Counterexample: sense taps sit on the force traces, so the measured
        # voltage includes the copper drop between the tap and the shunt.
        builder.track("FORCE_P", pcbnew.F_Cu, 0.2, [(8, 6), (8, 3), (27, 3), (27, 10)])
        builder.track("FORCE_N", pcbnew.F_Cu, 0.2, [(12, 15), (12, 18.2), (27, 18.2), (27, 12.54)])
    builder.text("P11 " + ("KELVIN" if kelvin else "SHARED"), 8, 1.2, size=1.0)
    builder.fill()
    builder.save()


def main() -> int:
    generate_variant("kelvin", True)
    generate_variant("shared", False)
    print("P11 generated: Kelvin and shared-current sense variants")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
