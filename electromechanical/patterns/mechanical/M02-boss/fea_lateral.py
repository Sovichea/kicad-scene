"""Three-dimensional lateral-load FE for the M02 mounting boss.

Gmsh meshes the actual STEP solid.  CalculiX solves C3D4 elements with a
bonded hole-wall load applied over the insert engagement length.  This is a
structural load-path check, not a thread, pull-out or torque-out model.
"""

from __future__ import annotations

import json
import math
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
MESH_SIZES = (1.2, 0.8)
HOLE_R = 2.1
INSERT_TOP_Z = 10.5
OUT = HERE / "fea"
EVIDENCE = HERE / "evidence" / "m02_fea.json"
CONVERGENCE = {"displacement_percent_max": 5.0, "stress_percent_max": 10.0}


def mesh_step(gmsh: str, step: Path, stem: str, mesh_size: float) -> Path:
    inp = OUT / f"{stem}.inp"
    proc = subprocess.run(
        [gmsh, str(step), "-3", "-format", "inp", "-o", str(inp),
         "-clmax", str(mesh_size)],
        cwd=OUT, capture_output=True, text=True, timeout=600,
    )
    if proc.returncode != 0:
        raise RuntimeError(proc.stdout[-1500:] + proc.stderr[-1500:])
    return inp


def parse_gmsh(inp: Path):
    nodes = {}
    elements = []
    block = None
    for raw in inp.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("*"):
            upper = line.upper()
            if upper.startswith("*NODE"):
                block = "node"
            elif upper.startswith("*ELEMENT") and "TYPE=C3D4" in upper:
                block = "tet"
            else:
                block = None
            continue
        if block == "node":
            values = [value.strip() for value in line.split(",")]
            if len(values) >= 4:
                nodes[int(values[0])] = tuple(float(value) for value in values[1:4])
        elif block == "tet":
            values = [value.strip() for value in line.split(",")]
            if len(values) >= 5:
                elements.append(tuple(int(value) for value in values[:5]))
    return nodes, elements


def write_ccx(stem: Path, nodes, elements) -> dict:
    selected = {
        "BASE": [], "HOLE": [], "TOP": [], "INSERT": [],
    }
    for node, (x, y, z) in nodes.items():
        radius = math.hypot(x, y)
        if z <= 0.01:
            selected["BASE"].append(node)
        if 1.7 <= radius <= 2.5 and 4.0 <= z <= INSERT_TOP_Z:
            selected["HOLE"].append(node)
        if z >= 13.9 and radius <= 5.1:
            selected["TOP"].append(node)
        if 1.7 <= radius <= 2.5 and INSERT_TOP_Z - 0.1 <= z <= INSERT_TOP_Z:
            selected["INSERT"].append(node)
    if not selected["HOLE"]:
        raise RuntimeError("hole node set is empty")
    lines = ["*HEADING", "M02 lateral boss load", "*NODE"]
    for node, (x, y, z) in sorted(nodes.items()):
        lines.append(f"{node}, {x:.9g}, {y:.9g}, {z:.9g}")
    lines.append("*ELEMENT, type=C3D4, ELSET=VOLUME")
    for element in elements:
        lines.append(", ".join(str(value) for value in element))
    for name, values in selected.items():
        lines.append(f"*NSET, NSET={name}")
        lines.extend(str(value) for value in sorted(values))
    lines += [
        "*MATERIAL, NAME=PETG",
        "*ELASTIC",
        f"{E}, {NU}",
        "*SOLID SECTION, ELSET=VOLUME, MATERIAL=PETG",
        "*STEP, NLGEOM=NO, INC=100",
        "*STATIC",
        "1.0, 1.0",
        "*BOUNDARY",
        "BASE, 1, 3",
        "*CLOAD",
    ]
    force = LOAD_N / len(selected["HOLE"])
    lines.extend(
        f"{node}, 1, {force:.9g}" for node in sorted(selected["HOLE"])
    )
    lines += [
        "*NODE PRINT, NSET=TOP",
        "U",
        "*NODE PRINT, NSET=INSERT",
        "U",
        "*NODE PRINT, NSET=BASE",
        "RF",
        "*EL PRINT, ELSET=VOLUME",
        "S",
        "*END STEP",
    ]
    inp = OUT / f"{stem}_ccx.inp"
    inp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {
        "nodes": len(nodes),
        "elements": len(elements),
        "hole_nodes": len(selected["HOLE"]),
        "base_nodes": len(selected["BASE"]),
        "top_nodes": len(selected["TOP"]),
        "insert_nodes": len(selected["INSERT"]),
    }


def dat_block(text: str, pattern: str):
    match = re.search(pattern + r".*?\n\n(.*?)(?=\n\s*\n|\Z)", text, re.S)
    return match.group(1) if match else ""


def values_from(block: str) -> list[list[float]]:
    rows = []
    for line in block.splitlines():
        values = [float(value) for value in re.findall(r"[-+]?\d*\.?\d+(?:[Ee][-+]?\d+)?", line)]
        if len(values) >= 4:
            rows.append(values)
    return rows


def postprocess(stem: Path) -> dict:
    text = (OUT / f"{stem}.dat").read_text(encoding="utf-8", errors="replace")
    top = values_from(dat_block(
        text, r"displacements \(vx,vy,vz\) for set TOP and time"
    ))
    insert = values_from(dat_block(
        text, r"displacements \(vx,vy,vz\) for set INSERT and time"
    ))
    base = values_from(dat_block(
        text, r"forces \(fx,fy,fz\) for set BASE and time"
    ))
    stress_rows = values_from(dat_block(
        text,
        r"stresses \(elem, integ\.pnt\.,sxx,syy,szz,sxy,sxz,syz\) for set VOLUME and time",
    ))
    top_x = [row[1] for row in top]
    insert_x = [row[1] for row in insert]
    reaction_x = sum(row[1] for row in base)
    mises = []
    for row in stress_rows:
        if len(row) < 8:
            continue
        sxx, syy, szz, sxy, sxz, syz = row[2:8]
        mises.append(
            ((sxx - syy) ** 2 + (syy - szz) ** 2 + (szz - sxx) ** 2
             + 3 * (sxy ** 2 + sxz ** 2 + syz ** 2)) ** 0.5 / (2 ** 0.5)
        )
    ordered = sorted(mises)
    return {
        "top_displacement_x_mean_mm": sum(top_x) / len(top_x) if top_x else None,
        "top_displacement_x_max_mm": max(top_x) if top_x else None,
        "insert_displacement_x_mean_mm": sum(insert_x) / len(insert_x) if insert_x else None,
        "max_von_mises_mpa": max(mises) if mises else None,
        "p99_von_mises_mpa": ordered[int(0.99 * (len(ordered) - 1))] if ordered else None,
        "reaction_x_n": reaction_x,
        "equilibrium_error_percent": abs(reaction_x + LOAD_N) / LOAD_N * 100.0,
    }


def convergence(records: dict, key: str) -> dict:
    coarse = records[str(MESH_SIZES[0])]
    fine = records[str(MESH_SIZES[1])]
    displacement_delta = abs(
        fine[key + "_mean_mm"] - coarse[key + "_mean_mm"]
    ) / abs(coarse[key + "_mean_mm"]) * 100.0
    stress_delta = abs(
        fine["p99_von_mises_mpa"] - coarse["p99_von_mises_mpa"]
    ) / abs(coarse["p99_von_mises_mpa"]) * 100.0
    return {
        "mesh_sizes_mm": list(MESH_SIZES),
        "displacement_delta_percent": displacement_delta,
        "stress_delta_percent": stress_delta,
        "criteria": CONVERGENCE,
        "passed": (
            displacement_delta <= CONVERGENCE["displacement_percent_max"]
            and stress_delta <= CONVERGENCE["stress_percent_max"]
        ),
    }


def main() -> int:
    gmsh = discover_executable("gmsh")
    ccx = discover_executable("ccx")
    if gmsh is None or ccx is None:
        raise SystemExit("gmsh and ccx are required")
    OUT.mkdir(parents=True, exist_ok=True)
    result = json.loads(EVIDENCE.read_text(encoding="utf-8"))
    result["evidence_class"] = "simulation_with_assumed_material"
    result["lateral_load"] = {
        "load_n": LOAD_N,
        "direction": "x",
        "insert_engagement_mm": INSERT_TOP_Z - 4.0,
        "model": "bonded hole-wall lateral load, not a thread or pull-out model",
    }
    result["lateral_convergence"] = {}
    for name in ("unsupported", "reinforced"):
        step = HERE / "cad" / f"m02_boss_{name}.step"
        records = {}
        for mesh_size in MESH_SIZES:
            stem = f"m02_lateral_{name}_{str(mesh_size).replace('.', 'p')}"
            print(f"M02 lateral {name} {mesh_size} mm", flush=True)
            gmsh_inp = mesh_step(gmsh, step, stem, mesh_size)
            nodes, elements = parse_gmsh(gmsh_inp)
            info = write_ccx(OUT / stem, nodes, elements)
            proc = subprocess.run(
                [ccx, "-i", f"{stem}_ccx"], cwd=OUT,
                capture_output=True, text=True, timeout=1200,
            )
            if proc.returncode != 0:
                raise RuntimeError(proc.stdout[-2000:] + proc.stderr[-2000:])
            records[str(mesh_size)] = {**info, **postprocess(OUT / f"{stem}_ccx")}
        result["variants"][name]["lateral"] = records
        result["lateral_convergence"][name] = convergence(
            records, "top_displacement_x"
        )

    axial_convergence = {}
    for name in ("unsupported", "reinforced"):
        records = result["variants"][name]
        coarse = records["0.8"]
        fine = records["0.5"]
        displacement_delta = abs(
            fine["mean_top_axial_displacement_mm"]
            - coarse["mean_top_axial_displacement_mm"]
        ) / abs(coarse["mean_top_axial_displacement_mm"]) * 100.0
        stress_delta = abs(
            fine["p99_von_mises_mpa"] - coarse["p99_von_mises_mpa"]
        ) / abs(coarse["p99_von_mises_mpa"]) * 100.0
        axial_convergence[name] = {
            "mesh_sizes_mm": [0.8, 0.5],
            "displacement_delta_percent": displacement_delta,
            "stress_delta_percent": stress_delta,
            "criteria": CONVERGENCE,
            "passed": (
                displacement_delta <= CONVERGENCE["displacement_percent_max"]
                and stress_delta <= CONVERGENCE["stress_percent_max"]
            ),
        }
    result["axial_convergence"] = axial_convergence
    passed = (
        all(item["passed"] for item in axial_convergence.values())
        and all(item["passed"] for item in result["lateral_convergence"].values())
    )
    result["status"] = "complete" if passed else "partial"
    result["physical_pending"] = [
        "insert pull-out",
        "torque-out",
        "installation durability",
        "printed coupon force and retention",
    ]
    EVIDENCE.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "axial_convergence": axial_convergence,
        "lateral_convergence": result["lateral_convergence"],
        "status": result["status"],
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
