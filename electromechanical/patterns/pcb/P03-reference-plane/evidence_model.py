"""Standalone P03 openEMS model builder (kept separate for a clean test)."""

from __future__ import annotations

import math
import os
from pathlib import Path

import numpy as np
from CSXCAD import ContinuousStructure
from openEMS import openEMS
from openEMS.physical_constants import EPS0

F_MAX = 6e9
ER = 4.4
LOSS_TANGENT = 0.02


def _bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def build(board, sim_path: Path, resolution_um: int, margin_um: float = 3000.0,
          pml_layers: int = 8, z_margin_um: float = 3000.0):
    rf = next(zone for zone in board.zones if zone.net == "RF" and zone.layer == "F.Cu")
    gnd = next(zone for zone in board.zones if zone.net == "GND" and zone.layer == "B.Cu")
    rx0, ry0, rx1, ry1 = _bbox(rf.outline)
    gx0, gy0, gx1, gy1 = _bbox(gnd.outline)
    bx0, by0, bx1, by1 = _bbox(board.outline)
    holes = [_bbox(hole) for hole in gnd.holes]
    h = board.dielectric_height("F.Cu", "B.Cu")

    cx = (bx0 + bx1) / 2
    cy = (by0 + by1) / 2

    def cxmm(value):
        return (value - cx) * 1000.0

    def cymm(value):
        return (value - cy) * 1000.0

    line_x0, line_x1 = cxmm(rx0), cxmm(rx1)
    line_y0, line_y1 = cymm(ry0), cymm(ry1)
    gnd_x0, gnd_x1 = cxmm(gx0), cxmm(gx1)
    gnd_y0, gnd_y1 = cymm(gy0), cymm(gy1)
    board_w = (by1 - by0) * 1000.0
    line_w = line_y1 - line_y0
    h_um = h * 1000.0

    FDTD = openEMS(EndCriteria=1e-3)
    FDTD.SetNumberOfTimeSteps(25000)
    FDTD.SetGaussExcite(F_MAX / 2, F_MAX / 2)
    # The ground plane must be inside the domain, not on a PEC boundary.
    # Otherwise the boundary shorts the slot and the two variants cannot
    # differ.
    boundary = f"PML_{int(pml_layers)}"
    FDTD.SetBoundaryCond([boundary, boundary, "MUR", "MUR", "MUR", "MUR"])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(1e-6)

    edge_res = max(30.0, resolution_um / 4)
    edge_mesh = np.array([-1 / 3, 2 / 3]) * edge_res
    x_min = min(line_x0, gnd_x0, -board_w / 2) - margin_um
    x_max = max(line_x1, gnd_x1, board_w / 2) + margin_um
    y_min = min(gnd_y0, -board_w / 2) - margin_um
    y_max = max(gnd_y1, board_w / 2) + margin_um
    mesh.AddLine("x", [x_min, x_max, line_x0, line_x1])
    mesh.SmoothMeshLines("x", resolution_um, ratio=1.5)
    mesh.AddLine("y", [y_min, y_max, 0])
    mesh.AddLine("y", line_w / 2 + edge_mesh)
    mesh.AddLine("y", board_w / 2)
    mesh.SmoothMeshLines("y", max(50.0, resolution_um / 4), ratio=1.5)
    ypos = mesh.GetLines("y")
    mesh.AddLine("y", -ypos[ypos > 0])
    copper = 35.0
    mesh.AddLine("z", [-z_margin_um, -copper, 0, h_um, h_um + z_margin_um])
    mesh.SmoothMeshLines("z", resolution_um, ratio=1.5)

    substrate = CSX.AddMaterial("FR4", epsilon=ER, kappa=2 * math.pi * F_MAX * EPS0 * ER * LOSS_TANGENT)
    substrate.AddBox([line_x0, -board_w / 2, 0], [line_x1, board_w / 2, h_um])
    ground = CSX.AddMetal("ground")
    if not holes:
        ground.AddBox([gnd_x0, gnd_y0, -copper], [gnd_x1, gnd_y1, 0])
    else:
        hx0, hy0, hx1, hy1 = holes[0]
        hx0, hx1 = cxmm(hx0), cxmm(hx1)
        hy0, hy1 = cymm(hy0), cymm(hy1)
        ground.AddBox([gnd_x0, gnd_y0, -copper], [hx0, gnd_y1, 0])
        ground.AddBox([hx1, gnd_y0, -copper], [gnd_x1, gnd_y1, 0])
        ground.AddBox([hx0, gnd_y0, -copper], [hx1, hy0, 0])
        ground.AddBox([hx0, hy1, -copper], [hx1, gnd_y1, 0])
    line = CSX.AddMetal("signal")
    line.AddBox([line_x0, line_y0, h_um - copper], [line_x1, line_y1, h_um])

    port1 = FDTD.AddMSLPort(1, line, [line_x0, line_y0, h_um], [0, line_y1, 0], "x", "z",
                            excite=-1, FeedShift=10 * resolution_um,
                            MeasPlaneShift=(line_x1 - line_x0) / 3, priority=10)
    port2 = FDTD.AddMSLPort(2, line, [line_x1, line_y0, h_um], [0, line_y1, 0], "x", "z",
                            MeasPlaneShift=(line_x1 - line_x0) / 3, priority=10)
    FDTD.Run(str(sim_path), cleanup=False)
    f = np.linspace(1e9, F_MAX, 701)
    for port in (port1, port2):
        port.CalcPort(str(sim_path), f, ref_impedance=50)
    s11 = port1.uf_ref / port1.uf_inc
    s21 = port2.uf_ref / port1.uf_inc
    return f, s11, s21, {
        "line_x_mm": [line_x0 / 1000, line_x1 / 1000],
        "line_y_mm": [line_y0 / 1000, line_y1 / 1000],
        "slot_mm": [cxmm(holes[0][0]) / 1000, cymm(holes[0][1]) / 1000,
                    cxmm(holes[0][2]) / 1000, cymm(holes[0][3]) / 1000] if holes else None,
        "substrate_height_mm": h,
        "resolution_um": resolution_um,
        "margin_um": margin_um,
        "pml_layers": pml_layers,
        "z_margin_um": z_margin_um,
    }
