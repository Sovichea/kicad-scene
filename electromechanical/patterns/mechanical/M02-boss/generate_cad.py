"""Generate the M02 mounting-boss coupon in FreeCAD.

The insert assumption is a 4.2 mm hole, 6.5 mm deep, for an M2.5 heat-set
insert with a boss outside diameter of at least 10 mm.  The manufacturer
requirement must be checked for the exact insert before production.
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

BASE = 30.0
BASE_H = 4.0
BOSS_D = 10.0
HOLE_D = 4.2
BOSS_H = 10.0
FILLET = 2.0


def boss(fillet: float):
    base = Part.makeBox(BASE, BASE, BASE_H, App.Vector(-BASE / 2, -BASE / 2, 0))
    outer = Part.makeCylinder(BOSS_D / 2, BOSS_H, App.Vector(0, 0, BASE_H))
    solid = base.fuse(outer)
    if fillet > 0.05:
        edges = [
            edge for edge in solid.Edges
            if abs(edge.CenterOfMass.z - BASE_H) < 1e-5
            and abs(edge.CenterOfMass.x) < 1e-5
            and abs(edge.CenterOfMass.y) < 1e-5
        ]
        if edges:
            try:
                solid = solid.makeFillet(fillet, edges)
            except Exception as exc:
                print("fillet skipped:", exc)
    hole = Part.makeCylinder(HOLE_D / 2, BOSS_H + 0.1, App.Vector(0, 0, BASE_H - 0.05))
    return solid.cut(hole)


def main() -> int:
    summary = {"schema": "em-cad/1", "pattern": "M02", "units": "mm", "parts": {}}
    for name, fillet in (("unsupported", 0.0), ("reinforced", FILLET)):
        part = boss(fillet)
        step = OUT / f"m02_boss_{name}.step"
        stl = OUT / f"m02_boss_{name}.stl"
        part.exportStep(str(step))
        part.exportStl(str(stl))
        summary["parts"][name] = {
            "root_fillet_mm": fillet,
            "step": str(step.relative_to(HERE)),
            "stl": str(stl.relative_to(HERE)),
            "volume_mm3": part.Volume,
            "bbox_mm": [part.BoundBox.XLength, part.BoundBox.YLength, part.BoundBox.ZLength],
        }
    summary["insert_assumption"] = {
        "thread": "M2.5",
        "hole_diameter_mm": HOLE_D,
        "hole_depth_mm": 6.5,
        "boss_outer_diameter_mm": BOSS_D,
        "source": "SPIROL insert hole guidance; verify the exact insert datasheet",
    }
    (OUT / "m02_cad.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


try:
    main()
except Exception:
    traceback.print_exc()
    raise
