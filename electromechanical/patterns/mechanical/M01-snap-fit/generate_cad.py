"""Generate the M01 cantilever snap-fit coupon in FreeCAD.

Run with:

    "C:/Program Files/FreeCAD 1.1/bin/freecadcmd.exe" generate_cad.py

The CAD is a coupon, not a production enclosure.  The beam root and hook are
actual solids; the FE model uses the same beam length, thickness and root
fillet in a 2D plane-stress idealisation.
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

PARAMS = {
    "recommended": {"length": 30.0, "thickness": 1.5, "width": 8.0, "root_fillet": 0.5, "undercut": 1.5},
    "counterexample": {"length": 12.0, "thickness": 2.5, "width": 8.0, "root_fillet": 0.1, "undercut": 1.5},
}


def rounded_beam(length: float, thickness: float, width: float, fillet: float):
    solid = Part.makeBox(length, width, thickness)
    if fillet > 0.05:
        # Fillet the two root edges that run across the beam width, not the
        # vertical side edges of the coupon.
        edges = [
            edge for edge in solid.Edges
            if abs(edge.CenterOfMass.x) < 1e-6 and abs(edge.Length - width) < 1e-4
        ]
        if edges:
            try:
                solid = solid.makeFillet(fillet, edges)
            except Exception as exc:
                print("fillet skipped:", exc)
    return solid


def latch(length: float, thickness: float, width: float, root_fillet: float, undercut: float):
    beam = rounded_beam(length, thickness, width, root_fillet)
    beam.translate(App.Vector(0, 0, 3.0))
    base = Part.makeBox(12.0, width + 4.0, 3.0, App.Vector(-4.0, -2.0, 0.0))
    hook = Part.makeBox(undercut, width, 1.6, App.Vector(length, 0.0, 3.0 + thickness - 1.6))
    return base.fuse(beam).fuse(hook)


def catch(width: float, undercut: float):
    block = Part.makeBox(18.0, width + 8.0, 10.0, App.Vector(-2.0, -4.0, 0.0))
    slot = Part.makeBox(16.0, width + 0.4, 6.0, App.Vector(-1.0, -0.2, 4.0))
    lip = Part.makeBox(undercut + 0.2, width + 0.4, 1.6, App.Vector(0.0, -0.2, 2.6))
    return block.cut(slot).cut(lip)


def main() -> int:
    summary = {"schema": "em-cad/1", "pattern": "M01", "units": "mm", "parts": {}}
    for name, params in PARAMS.items():
        part = latch(**params)
        step = OUT / f"m01_latch_{name}.step"
        stl = OUT / f"m01_latch_{name}.stl"
        part.exportStep(str(step))
        part.exportStl(str(stl))
        summary["parts"][name] = {
            "parameters": params,
            "step": str(step.relative_to(HERE)),
            "stl": str(stl.relative_to(HERE)),
            "volume_mm3": part.Volume,
            "bbox_mm": [part.BoundBox.XLength, part.BoundBox.YLength, part.BoundBox.ZLength],
        }
    mate = catch(PARAMS["recommended"]["width"], PARAMS["recommended"]["undercut"])
    step = OUT / "m01_catch.step"
    stl = OUT / "m01_catch.stl"
    mate.exportStep(str(step))
    mate.exportStl(str(stl))
    summary["parts"]["catch"] = {
        "step": str(step.relative_to(HERE)),
        "stl": str(stl.relative_to(HERE)),
        "volume_mm3": mate.Volume,
        "bbox_mm": [mate.BoundBox.XLength, mate.BoundBox.YLength, mate.BoundBox.ZLength],
    }
    (OUT / "m01_cad.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0


try:
    main()
except Exception:
    traceback.print_exc()
    raise
