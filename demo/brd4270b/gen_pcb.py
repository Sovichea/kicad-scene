"""Generate the BRD4270B-inspired demo PCB.

Run with KiCad's bundled Python:

    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py
    "C:/Program Files/KiCad/10.0/bin/python.exe" gen_pcb.py --route

Placement is deterministic.  With --route the board is exported to Specctra
DSN, routed by the FreeRouting CLI, and the session is imported back.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import pcbnew

from parts import PARTS

HERE = Path(__file__).resolve().parent
PROJECT = "brd4270b"
BOARD_PATH = HERE / f"{PROJECT}.kicad_pcb"
DSN_PATH = HERE / "outputs" / f"{PROJECT}.dsn"
SES_PATH = HERE / "outputs" / f"{PROJECT}.ses"
FREEROUTING = Path(
    os.environ.get(
        "FREEROUTING_CLI",
        r"C:\Users\Sovichea\AppData\Local\Temp\opencode\freerouting\freerouting-cli.exe",
    )
)
FP_LIB = Path(
    os.environ.get(
        "KICAD_FOOTPRINT_DIR",
        r"C:/Program Files/KiCad/10.0/share/kicad/footprints",
    )
)

V = pcbnew.VECTOR2I_MM
MM = pcbnew.FromMM

# ref: (x, y, rotation)
PLACEMENT = {
    "U1": (40, 30, 0),
    "U2": (20, 32, 0),
    "U3": (12, 20, 0),
    "U4": (56.5, 48, 0),
    "X1": (25, 40, 0),
    "X2": (40, 15, 0),
    "J1": (77.0, 45, 0),
    "J2": (12, 2.675, 0),
    "J3": (58, 36, 0),
    "D1": (5, 12, 90),
    "R1": (34, 44, 90),
    "R2": (27, 29, 90),
    "R3": (27, 32, 90),
    "R4": (27, 35, 90),
    "R5": (18, 18, 0),
    "L1": (50, 15, 0),
    "L2": (62, 52, 90),
    "L3": (68, 52, 90),
    "L4": (67.5, 44, 0),
    "L5": (55, 10, 90),
    "L6": (55, 14, 90),
    "L7": (55, 18, 90),
    "L8": (55, 22, 90),
    "L9": (55, 26, 90),
    "C1": (50, 19, 0),
    "C2": (61.5, 44, 0),
    "C3": (64.5, 44, 0),
    "C4": (65, 52, 90),
    "C5": (70.5, 44, 0),
    "C6": (71, 52, 90),
    "C7": (33, 24, 90),
    "C8": (33, 27, 90),
    "C9": (33, 30, 90),
    "C10": (33, 33, 90),
    "C11": (33, 36, 90),
    "C12": (47, 24, 90),
    "C13": (47, 27, 90),
    "C14": (47, 30, 90),
    "C15": (47, 33, 90),
    "C16": (47, 36, 90),
    "C17": (62, 10, 0),
    "C18": (66, 10, 0),
    "C19": (62, 14, 0),
    "C20": (66, 14, 0),
    "C21": (62, 18, 0),
    "C22": (66, 18, 0),
    "C23": (62, 22, 0),
    "C24": (66, 22, 0),
    "C25": (62, 26, 0),
    "C26": (19, 40, 0),
    "C27": (31, 40, 0),
    "C28": (34, 15, 0),
    "C29": (46, 15, 0),
    "C30": (14, 30, 0),
    "C31": (18, 23, 0),
    "C32": (20, 10, 0),
    "C33": (25, 16, 0),
    "C34": (25, 19, 0),
    "C35": (25, 22, 0),
    "C36": (20, 13, 0),
    "C37": (37, 44, 90),
}

LIB_BY_FOOTPRINT = {
    "Package_DFN_QFN": "Package_DFN_QFN",
    "Package_SO": "Package_SO",
    "Package_TO_SOT_SMD": "Package_TO_SOT_SMD",
    "Crystal": "Crystal",
    "Connector_Coaxial": "Connector_Coaxial",
    "Connector_USB": "Connector_USB",
    "Connector_PinHeader_1.27mm": "Connector_PinHeader_1.27mm",
    "Diode_SMD": "Diode_SMD",
    "Resistor_SMD": "Resistor_SMD",
    "Capacitor_SMD": "Capacitor_SMD",
    "Inductor_SMD": "Inductor_SMD",
}


def add_outline(board: pcbnew.BOARD) -> None:
    points = [(0, 0), (80, 0), (80, 60), (0, 60)]
    for index, start in enumerate(points):
        end = points[(index + 1) % len(points)]
        segment = pcbnew.PCB_SHAPE(board)
        segment.SetShape(pcbnew.SHAPE_T_SEGMENT)
        segment.SetStart(V(*start))
        segment.SetEnd(V(*end))
        segment.SetLayer(pcbnew.Edge_Cuts)
        segment.SetWidth(MM(0.1))
        board.Add(segment)


def net_name(part, pad_name: str) -> str | None:
    name = part.nets.get(pad_name)
    if name:
        return name
    if pad_name == "":
        return "GND"
    if part.ref.startswith("J"):
        # Connector shield pads are named SH or repeated 2.
        if pad_name.upper().startswith("SH"):
            return "GND"
    return None


def build_board() -> pcbnew.BOARD:
    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    board.SetFileName(str(BOARD_PATH))

    settings = board.GetDesignSettings()
    settings.m_MinClearance = MM(0.1)
    settings.m_TrackMinWidth = MM(0.15)
    settings.m_ViasMinSize = MM(0.4)
    settings.m_MinThroughDrill = MM(0.2)
    settings.m_HoleClearance = MM(0.2)
    settings.m_HoleToHoleMin = MM(0.2)
    settings.m_CopperEdgeClearance = MM(0.3)
    title = board.GetTitleBlock()
    title.SetTitle("EFR32FG25 915 MHz Radio Board")
    title.SetRevision("POC")
    title.SetDate("2026-12-01")
    try:
        title.SetComment(0, "BRD4270B-inspired demo, JLCPCB 4-layer, 0402 passives")
    except Exception:
        pass

    try:
        default = board.GetAllNetClasses()["Default"]
        default.SetClearance(MM(0.1))
        default.SetTrackWidth(MM(0.2))
        default.SetViaDiameter(MM(0.45))
        default.SetViaDrill(MM(0.2))
    except Exception as exc:  # pragma: no cover - API guard
        print("netclass:", exc)

    add_outline(board)

    nets: dict[str, pcbnew.NETINFO_ITEM] = {}

    def get_net(name: str) -> pcbnew.NETINFO_ITEM:
        if name not in nets:
            net = pcbnew.NETINFO_ITEM(board, name)
            board.Add(net)
            nets[name] = net
        return nets[name]

    missing = []
    for part in PARTS:
        lib_name, fp_name = part.footprint.split(":", 1)
        fp = pcbnew.FootprintLoad(str(FP_LIB / f"{lib_name}.pretty"), fp_name)
        if fp is None:
            raise RuntimeError(f"cannot load {part.footprint}")
        fp.SetReference(part.ref)
        fp.SetValue(part.value)
        fp.Value().SetVisible(False)
        x, y, rot = PLACEMENT[part.ref]
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rot)
        fp.Reference().SetTextSize(V(0.8, 0.8))
        fp.Reference().SetTextThickness(MM(0.12))
        text_angle = rot if part.symbol in ("R", "C", "L", "Crystal2", "Crystal4", "SMF5_0A") else 0
        fp.Reference().SetTextAngle(pcbnew.EDA_ANGLE(text_angle, pcbnew.DEGREES_T))
        board.Add(fp)
        for pad in fp.Pads():
            name = net_name(part, pad.GetPadName())
            if name is None:
                continue
            pad.SetNet(get_net(name))

    return board


def save(board: pcbnew.BOARD) -> None:
    pcbnew.SaveBoard(str(BOARD_PATH), board)
    print(f"saved {BOARD_PATH.name}: {len(list(board.GetFootprints()))} footprints, {board.GetNetCount()} nets")


STACKUP = """\t\t(stackup
\t\t\t(layer "F.SilkS" (type "Top Silk Screen"))
\t\t\t(layer "F.Paste" (type "Top Solder Paste"))
\t\t\t(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))
\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))
\t\t\t(layer "dielectric 1" (type "prepreg") (color "FR4 natural") (thickness 0.2104) (material "7628 RC58%") (epsilon_r 4.6) (loss_tangent 0.02))
\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))
\t\t\t(layer "dielectric 2" (type "core") (color "FR4 natural") (thickness 1.065) (material "FR4") (epsilon_r 4.6) (loss_tangent 0.02))
\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))
\t\t\t(layer "dielectric 3" (type "prepreg") (color "FR4 natural") (thickness 0.2104) (material "7628 RC58%") (epsilon_r 4.6) (loss_tangent 0.02))
\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))
\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))
\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))
\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))
\t\t\t(copper_finish "HASL lead free")
\t\t\t(dielectric_constraints yes)
\t\t)
"""


def add_stackup() -> None:
    text = BOARD_PATH.read_text(encoding="utf-8")
    if "(stackup" in text:
        return
    marker = "\t(setup\n"
    if marker not in text:
        raise RuntimeError("setup section not found")
    text = text.replace(marker, marker + STACKUP, 1)
    BOARD_PATH.write_text(text, encoding="utf-8", newline="\n")
    print("stackup: JLCPCB 4-layer 1.6 mm")


def add_zone(board: pcbnew.BOARD, net, layer) -> pcbnew.ZONE:
    zone = pcbnew.ZONE(board)
    zone.SetLayer(layer)
    zone.SetNet(net)
    zone.SetLocalClearance(MM(0.2))
    zone.SetMinThickness(MM(0.25))
    zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    zone.SetThermalReliefGap(MM(0.3))
    zone.SetThermalReliefSpokeWidth(MM(0.3))
    outline = zone.Outline()
    outline.NewOutline()
    for x, y in ((0.5, 0.5), (79.5, 0.5), (79.5, 59.5), (0.5, 59.5)):
        outline.Append(V(x, y))
    board.Add(zone)
    return zone


def finish(board: pcbnew.BOARD) -> None:
    gnd = board.FindNet("GND")
    vmcu = board.FindNet("VMCU")
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu):
        add_zone(board, gnd, layer)
    if vmcu is not None:
        add_zone(board, vmcu, pcbnew.In2_Cu)

    for x, y in ((3, 3), (77, 3), (3, 57), (77, 57), (40, 2), (40, 58), (2, 30), (78, 30)):
        via = pcbnew.PCB_VIA(board)
        via.SetPosition(V(x, y))
        via.SetWidth(MM(0.45))
        via.SetDrill(MM(0.2))
        via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        via.SetNet(gnd)
        board.Add(via)

    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    print("zones:", len(board.Zones()), "stitching vias: 8")


def route(board: pcbnew.BOARD, passes: int) -> None:
    DSN_PATH.parent.mkdir(parents=True, exist_ok=True)
    if not pcbnew.ExportSpecctraDSN(board, str(DSN_PATH)):
        raise RuntimeError("DSN export failed")
    command = [str(FREEROUTING), "-de", str(DSN_PATH), "-do", str(SES_PATH), "-mp", str(passes)]
    print("routing:", " ".join(command))
    result = subprocess.run(command, capture_output=True, text=True)
    print((result.stdout or "")[-1200:])
    if result.returncode != 0:
        raise RuntimeError(f"freerouting failed: {result.returncode}")
    if not pcbnew.ImportSpecctraSES(board, str(SES_PATH)):
        raise RuntimeError("SES import failed")
    pcbnew.SaveBoard(str(BOARD_PATH), board)
    print("routed:", len(list(board.GetTracks())), "tracks")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--route", action="store_true")
    parser.add_argument("--passes", type=int, default=20)
    args = parser.parse_args()
    board = build_board()
    save(board)
    add_stackup()
    board = pcbnew.LoadBoard(str(BOARD_PATH))
    if args.route:
        route(board, args.passes)
        finish(board)
        save(board)
        board = pcbnew.LoadBoard(str(BOARD_PATH))
    missing = [fp.GetReference() for fp in board.GetFootprints() if fp.Models().size() == 0]
    print("footprints without 3D model:", missing or "none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
