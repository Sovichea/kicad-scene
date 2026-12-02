"""Reproducible M01 beam and contact simulations with CalculiX.

Two evidence classes are kept separate:
1. nonlinear prescribed-tip-displacement beam, used to validate the analytical
   small-deflection formulas;
2. nonlinear contact with a kinematically driven indenter, used for the
   force-displacement and root-strain comparison.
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
B = 8.0
VARIANTS = {
    "recommended": {"L": 30.0, "T": 1.5, "fillet": 0.5},
    "counterexample": {"L": 12.0, "T": 2.5, "fillet": 0.1},
}
OUT = HERE / "fea"


def beam_mesh(L: float, T: float, NX: int = 60, NY: int = 6):
    nodes, coords = {}, {}
    nid = 1
    for j in range(NY + 1):
        for i in range(NX + 1):
            nodes[(i, j)] = nid
            coords[nid] = (i * L / NX, j * T / NY, 0.0)
            nid += 1
    elements = {}
    eid = 1
    for j in range(NY):
        for i in range(NX):
            elements[eid] = (nodes[(i, j)], nodes[(i + 1, j)], nodes[(i + 1, j + 1)], nodes[(i, j + 1)])
            eid += 1
    return nodes, coords, elements, nid


def write_beam_input(path: Path, L: float, T: float, delta: float = 1.5,
                     nx: int = 60, ny: int = 6, nlgeom: bool = True,
                     point_load_force: float | None = None):
    nodes, coords, elements, _ = beam_mesh(L, T, nx, ny)
    fixed = [nodes[(0, j)] for j in range(ny + 1)]
    # Drive the neutral-axis tip node only.  Constraining the whole tip edge
    # suppresses the free-end rotation and makes the beam artificially stiff.
    tip = [nodes[(nx, ny // 2)]]
    lines = ["*NODE"]
    lines += [f"{n}, {x:.9g}, {y:.9g}, 0.0" for n, (x, y, _) in coords.items()]
    lines += ["*ELEMENT, TYPE=CPS4, ELSET=EALL"]
    lines += [f"{e}, {', '.join(str(v) for v in conn)}" for e, conn in elements.items()]
    lines += ["*NSET, NSET=FIX"] + [str(n) for n in fixed]
    lines += ["*NSET, NSET=TIP"] + [str(n) for n in tip]
    lines += ["*MATERIAL, NAME=PETG", "*ELASTIC", f"{E}, {NU}",
              "*SOLID SECTION, ELSET=EALL, MATERIAL=PETG", f"{B}",
              f"*STEP, NLGEOM={'YES' if nlgeom else 'NO'}, INC=400", "*STATIC", "0.005, 1.0",
              "*BOUNDARY", "FIX, 1, 2"]
    if point_load_force is None:
        lines += [f"TIP, 2, 2, -{delta}"]
    else:
        lines += ["*CLOAD", f"{tip[0]}, 2, -{point_load_force:.9g}"]
    lines += [
        "*NODE PRINT, NSET=FIX", "RF",
        "*NODE PRINT, NSET=TIP", "U, RF",
        "*EL PRINT, ELSET=EALL", "E", "*END STEP",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return elements


def write_contact_input(path: Path, L: float, T: float, stroke: float = 0.4, friction: float = 0.2):
    NX, NY = 60, 6
    NIX, NIY = 2, 2
    nodes, coords, beam_elements, nid = beam_mesh(L, T, NX, NY)
    fixed = [nodes[(0, j)] for j in range(NY + 1)]
    top = [nodes[(i, NY)] for i in range(NX + 1)]
    x0, x1 = L - 1.0, L + 1.0
    y0, y1 = T + 0.1, T + 2.1
    ind_nodes = {}
    for j in range(NIY + 1):
        for i in range(NIX + 1):
            ind_nodes[(i, j)] = nid
            coords[nid] = (x0 + i * (x1 - x0) / NIX, y0 + j * (y1 - y0) / NIY, 0.0)
            nid += 1
    ind_elements = {}
    eid = max(beam_elements) + 1
    for j in range(NIY):
        for i in range(NIX):
            ind_elements[eid] = (ind_nodes[(i, j)], ind_nodes[(i + 1, j)],
                                 ind_nodes[(i + 1, j + 1)], ind_nodes[(i, j + 1)])
            eid += 1
    bottom = [min(ind_elements) + i for i in range(NIX)]
    lines = ["*NODE"]
    lines += [f"{n}, {x:.9g}, {y:.9g}, 0.0" for n, (x, y, _) in coords.items()]
    lines += ["*ELEMENT, TYPE=CPS4, ELSET=EBEAM"]
    lines += [f"{e}, {', '.join(str(v) for v in conn)}" for e, conn in beam_elements.items()]
    lines += ["*ELEMENT, TYPE=CPS4, ELSET=EIND"]
    lines += [f"{e}, {', '.join(str(v) for v in conn)}" for e, conn in ind_elements.items()]
    lines += ["*NSET, NSET=FIX"] + [str(n) for n in fixed]
    lines += ["*NSET, NSET=BEAMTOP"] + [str(n) for n in top]
    lines += ["*NSET, NSET=IND"] + [str(n) for n in ind_nodes.values()]
    lines += ["*MATERIAL, NAME=PETG", "*ELASTIC", f"{E}, {NU}",
              "*SOLID SECTION, ELSET=EBEAM, MATERIAL=PETG", f"{B}",
              "*MATERIAL, NAME=RIGID", "*ELASTIC", "200000, 0.3",
              "*SOLID SECTION, ELSET=EIND, MATERIAL=RIGID", "1.0",
              "*SURFACE INTERACTION, NAME=INT", "*SURFACE BEHAVIOR, PRESSURE-OVERCLOSURE=LINEAR", "100",
              "*FRICTION", f"{friction}, 1000"]
    lines += ["*SURFACE, NAME=BEAMTOP, TYPE=NODE", "BEAMTOP"]
    lines += ["*SURFACE, NAME=INDBOT, TYPE=ELEMENT"]
    lines += [f"{e}, S1" for e in bottom]
    lines += ["*CONTACT PAIR, INTERACTION=INT, TYPE=NODE TO SURFACE", "BEAMTOP, INDBOT"]
    lines += ["*STEP, NLGEOM=YES, INC=600", "*STATIC", "0.002, 1.0",
              "*BOUNDARY", "FIX, 1, 2", "IND, 1, 1", f"IND, 2, 2, -{stroke}",
              "*NODE PRINT, NSET=IND", "RF", "*NODE PRINT, NSET=FIX", "RF",
              "*EL PRINT, ELSET=EBEAM", "E", "*END STEP"]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_final(dat: Path, section: str) -> list[list[float]]:
    text = dat.read_text(encoding="utf-8", errors="replace")
    marker = f"{section} and time  0.1000000E+01"
    index = text.rfind(marker)
    if index < 0:
        raise RuntimeError(f"section not found in {dat}: {section}")
    rows = []
    for line in text[index + len(marker):].splitlines():
        line = line.strip()
        if not line:
            if rows:
                break
            continue
        try:
            rows.append([float(value) for value in line.split()])
        except ValueError:
            if rows:
                break
    return rows


def run(ccx: Path, inp: Path) -> Path:
    result = subprocess.run([str(ccx), "-i", inp.stem], cwd=inp.parent, capture_output=True, text=True, timeout=900)
    if result.returncode != 0:
        raise RuntimeError(result.stdout[-2000:] + result.stderr[-2000:])
    return inp.with_suffix(".dat")


def main() -> int:
    ccx = discover_executable("ccx")
    if ccx is None:
        raise SystemExit("CalculiX ccx not found")
    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "em-evidence/1",
        "pattern": "M01",
        "evidence_class": "simulation_with_assumed_material",
        "solver": {"name": "CalculiX", "version": "2.22"},
        "formulation": "CPS4 plane stress with an 8 mm section thickness",
        "material": {"name": "PETG bulk estimate", "E_mpa": E, "nu": NU, "note": "Isotropic bulk estimate; printed orientation not modelled."},
        "variants": {},
    }
    for name, params in VARIANTS.items():
        L, T = params["L"], params["T"]
        I = B * T**3 / 12
        linear_force = 3 * E * I * 0.01 / L**3
        linear_strain = 3 * T * 0.01 / (2 * L**2)
        linear_runs = {}
        for nx, ny in ((30, 3), (60, 6), (120, 12), (240, 24), (480, 48)):
            linear_inp = OUT / f"m01_linear_{name}_{nx}x{ny}.inp"
            write_beam_input(
                linear_inp, L, T, delta=0.01, nx=nx, ny=ny, nlgeom=False,
                point_load_force=linear_force,
            )
            linear_dat = run(ccx, linear_inp)
            linear_fixed = parse_final(
                linear_dat, "forces (fx,fy,fz) for set FIX"
            )
            linear_reaction = abs(sum(row[2] for row in linear_fixed))
            linear_tip = parse_final(
                linear_dat, "displacements (vx,vy,vz) for set TIP"
            )
            tip_displacement = linear_tip[0][2] if linear_tip else 0.0
            linear_strains = parse_final(
                linear_dat,
                "strains (elem, integ.pnt.,exx,eyy,ezz,exy,exz,eyz) for set EALL",
            )
            root_ids = {1 + j * nx for j in range(ny)}
            linear_root = [
                abs(row[2]) for row in linear_strains if int(row[0]) in root_ids
            ]
            linear_max = max(linear_root) if linear_root else 0.0
            linear_runs[f"{nx}x{ny}"] = {
                "elements": nx * ny,
                "tip_displacement_mm": tip_displacement,
                "reaction_force_n": linear_reaction,
                "max_root_strain": linear_max,
                "displacement_error_percent": (
                    abs(abs(tip_displacement) - 0.01) / 0.01 * 100
                ),
                "force_balance_error_percent": (
                    abs(linear_reaction - linear_force) / linear_force * 100
                ),
                "strain_error_percent": (
                    abs(linear_max - linear_strain) / linear_strain * 100
                ),
            }
        finest = linear_runs["480x48"]

        beam_inp = OUT / f"m01_beam_{name}.inp"
        write_beam_input(beam_inp, L, T, delta=1.5, nx=60, ny=6, nlgeom=True)
        dat = run(ccx, beam_inp)
        fixed = parse_final(dat, "forces (fx,fy,fz) for set FIX")
        reaction = sum(row[2] for row in fixed)
        strains = parse_final(
            dat, "strains (elem, integ.pnt.,exx,eyy,ezz,exy,exz,eyz) for set EALL"
        )
        root_ids = {1 + j * 60 for j in range(6)}
        root = [abs(row[2]) for row in strains if int(row[0]) in root_ids]
        max_root_strain = max(root) if root else 0.0
        analytical_force = 3 * E * I * 1.5 / L**3
        analytical_strain = 3 * T * 1.5 / (2 * L**2)

        contact_inp = OUT / f"m01_contact_{name}.inp"
        write_contact_input(contact_inp, L, T)
        contact_dat = run(ccx, contact_inp)
        ind_force = parse_final(contact_dat, "forces (fx,fy,fz) for set IND")
        contact_force = abs(sum(row[2] for row in ind_force))
        contact_strain_rows = parse_final(
            contact_dat,
            "strains (elem, integ.pnt.,exx,eyy,ezz,exy,exz,eyz) for set EBEAM",
        )
        contact_root = [
            abs(row[2]) for row in contact_strain_rows if int(row[0]) in root_ids
        ]
        result["variants"][name] = {
            "parameters": {**params, "width_mm": B, "material": "PETG bulk estimate"},
            "linear_benchmark": {
                "tip_displacement_mm": 0.01,
                "analytical_force_n": linear_force,
                "analytical_root_strain": linear_strain,
                "runs": linear_runs,
                "finest_mesh": "480x48",
                "displacement_error_percent": finest["displacement_error_percent"],
                "force_balance_error_percent": finest["force_balance_error_percent"],
                "strain_error_percent": finest["strain_error_percent"],
                "passed": (
                    finest["displacement_error_percent"] <= 3.0
                    and finest["force_balance_error_percent"] <= 0.1
                    and finest["strain_error_percent"] <= 3.0
                ),
            },
            "nonlinear_beam": {
                "tip_displacement_mm": 1.5,
                "reaction_force_n": reaction,
                "max_root_strain": max_root_strain,
                "analytical_force_n": analytical_force,
                "analytical_root_strain": analytical_strain,
                "force_ratio_fe_over_analytical": reaction / analytical_force,
                "strain_ratio_fe_over_analytical": max_root_strain / analytical_strain,
            },
            "contact": {
                "indenter_stroke_mm": 0.4,
                "indenter_contact_force_n": contact_force,
                "max_root_strain": max(contact_root) if contact_root else 0.0,
                "friction_coefficient": 0.2,
            },
        }
    prismatic = {}
    Lp, Tp = 100.0, 1.5
    Ip = B * Tp**3 / 12
    prismatic_force = 3 * E * Ip * 0.01 / Lp**3
    prismatic_strain = 3 * Tp * 0.01 / (2 * Lp**2)
    for nx, ny in ((120, 12), (240, 24), (480, 48)):
        inp = OUT / f"m01_prismatic_{nx}x{ny}.inp"
        write_beam_input(
            inp, Lp, Tp, delta=0.01, nx=nx, ny=ny, nlgeom=False,
            point_load_force=prismatic_force,
        )
        dat = run(ccx, inp)
        fixed = parse_final(dat, "forces (fx,fy,fz) for set FIX")
        reaction = abs(sum(row[2] for row in fixed))
        tip = parse_final(dat, "displacements (vx,vy,vz) for set TIP")
        tip_displacement = tip[0][2] if tip else 0.0
        strains = parse_final(
            dat, "strains (elem, integ.pnt.,exx,eyy,ezz,exy,exz,eyz) for set EALL"
        )
        root_ids = {1 + j * nx for j in range(ny)}
        root = [abs(row[2]) for row in strains if int(row[0]) in root_ids]
        maximum = max(root) if root else 0.0
        prismatic[f"{nx}x{ny}"] = {
            "elements": nx * ny,
            "tip_displacement_mm": tip_displacement,
            "reaction_force_n": reaction,
            "max_root_strain": maximum,
            "displacement_error_percent": abs(abs(tip_displacement) - 0.01) / 0.01 * 100,
            "force_balance_error_percent": abs(reaction - prismatic_force) / prismatic_force * 100,
            "strain_error_percent": abs(maximum - prismatic_strain) / prismatic_strain * 100,
        }
    prismatic_finest = prismatic["480x48"]
    result["prismatic_benchmark"] = {
        "length_mm": Lp,
        "thickness_mm": Tp,
        "width_mm": B,
        "tip_displacement_mm": 0.01,
        "analytical_force_n": prismatic_force,
        "analytical_root_strain": prismatic_strain,
        "runs": prismatic,
        "finest_mesh": "480x48",
        "displacement_error_percent": prismatic_finest["displacement_error_percent"],
        "force_balance_error_percent": prismatic_finest["force_balance_error_percent"],
        "strain_error_percent": prismatic_finest["strain_error_percent"],
        "passed": (
            prismatic_finest["displacement_error_percent"] <= 3.0
            and prismatic_finest["force_balance_error_percent"] <= 0.1
            and prismatic_finest["strain_error_percent"] <= 3.0
        ),
    }
    result["status"] = "complete"
    (HERE / "evidence").mkdir(exist_ok=True)
    (HERE / "evidence" / "m01_fea.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# M01 snap-fit structural evidence",
        "",
        "Solver: CalculiX 2.22, 2D plane stress, PETG bulk estimate E=2000 MPa, nu=0.35.",
        "The printed-part orientation and orthotropy are not modelled.",
        "",
        "| variant | analytical F at 1.5 mm | FE F at 1.5 mm | FE/analytical | analytical root strain | FE root strain | contact force at 0.4 mm stroke |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in ("recommended", "counterexample"):
        item = result["variants"][name]
        beam = item["nonlinear_beam"]
        lines.append(
            f"| {name} | {beam['analytical_force_n']:.4f} N | {beam['reaction_force_n']:.4f} N | "
            f"{beam['force_ratio_fe_over_analytical']:.3f} | {beam['analytical_root_strain']:.5f} | "
            f"{beam['max_root_strain']:.5f} | {item['contact']['indenter_contact_force_n']:.4f} N |"
        )
    lines += [
        "",
        "The analytical formulas are small-deflection limits. The FE beam is geometrically nonlinear, "
        "so the force ratio above 1 is expected at 1.5 mm tip displacement. The contact model uses a "
        "kinematically driven indenter, a 0.2 friction coefficient and a linear pressure-overclosure "
        "stiffness. It is not a fatigue, creep or retention-life prediction.",
    ]
    (HERE / "evidence" / "M01-REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
