"""Axisymmetric axial-load FE for the M02 mounting boss.

Gmsh meshes the actual revolved profile.  CalculiX solves CAX3 elements with a
bonded insert approximation: the pull-out load is distributed over the hole
wall.  This is not a thread or insert-retention model.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from em_toolchain import discover_executable  # noqa: E402

E = 2000.0
NU = 0.35
LOAD_N = 50.0
BASE_R = 15.0
BASE_H = 4.0
BOSS_R = 5.0
HOLE_R = 2.1
BOSS_TOP = 14.0
FILLET = 2.0
OUT = HERE / "fea"


def profile_geo(path: Path, fillet: float, mesh_size: float) -> None:
    points = [
        (1, 0.0, 0.0),
        (2, BASE_R, 0.0),
        (3, BASE_R, BASE_H),
    ]
    if fillet > 0.05:
        points += [
            (4, BOSS_R + fillet, BASE_H),
            (11, BOSS_R + fillet * 0.5, BASE_H + fillet * 0.134),
            (12, BOSS_R + fillet * 0.134, BASE_H + fillet * 0.5),
            (5, BOSS_R, BASE_H + fillet),
        ]
    else:
        points += [(4, BOSS_R, BASE_H)]
    points += [
        (6, BOSS_R, BOSS_TOP),
        (7, HOLE_R, BOSS_TOP),
        (8, HOLE_R, BASE_H),
        (10, 0.0, BASE_H),
    ]
    lines = [f"Point({i}) = {{{x}, {y}, 0, {mesh_size}}};" for i, x, y in points]
    if fillet > 0.05:
        lines += [
            "Line(1) = {1, 2};",
            "Line(2) = {2, 3};",
            "Line(3) = {3, 4};",
            "Line(4) = {4, 11};",
            "Line(5) = {11, 12};",
            "Line(6) = {12, 5};",
            "Line(7) = {5, 6};",
            "Line(8) = {6, 7};",
            "Line(9) = {7, 8};",
            "Line(10) = {8, 10};",
            "Line(11) = {10, 1};",
        ]
        loop = list(range(1, 12))
        top, hole = 8, 9
    else:
        lines += [
            "Line(1) = {1, 2};",
            "Line(2) = {2, 3};",
            "Line(3) = {3, 4};",
            "Line(4) = {4, 6};",
            "Line(5) = {6, 7};",
            "Line(6) = {7, 8};",
            "Line(7) = {8, 10};",
            "Line(8) = {10, 1};",
        ]
        loop = list(range(1, 9))
        top, hole = 5, 6
    lines += [
        "Curve Loop(1) = {" + ", ".join(str(v) for v in loop) + "};",
        "Plane Surface(1) = {1};",
        'Physical Curve("BASE") = {1};',
        f'Physical Curve("HOLE") = {{{hole}}};',
        f'Physical Curve("TOP") = {{{top}}};',
        'Physical Surface("PROFILE") = {1};',
        f"Mesh.CharacteristicLengthMax = {mesh_size};",
        "Mesh 2;",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def extract_groups(inp: Path) -> dict[str, set[int]]:
    text = inp.read_text(encoding="utf-8", errors="replace")
    groups = {}
    for name in ("BASE", "HOLE", "TOP"):
        match = re.search(rf"\*ELSET,ELSET={name}\n(.*?)(?=\n\*|\Z)", text, re.S)
        if not match:
            continue
        ids = {int(value) for value in re.findall(r"\d+", match.group(1))}
        groups[name] = ids
    # Map line element ids to their node connectivity.
    line_nodes: dict[int, tuple[int, ...]] = {}
    block = re.search(r"\*ELEMENT, type=T3D2, ELSET=Line1\n(.*?)(?=\n\*|\Z)", text, re.S)
    all_lines = re.findall(r"\*ELEMENT, type=T3D2, ELSET=Line\d+\n(.*?)(?=\n\*|\Z)", text, re.S)
    for chunk in all_lines:
        for line in chunk.strip().splitlines():
            values = [int(v) for v in re.findall(r"\d+", line)]
            if len(values) >= 3:
                line_nodes[values[0]] = tuple(values[1:])
    nodesets = {}
    for name, ids in groups.items():
        nodes = set()
        for eid in ids:
            nodes.update(line_nodes.get(eid, ()))
        nodesets[name] = sorted(nodes)
    return nodesets


def postprocess(inp: Path, out: Path, fillet: float, mesh_size: float) -> dict:
    text = inp.read_text(encoding="utf-8", errors="replace")
    nodesets = extract_groups(inp)
    # Keep only the CAX3 surface block.
    surface = re.search(r"(\*ELEMENT, type=CPS3, ELSET=Surface1\n.*?)(?=\n\*|\Z)", text, re.S)
    if not surface:
        raise RuntimeError("CPS3 element block not found")
    node_block = re.search(r"(\*NODE\n.*?)(?=\n\*|\Z)", text, re.S)
    if not node_block:
        raise RuntimeError("node block not found")
    body = node_block.group(1).replace("CPS3", "CAX3")
    body += "\n" + surface.group(1).replace("CPS3", "CAX3")
    body += "\n*NSET, NSET=BASE\n" + "\n".join(str(n) for n in nodesets.get("BASE", []))
    body += "\n*NSET, NSET=HOLE\n" + "\n".join(str(n) for n in nodesets.get("HOLE", []))
    body += "\n*NSET, NSET=TOP\n" + "\n".join(str(n) for n in nodesets.get("TOP", []))
    body += (
        "\n*MATERIAL, NAME=PETG\n*ELASTIC\n"
        f"{E}, {NU}\n*SOLID SECTION, ELSET=Surface1, MATERIAL=PETG\n"
        "*STEP, NLGEOM=NO, INC=100\n*STATIC\n1.0, 1.0\n"
        "*BOUNDARY\nBASE, 2, 2\n"
        "*CLOAD\n"
    )
    hole = nodesets.get("HOLE", [])
    if not hole:
        raise RuntimeError("hole node set is empty")
    force = -LOAD_N / len(hole)
    body += "\n".join(f"{n}, 2, {force:.9g}" for n in hole)
    body += "\n*NODE PRINT, NSET=TOP\nU, RF\n*EL PRINT, ELSET=Surface1\nS, E\n*END STEP\n"
    out.write_text(body, encoding="utf-8")
    return {"mesh_size_mm": mesh_size, "nodes": len(nodesets.get("BASE", [])), "hole_nodes": len(hole)}


def main() -> int:
    gmsh = discover_executable("gmsh")
    ccx = discover_executable("ccx")
    if gmsh is None or ccx is None:
        raise SystemExit("gmsh and ccx are required")
    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "em-evidence/1",
        "pattern": "M02",
        "evidence_class": "simulation_with_assumed_material",
        "solver": {"name": "CalculiX", "version": "2.22", "mesh": "Gmsh 4.15"},
        "material": {"name": "PETG bulk estimate", "E_mpa": E, "nu": NU},
        "load": {
            "axial_pullout_n": LOAD_N,
            "lateral_n": 50.0,
            "insert_model": "bonded hole-wall load, not a thread model",
        },
        "variants": {},
    }
    for name, fillet in (("unsupported", 0.0), ("reinforced", FILLET)):
        result["variants"][name] = {}
        for mesh_size in (0.8, 0.5):
            stem = f"m02_{name}_{str(mesh_size).replace('.', 'p')}"
            geo = OUT / f"{stem}.geo"
            inp = OUT / f"{stem}.inp"
            profile_geo(geo, fillet, mesh_size)
            proc = subprocess.run([str(gmsh), geo.name, "-2", "-format", "inp", "-o", inp.name],
                                  cwd=OUT, capture_output=True, text=True, timeout=300)
            if proc.returncode != 0:
                raise RuntimeError(proc.stdout[-1000:] + proc.stderr[-1000:])
            final = OUT / f"{stem}_ccx.inp"
            info = postprocess(inp, final, fillet, mesh_size)
            proc = subprocess.run([str(ccx), "-i", final.stem], cwd=OUT, capture_output=True, text=True, timeout=600)
            if proc.returncode != 0:
                raise RuntimeError(proc.stdout[-1500:] + proc.stderr[-1500:])
            dat = final.with_suffix(".dat")
            text = dat.read_text(encoding="utf-8", errors="replace")
            # Displacement of the top nodes in z, and peak von Mises stress.
            u_match = re.search(r"displacements \(vx,vy,vz\) for set TOP and time  0.1000000E\+01\n\n(.*?)(?=\n\s*\n)", text, re.S)
            displacements = []
            radial = []
            if u_match:
                for line in u_match.group(1).splitlines():
                    values = [float(v) for v in line.split()]
                    if len(values) >= 3:
                        radial.append(values[1])
                        displacements.append(values[2])
            s_match = re.search(r"stresses \(elem, integ\.pnt\.,sxx,syy,szz,sxy,sxz,syz\) for set SURFACE1 and time  0.1000000E\+01\n\n(.*?)(?=\n\s*\n)", text, re.S)
            stresses = []
            if s_match:
                for line in s_match.group(1).splitlines():
                    values = [float(v) for v in line.split()]
                    if len(values) >= 8:
                        sxx, syy, szz, sxy, sxz, syz = values[2:8]
                        mises = ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2
                                 + 3 * (sxy ** 2 + sxz ** 2 + syz ** 2)) ** 0.5 / (2 ** 0.5)
                        stresses.append(mises)
            ordered = sorted(stresses)
            result["variants"][name][str(mesh_size)] = {
                **info,
                "top_axial_displacement_mm": displacements,
                "top_radial_displacement_mm": radial,
                "mean_top_axial_displacement_mm": (
                    sum(displacements) / len(displacements) if displacements else None
                ),
                "mean_top_radial_displacement_mm": (
                    sum(radial) / len(radial) if radial else None
                ),
                "max_von_mises_mpa": max(stresses) if stresses else None,
                "p99_von_mises_mpa": (
                    ordered[int(0.99 * (len(ordered) - 1))] if ordered else None
                ),
            }
    result["status"] = "axial_complete_lateral_pending"
    (HERE / "evidence").mkdir(exist_ok=True)
    (HERE / "evidence" / "m02_fea.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
