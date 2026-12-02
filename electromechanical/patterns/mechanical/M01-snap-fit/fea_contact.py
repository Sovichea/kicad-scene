"""Nonlinear contact model for the M01 snap-fit beam.

The beam is a 2D plane-stress strip with the same length, thickness and
material as the CAD coupon.  A rigid indenter represents the catch lip and is
moved into the beam tip.  The output is the indenter force-displacement curve
and the beam root strain.
"""

from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from em_toolchain import discover_executable  # noqa: E402

E = 2000.0
NU = 0.35
L = 30.0
T = 1.5
B = 8.0
NX, NY = 60, 6
NIX, NIY = 4, 2
X_IND0, X_IND1 = 26.0, 34.0
Y_IND0, Y_IND1 = 1.6, 3.6
GAP = 0.1
STROKE = 0.4


def build_mesh():
    nodes = {}
    coords = {}
    nid = 1
    for j in range(NY + 1):
        for i in range(NX + 1):
            nodes[(i, j)] = nid
            coords[nid] = (i * L / NX, j * T / NY, 0.0)
            nid += 1
    beam_elements = {}
    eid = 1
    for j in range(NY):
        for i in range(NX):
            beam_elements[eid] = (nodes[(i, j)], nodes[(i + 1, j)], nodes[(i + 1, j + 1)], nodes[(i, j + 1)])
            eid += 1
    ind_nodes = {}
    for j in range(NIY + 1):
        for i in range(NIX + 1):
            ind_nodes[(i, j)] = nid
            coords[nid] = (X_IND0 + i * (X_IND1 - X_IND0) / NIX,
                           Y_IND0 + j * (Y_IND1 - Y_IND0) / NIY, 0.0)
            nid += 1
    ind_elements = {}
    for j in range(NIY):
        for i in range(NIX):
            ind_elements[eid] = (ind_nodes[(i, j)], ind_nodes[(i + 1, j)],
                                 ind_nodes[(i + 1, j + 1)], ind_nodes[(i, j + 1)])
            eid += 1
    ref = nid
    coords[ref] = ((X_IND0 + X_IND1) / 2, Y_IND1, 0.0)
    return nodes, coords, beam_elements, ind_nodes, ind_elements, ref


def write_inp(path: Path):
    nodes, coords, beam_elements, ind_nodes, ind_elements, ref = build_mesh()
    fixed = [nodes[(0, j)] for j in range(NY + 1)]
    beam_top = [nodes[(i, NY)] for i in range(NX + 1) if i * L / NX >= 20.0]
    ind_all = list(ind_nodes.values())
    lines = ["*NODE"]
    for n, (x, y, z) in coords.items():
        lines.append(f"{n}, {x:.9g}, {y:.9g}, {z:.9g}")
    lines.append("*ELEMENT, TYPE=CPE4, ELSET=EBEAM")
    for e, conn in beam_elements.items():
        lines.append(f"{e}, {', '.join(str(v) for v in conn)}")
    lines.append("*ELEMENT, TYPE=CPE4, ELSET=EIND")
    for e, conn in ind_elements.items():
        lines.append(f"{e}, {', '.join(str(v) for v in conn)}")
    lines.append("*NSET, NSET=FIX")
    lines.extend(str(n) for n in fixed)
    lines.append("*NSET, NSET=BEAMTOP")
    lines.extend(str(n) for n in beam_top)
    lines.append("*NSET, NSET=IND")
    lines.extend(str(n) for n in ind_all)
    lines.append("*NSET, NSET=REF")
    lines.append(str(ref))
    bottom_elements = [min(ind_elements) + i for i in range(NIX)]
    lines.append("*ELSET, ELSET=INDBOT")
    lines.extend(str(e) for e in bottom_elements)
    lines.append("*MATERIAL, NAME=PETG")
    lines += ["*ELASTIC", f"{E}, {NU}"]
    lines += ["*SOLID SECTION, ELSET=EBEAM, MATERIAL=PETG", f"{B}"]
    lines += ["*MATERIAL, NAME=RIGID", "*ELASTIC", "200000, 0.3",
              "*SOLID SECTION, ELSET=EIND, MATERIAL=RIGID", "1.0"]
    lines += ["*SURFACE INTERACTION, NAME=INT", "*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR", "100",
              "*FRICTION", "0.2, 1000"]
    lines += ["*SURFACE, NAME=BEAMTOP, TYPE=NODE", "BEAMTOP"]
    lines += ["*SURFACE, NAME=INDBOT, TYPE=ELEMENT"]
    lines.extend(f"{e}, S1" for e in bottom_elements)
    lines += ["*CONTACT PAIR, INTERACTION=INT, TYPE=NODE TO SURFACE", "BEAMTOP, INDBOT"]
    lines += ["*STEP, NLGEOM=YES, INC=400", "*STATIC", "0.002, 1.0",
              "*BOUNDARY", "FIX, 1, 2", "IND, 1, 1", f"IND, 2, 2, -{STROKE}",
              "*NODE PRINT, NSET=IND", "RF", "*NODE PRINT, NSET=FIX", "RF",
              "*EL PRINT, ELSET=EBEAM", "E", "*END STEP"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return beam_elements, ind_elements, ref


def main() -> int:
    ccx = discover_executable("ccx")
    if ccx is None:
        raise SystemExit("CalculiX ccx not found")
    out = HERE / "fea"
    out.mkdir(parents=True, exist_ok=True)
    beam_elements, ind_elements, ref = write_inp(out / "m01_contact.inp")
    result = subprocess.run([str(ccx), "-i", "m01_contact"], cwd=out, capture_output=True, text=True, timeout=600)
    (out / "m01_contact.log").write_text(result.stdout + "\n" + result.stderr, encoding="utf-8")
    if result.returncode != 0:
        print(result.stdout[-2000:])
        print(result.stderr[-2000:])
        return 1
    print("contact model finished")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
