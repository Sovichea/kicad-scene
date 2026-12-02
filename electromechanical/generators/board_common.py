"""Deterministic KiCad board builder used by the electromechanical patterns.

Run this module with KiCad's bundled Python, which provides ``pcbnew``::

    "C:/Program Files/KiCad/10.0/bin/python.exe" pattern_generator.py

The builder only writes native ``.kicad_pcb`` files.  It does not replace the
scene engine and it does not generate STEP directly; KiCad's own exporter is
used for that.
"""

from __future__ import annotations

import math
from pathlib import Path

import pcbnew

MM = pcbnew.FromMM
V = pcbnew.VECTOR2I_MM

FOOTPRINT_ROOT = Path(r"C:/Program Files/KiCad/10.0/share/kicad/footprints")
if not FOOTPRINT_ROOT.is_dir():
    import os

    for base in (
        Path(os.environ.get("KICAD10_FOOTPRINT_DIR", "")),
        Path(r"C:/Program Files/KiCad/9.0/share/kicad/footprints"),
        Path("/usr/share/kicad/footprints"),
    ):
        if base.is_dir():
            FOOTPRINT_ROOT = base
            break


def _stackup_text(copper_layers: int) -> str:
    if copper_layers == 2:
        dielectric = 1.51
        inner = ""
        core = dielectric
    elif copper_layers == 4:
        inner = (
            '\t\t\t(layer "dielectric 1" (type "prepreg") (color "FR4 natural") (thickness 0.2) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))\n'
            '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))\n'
            '\t\t\t(layer "dielectric 2" (type "core") (color "FR4 natural") (thickness 1.07) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))\n'
            '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))\n'
            '\t\t\t(layer "dielectric 3" (type "prepreg") (color "FR4 natural") (thickness 0.2) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))\n'
        )
        core = 1.07
    else:
        raise ValueError("only 2- and 4-layer stackups are generated")
    return (
        "\t\t(stackup\n"
        '\t\t\t(layer "F.SilkS" (type "Top Silk Screen"))\n'
        '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))\n'
        '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))\n'
        '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))\n'
        + (inner if copper_layers == 4 else
           f'\t\t\t(layer "dielectric 1" (type "core") (color "FR4 natural") (thickness {core}) (material "FR4") (epsilon_r 4.4) (loss_tangent 0.02))\n')
        + '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))\n'
        '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))\n'
        '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))\n'
        '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen"))\n'
        '\t\t\t(copper_finish "HASL lead free")\n'
        '\t\t\t(dielectric_constraints yes)\n'
        "\t\t)\n"
    )


class BoardBuilder:
    def __init__(self, project: str, path: Path, copper_layers: int = 2, thickness_mm: float = 1.6):
        self.project = project
        self.path = Path(path)
        self.copper_layers = copper_layers
        self.thickness_mm = thickness_mm
        self.board = pcbnew.BOARD()
        self.board.SetCopperLayerCount(copper_layers)
        self.board.SetFileName(str(self.path))
        self.nets: dict[str, pcbnew.NETINFO_ITEM] = {}
        self.net_names: dict[int, str] = {}
        self.footprints: dict[str, pcbnew.FOOTPRINT] = {}
        settings = self.board.GetDesignSettings()
        settings.m_MinClearance = MM(0.15)
        settings.m_TrackMinWidth = MM(0.15)
        settings.m_ViasMinSize = MM(0.45)
        settings.m_MinThroughDrill = MM(0.2)
        settings.m_HoleClearance = MM(0.25)
        settings.m_HoleToHoleMin = MM(0.25)
        settings.m_CopperEdgeClearance = MM(0.3)
        try:
            default = self.board.GetAllNetClasses()["Default"]
            default.SetClearance(MM(0.15))
            default.SetTrackWidth(MM(0.2))
            default.SetViaDiameter(MM(0.6))
            default.SetViaDrill(MM(0.3))
        except Exception:
            pass
        title = self.board.GetTitleBlock()
        title.SetTitle(project)
        title.SetRevision("1.0")
        title.SetDate("2026-12-02")
        try:
            title.SetComment(0, "Electromechanical pattern; native KiCad geometry")
        except Exception:
            pass

    def net(self, name: str) -> pcbnew.NETINFO_ITEM:
        if name not in self.nets:
            item = pcbnew.NETINFO_ITEM(self.board, name)
            self.board.Add(item)
            self.nets[name] = item
            self.net_names[item.GetNetCode()] = name
        return self.nets[name]

    def add_outline(self, width: float, height: float, origin: tuple[float, float] = (0.0, 0.0), corner_radius: float = 0.0) -> None:
        ox, oy = origin
        points = [(ox, oy), (ox + width, oy), (ox + width, oy + height), (ox, oy + height)]
        for index, start in enumerate(points):
            end = points[(index + 1) % len(points)]
            shape = pcbnew.PCB_SHAPE(self.board)
            shape.SetShape(pcbnew.SHAPE_T_SEGMENT)
            shape.SetStart(V(*start))
            shape.SetEnd(V(*end))
            shape.SetLayer(pcbnew.Edge_Cuts)
            shape.SetWidth(MM(0.1))
            self.board.Add(shape)

    def footprint(self, library: str, name: str, ref: str, value: str, x: float, y: float,
                  rotation: float = 0.0, pad_nets: dict[str, str | None] | None = None,
                  hide_text: bool = True, flip: bool = False) -> pcbnew.FOOTPRINT:
        fp = pcbnew.FootprintLoad(str(FOOTPRINT_ROOT / f"{library}.pretty"), name)
        if fp is None:
            raise RuntimeError(f"cannot load footprint {library}:{name}")
        fp.SetReference(ref)
        fp.SetValue(value)
        fp.SetPosition(V(x, y))
        fp.SetOrientationDegrees(rotation)
        self.board.Add(fp)
        if flip:
            # Flipping must happen after the footprint belongs to a board in
            # the current pcbnew binding; SetLayerAndFlip crashes there.
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_TOP_BOTTOM)
        if hide_text:
            fp.Reference().SetVisible(False)
            fp.Value().SetVisible(False)
        else:
            fp.Reference().SetTextSize(V(0.8, 0.8))
            fp.Reference().SetTextThickness(MM(0.12))
            fp.Value().SetTextSize(V(0.8, 0.8))
            fp.Value().SetTextThickness(MM(0.12))
        if pad_nets:
            for pad in fp.Pads():
                number = pad.GetPadName()
                if number in pad_nets and pad_nets[number]:
                    pad.SetNet(self.net(pad_nets[number]))  # type: ignore[arg-type]
        self.footprints[ref] = fp
        return fp

    def track(self, net: str, layer: int, width: float, points: list[tuple[float, float]]) -> None:
        net_item = self.net(net)
        for start, end in zip(points, points[1:]):
            track = pcbnew.PCB_TRACK(self.board)
            track.SetStart(V(*start))
            track.SetEnd(V(*end))
            track.SetWidth(MM(width))
            track.SetLayer(layer)
            track.SetNet(net_item)
            self.board.Add(track)

    def via(self, net: str, x: float, y: float, drill: float = 0.3, diameter: float = 0.6,
            start: int = pcbnew.F_Cu, end: int = pcbnew.B_Cu) -> None:
        via = pcbnew.PCB_VIA(self.board)
        via.SetPosition(V(x, y))
        via.SetWidth(MM(diameter))
        via.SetDrill(MM(drill))
        via.SetLayerPair(start, end)
        via.SetViaType(pcbnew.VIATYPE_THROUGH)
        via.SetNet(self.net(net))
        self.board.Add(via)

    def zone(self, net: str, layer: int, outline: list[tuple[float, float]],
             holes: list[list[tuple[float, float]]] | None = None,
             clearance: float = 0.2, min_thickness: float = 0.25,
             fill: bool = False) -> pcbnew.ZONE:
        zone = pcbnew.ZONE(self.board)
        zone.SetLayer(layer)
        zone.SetNet(self.net(net))
        zone.SetLocalClearance(MM(clearance))
        zone.SetMinThickness(MM(min_thickness))
        zone.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        zone.SetThermalReliefGap(MM(0.3))
        zone.SetThermalReliefSpokeWidth(MM(0.3))
        poly = zone.Outline()
        poly.NewOutline()
        for point in outline:
            poly.Append(V(*point))
        for hole_points in holes or []:
            index = poly.NewHole(0)
            hole = poly.Hole(0, index)
            for point in hole_points:
                hole.Append(V(*point))
        self.board.Add(zone)
        if fill:
            pcbnew.ZONE_FILLER(self.board).Fill(self.board.Zones())
        return zone

    def mounting_hole(self, x: float, y: float, diameter: float = 2.5, ref: str | None = None) -> pcbnew.FOOTPRINT:
        ref = ref or f"H{len(self.footprints) + 1}"
        size = "2.5mm" if abs(diameter - 2.5) < 1e-6 else f"{diameter:g}mm"
        fp = self.footprint("MountingHole", f"MountingHole_{size}", ref, "MountingHole", x, y)
        fp.Reference().SetVisible(False)
        return fp

    def fiducial(self, x: float, y: float, ref: str) -> pcbnew.FOOTPRINT:
        return self.footprint("Fiducial", "Fiducial_0.5mm_Mask1mm", ref, "Fiducial", x, y)

    def text(self, text: str, x: float, y: float, layer: int = pcbnew.F_SilkS, size: float = 1.0,
             angle: float = 0.0) -> None:
        item = pcbnew.PCB_TEXT(self.board)
        item.SetText(text)
        item.SetPosition(V(x, y))
        item.SetLayer(layer)
        item.SetTextSize(V(size, size))
        item.SetTextThickness(MM(0.15))
        item.SetTextAngle(pcbnew.EDA_ANGLE(angle, pcbnew.DEGREES_T))
        self.board.Add(item)

    def fill(self) -> None:
        pcbnew.ZONE_FILLER(self.board).Fill(self.board.Zones())

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        pcbnew.SaveBoard(str(self.path), self.board)
        text = self.path.read_text(encoding="utf-8")
        if "(stackup" not in text:
            marker = "\t(setup\n"
            if marker in text:
                text = text.replace(marker, marker + _stackup_text(self.copper_layers), 1)
                self.path.write_text(text, encoding="utf-8", newline="\n")
        print(f"saved {self.path} ({len(list(self.board.GetFootprints()))} footprints, "
              f"{len(list(self.board.GetTracks()))} tracks/vias, {len(self.board.Zones())} zones)")


def line_length(points: list[tuple[float, float]]) -> float:
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))
