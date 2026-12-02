"""Generate the M03 base, lid and obstructed counterexample in FreeCAD.

The board coordinate system is x right, y up, z through the board.  The PCB
STEP is placed with the board centre at (0, 0) and the board bottom at z=8.
"""

from __future__ import annotations

import json
import traceback
from pathlib import Path

import FreeCAD as App
import Part

HERE = Path(__file__).resolve().parent
OUT = HERE / "cad"
OUT.mkdir(parents=True, exist_ok=True)

BOARD_W, BOARD_H, BOARD_T = 50.0, 35.0, 1.6
BASE_W, BASE_H, BASE_T = 58.0, 43.0, 18.0
WALL = 2.0
FLOOR = 3.0
PCB_Z = 8.0
BOSS_OD = 6.0
BOSS_H = PCB_Z - FLOOR - 0.5  # 0.5 mm gasket/clearance under the PCB
HOLE_D = 2.2
MOUNT = [(-19.0, -11.5), (19.0, -11.5), (-19.0, 11.5), (19.0, 11.5)]


def v(x, y, z):
    return App.Vector(x, y, z)


def base(obstructed: bool = False):
    outer = Part.makeBox(BASE_W, BASE_H, BASE_T, v(-BASE_W / 2, -BASE_H / 2, 0))
    inner = Part.makeBox(BASE_W - 2 * WALL, BASE_H - 2 * WALL, BASE_T - FLOOR,
                         v(-BASE_W / 2 + WALL, -BASE_H / 2 + WALL, FLOOR))
    shell = outer.cut(inner)
    for x, y in MOUNT:
        boss = Part.makeCylinder(BOSS_OD / 2, BOSS_H, v(x, y, FLOOR))
        shell = shell.fuse(boss)
    for x, y in MOUNT:
        hole = Part.makeCylinder(HOLE_D / 2, BASE_T + 1, v(x, y, -0.5))
        shell = shell.cut(hole)
    # USB opening in the -X wall.  Enclosure y is centred on the board.
    usb = Part.makeBox(3.0, 10.0, 4.3, v(-BASE_W / 2 - 0.5, -5.0, 8.5))
    shell = shell.cut(usb)
    # SMA opening in the +X wall.  The edge-mount body is deep and extends
    # beyond the board edge, so the opening must clear the full insertion
    # height; otherwise the body collides with the wall above the port.
    sma = Part.makeBox(5.0, 14.0, BASE_T - 3.0, v(BASE_W / 2 - 3.0, -7.0, 4.0))
    shell = shell.cut(sma)
    if obstructed:
        # Deliberate counterexample: a rib in the USB plug insertion path.
        block = Part.makeBox(8.0, 7.0, 5.0, v(-BASE_W / 2 + WALL, -3.5, 8.0))
        shell = shell.fuse(block)
    return shell


def lid():
    shell = Part.makeBox(BASE_W, BASE_H, 3.0, v(-BASE_W / 2, -BASE_H / 2, BASE_T))
    lip = Part.makeBox(BASE_W - 2 * WALL - 0.4, BASE_H - 2 * WALL - 0.4, 1.6,
                       v(-BASE_W / 2 + WALL + 0.2, -BASE_H / 2 + WALL + 0.2, BASE_T - 1.6))
    shell = shell.fuse(lip)
    for x, y in MOUNT:
        hole = Part.makeCylinder(1.4, 4.0, v(x, y, BASE_T - 1.0))
        shell = shell.cut(hole)
        counter = Part.makeCylinder(2.8, 1.6, v(x, y, BASE_T + 1.4))
        shell = shell.cut(counter)
    return shell


def export(shape, stem: str):
    step = OUT / f"{stem}.step"
    stl = OUT / f"{stem}.stl"
    shape.exportStep(str(step))
    shape.exportStl(str(stl))
    return {
        "step": str(step.relative_to(HERE)),
        "stl": str(stl.relative_to(HERE)),
        "volume_mm3": shape.Volume,
        "bbox_mm": [shape.BoundBox.XLength, shape.BoundBox.YLength, shape.BoundBox.ZLength],
    }


def main() -> int:
    summary = {"schema": "em-cad/1", "pattern": "M03", "units": "mm",
               "coordinate_frame": "board centre at (0,0), board bottom at z=8",
               "parts": {}}
    summary["parts"]["base"] = export(base(False), "m03_base")
    summary["parts"]["base_obstructed"] = export(base(True), "m03_base_obstructed")
    summary["parts"]["lid"] = export(lid(), "m03_lid")
    summary["parameters"] = {
        "board_mm": [BOARD_W, BOARD_H, BOARD_T],
        "base_mm": [BASE_W, BASE_H, BASE_T],
        "wall_mm": WALL,
        "floor_mm": FLOOR,
        "pcb_bottom_z_mm": PCB_Z,
        "boss_od_mm": BOSS_OD,
        "boss_height_mm": BOSS_H,
        "mount_holes_mm": MOUNT,
    }
    (OUT / "m03_enclosure.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


try:
    main()
except Exception:
    traceback.print_exc()
    raise
