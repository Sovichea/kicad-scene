"""Small nonlinear plane-stress cantilever check for M01.

This is the mesh and solver harness used by the contact model.  It is kept
separate so the analytical limit can be checked before contact is enabled.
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
NX, NY = 30, 3
DELTA = 1.5


def mesh():
    nodes = {}
    nid = 1
    for j in range(NY + 1):
        for i in range(NX + 1):
            nodes[(i, j)] = nid
            nid += 1
    coords = {}
    for (i, j), n in nodes.items():
        coords[n] = (i * L / NX, j * T / NY)
    elements = {}
    eid = 1
    for j in range(NY):
        for i in range(NX):
            elements[eid] = (nodes[(i, j)], nodes[(i + 1, j)], nodes[(i + 1, j + 1)], nodes[(i, j + 1)])
            eid += 1
    return nodes, coords, elements


def write_inp(path: Path, contact: bool = False):
    nodes, coords, elements = mesh()
    lines = ["*NODE"]
    for n, (x, y) in coords.items():
        lines.append(f"{n}, {x:.9g}, {y:.9g}, 0.0")
    lines.append("*ELEMENT, TYPE=CPE4, ELSET=EALL")
    for e, conn in elements.items():
        lines.append(f"{e}, {', '.join(str(v) for v in conn)}")
    fixed = [nodes[(0, j)] for j in range(NY + 1)]
    tip = [nodes[(NX, j)] for j in range(NY + 1)]
    lines.append("*NSET, NSET=FIX")
    lines.extend(str(n) for n in fixed)
    lines.append("*NSET, NSET=TIP")
    lines.extend(str(n) for n in tip)
    lines += ["*MATERIAL, NAME=PETG", "*ELASTIC", f"{E}, {NU}",
              "*SOLID SECTION, ELSET=EALL, MATERIAL=PETG", f"{B}",
              "*STEP, NLGEOM=YES, INC=200", "*STATIC", "0.05, 1.0",
              "*BOUNDARY", "FIX, 1, 2", "TIP, 2, 2, -1.5",
              "*NODE PRINT, NSET=FIX", "RF", "*NODE PRINT, NSET=TIP", "U",
              "*EL PRINT, ELSET=EALL", "E", "*END STEP"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return fixed, tip, elements


def main() -> int:
    ccx = discover_executable("ccx")
    if ccx is None:
        raise SystemExit("CalculiX ccx not found")
    out = HERE / "fea"
    out.mkdir(parents=True, exist_ok=True)
    fixed, tip, elements = write_inp(out / "m01_beam.inp")
    result = subprocess.run([str(ccx), "-i", "m01_beam"], cwd=out, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        raise SystemExit(result.stdout[-1000:] + result.stderr[-1000:])
    dat = (out / "m01_beam.dat").read_text(encoding="utf-8", errors="replace")
    (out / "m01_beam.log").write_text(result.stdout + "\n" + dat, encoding="utf-8")
    print(dat[-4000:])
    # Analytical small-deflection values.
    I = B * T**3 / 12
    force = 3 * E * I * DELTA / L**3
    strain = 3 * T * DELTA / (2 * L**2)
    print(f"analytical force={force:.6f} N, root strain={strain:.6f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
