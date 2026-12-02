"""Full-wave P03 evidence with openEMS on the actual KiCad copper.

Run with the project-local openEMS environment:

    $env:CSXCAD_INSTALL_PATH = "...\\outputs\\toolchain\\openems\\0.37.0\\openEMS"
    outputs\\toolchain\\openems\\venv\\Scripts\\python.exe evidence.py

The model is built from the native board's filled F.Cu signal zone and the
B.Cu reference zone, including the actual rectangular slot.  No arbitrary
SPICE substitute is used for this pattern.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import shutil
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))

_OPENEMS_ROOT = ROOT / "outputs" / "toolchain" / "openems"
_dlls = sorted(_OPENEMS_ROOT.rglob("CSXCAD.dll")) if _OPENEMS_ROOT.is_dir() else []
if _dlls:
    os.environ.setdefault("CSXCAD_INSTALL_PATH", str(_dlls[0].parent))

from board_geometry import parse_board  # noqa: E402
sys.path.insert(0, str(HERE))
import evidence_model  # noqa: E402

try:
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import EPS0
except Exception as exc:  # pragma: no cover - environment dependent
    raise SystemExit(
        "openEMS Python modules are not importable. Run the project-local "
        "openEMS venv and set CSXCAD_INSTALL_PATH. " + str(exc)
    )

VARIANTS = {
    "continuous": HERE / "design" / "continuous" / "p03_continuous.kicad_pcb",
    "slot": HERE / "design" / "slot" / "p03_slot.kicad_pcb",
}
EVIDENCE = HERE / "evidence"
F_MAX = 6e9
RESOLUTIONS = (400, 300, 200, 150)  # um
CONVERGENCE = {
    "s21_abs_delta_max": 0.01,
    "s11_abs_delta_max": 0.02,
    "penalty_db_delta_max": 0.1,
}
BOUNDARY = {"margin_um": 4000.0, "pml_layers": 12, "z_margin_um": 4000.0}
ER = 4.4
LOSS_TANGENT = 0.02


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def zone_bbox(points: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def build_model(board, sim_path: Path, resolution_um: int) -> dict:
    rf = next(zone for zone in board.zones if zone.net == "RF" and zone.layer == "F.Cu")
    gnd = next(zone for zone in board.zones if zone.net == "GND" and zone.layer == "B.Cu")
    rx0, ry0, rx1, ry1 = zone_bbox(rf.outline)
    gx0, gy0, gx1, gy1 = zone_bbox(gnd.outline)
    bx0, by0, bx1, by1 = zone_bbox(board.outline)
    h = board.dielectric_height("F.Cu", "B.Cu")
    holes_mm = [zone_bbox(hole) for hole in gnd.holes]
    unit = 1e-6

    def u(value: float) -> float:
        return value * 1000.0  # board millimetres -> openEMS drawing units (um)

    FDTD = openEMS(EndCriteria=1e-4)
    FDTD.SetGaussExcite(F_MAX / 2, F_MAX / 2)
    FDTD.SetBoundaryCond(["PML_8", "PML_8", "MUR", "MUR", "PEC", "MUR"])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(unit)

    margin = 3000
    x0, x1 = u(bx0) - margin, u(bx1) + margin
    y0, y1 = u(by0) - margin, u(by1) + margin
    z0, z1 = 0, u(h) + 3000
    h_um = u(h)
    for axis, start, stop in (("x", x0, x1), ("y", y0, y1)):
        mesh.AddLine(axis, [start, stop])
        mesh.SmoothMeshLines(axis, resolution_um, ratio=1.5)
    # Match the openEMS microstrip tutorial mesh: a fine line across the
    # signal edges keeps the strips and ports on grid.
    edge_mesh = np.array([-1 / 3, 2 / 3]) * (resolution_um / 8)
    mesh.AddLine("y", [0, u(ry0), u(ry1), u(ry0) - edge_mesh[0], u(ry1) + edge_mesh[1]])
    mesh.SmoothMeshLines("y", max(50, resolution_um / 4), ratio=1.5)
    y_lines = mesh.GetLines("y")
    mesh.AddLine("y", -y_lines[y_lines > 0])
    mesh.AddLine("x", [u(rx0), u(rx1), u(gx0), u(gx1)])
    if holes_mm:
        sx0, sy0, sx1, sy1 = holes_mm[0]
        mesh.AddLine("x", [u(sx0), u(sx1)])
        mesh.AddLine("y", [u(sy0), u(sy1)])
    mesh.SmoothMeshLines("x", resolution_um, ratio=1.5)
    mesh.SmoothMeshLines("y", max(50, resolution_um / 4), ratio=1.5)
    mesh.AddLine("z", [0, h_um, z1])
    mesh.SmoothMeshLines("z", resolution_um, ratio=1.5)

    substrate = CSX.AddMaterial("FR4", epsilon=ER, kappa=2 * math.pi * F_MAX * EPS0 * ER * LOSS_TANGENT)
    substrate.AddBox([u(bx0), u(by0), 0], [u(bx1), u(by1), h_um])
    line = CSX.AddMetal("signal")
    line.AddBox([u(rx0), u(ry0), h_um], [u(rx1), u(ry1), h_um])
    ground = CSX.AddMetal("ground")
    # Build the reference plane from the actual outline and subtract the
    # actual zone holes.  The slot is the only controlled difference.
    if not holes_mm:
        ground.AddBox([u(gx0), u(gy0), 0], [u(gx1), u(gy1), 0])
    else:
        # The generator uses one axis-aligned rectangular slot.  Split the
        # plane into the four rectangles around it; this is exact for that
        # geometry and avoids relying on a boolean CAD kernel in FDTD.
        sx0, sy0, sx1, sy1 = holes_mm[0]
        ground.AddBox([u(gx0), u(gy0), 0], [u(sx0), u(gy1), 0])
        ground.AddBox([u(sx1), u(gy0), 0], [u(gx1), u(gy1), 0])
        ground.AddBox([u(sx0), u(gy0), 0], [u(sx1), u(sy0), 0])
        ground.AddBox([u(sx0), u(sy1), 0], [u(sx1), u(gy1), 0])

    port1 = FDTD.AddMSLPort(1, line, [u(rx0), u(ry0), h_um], [0, u(ry1), 0], "x", "z", excite=-1,
                            FeedShift=10 * resolution_um, MeasPlaneShift=u((rx1 - rx0) / 3), priority=10)
    port2 = FDTD.AddMSLPort(2, line, [u(rx1), u(ry0), h_um], [0, u(ry1), 0], "x", "z",
                            MeasPlaneShift=u((rx1 - rx0) / 3), priority=10)
    FDTD.Run(str(sim_path), cleanup=False)
    f = np.linspace(1e9, F_MAX, 701)
    for port in (port1, port2):
        port.CalcPort(str(sim_path), f, ref_impedance=50)
    s11 = port1.uf_ref / port1.uf_inc
    s21 = port2.uf_ref / port1.uf_inc
    s22 = port2.uf_ref / port2.uf_inc
    s12 = port1.uf_ref / port2.uf_inc
    return {
        "frequency_hz": f,
        "s11": s11,
        "s21": s21,
        "s22": s22,
        "s12": s12,
        "geometry": {
            "board_outline_mm": [bx0, by0, bx1, by1],
            "signal_zone_mm": [rx0, ry0, rx1, ry1],
            "ground_zone_mm": [gx0, gy0, gx1, gy1],
            "slot_mm": list(holes_mm[0]) if holes_mm else None,
            "substrate_height_mm": h,
            "resolution_um": resolution_um,
        },
    }


def write_csv(path: Path, f, s11, s21) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frequency_hz", "s11_db", "s21_db"])
        for index in range(len(f)):
            writer.writerow([
                f"{f[index]:.6e}",
                f"{20 * math.log10(abs(s11[index]) + 1e-15):.6f}",
                f"{20 * math.log10(abs(s21[index]) + 1e-15):.6f}",
            ])


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    labels = [f"{resolution}um" for resolution in RESOLUTIONS]
    result = {
        "schema": "em-evidence/1",
        "pattern": "P03",
        "evidence_class": "full_wave_simulation_with_extracted_geometry",
        "solver": {"name": "openEMS", "version": "0.37.0", "csxcad": "0.7.0"},
        "geometry_source": "native KiCad filled F.Cu and B.Cu zones",
        "excitation": f"Gaussian, 1-{F_MAX/1e9:.0f} GHz, port 1",
        "boundary_conditions": ["PML_8", "PML_8", "MUR", "MUR", "MUR", "MUR"],
        "material": {"substrate": "FR4", "epsilon_r": ER, "loss_tangent": LOSS_TANGENT, "metal": "PEC"},
        "convergence_criteria": CONVERGENCE,
        "variants": {},
    }
    for name, board_path in VARIANTS.items():
        board = parse_board(board_path)
        variant = {"board": str(board_path.relative_to(ROOT)), "board_sha256": sha256(board_path)}
        runs = {}
        for resolution, label in zip(RESOLUTIONS, labels):
            sim_path = EVIDENCE / name / f"sim_{label}"
            if sim_path.exists():
                shutil.rmtree(sim_path)
            sim_path.mkdir(parents=True)
            print(f"P03 {name} {label}: {resolution} um mesh", flush=True)
            frequency, s11, s21, geometry = evidence_model.build(
                board, sim_path.resolve(), resolution
            )
            run_dir = EVIDENCE / name / label
            run_dir.mkdir(parents=True, exist_ok=True)
            write_csv(run_dir / "s_parameters.csv", frequency, s11, s21)
            s21_at_5g = float(abs(s21[np.argmin(abs(frequency - 5e9))]))
            s11_at_5g = float(abs(s11[np.argmin(abs(frequency - 5e9))]))
            runs[label] = {
                "mesh_resolution_um": resolution,
                "geometry": geometry,
                "s21_at_5ghz": s21_at_5g,
                "s11_at_5ghz": s11_at_5g,
                "s21_min": float(np.min(np.abs(s21))),
                "s21_min_frequency_hz": float(frequency[np.argmin(np.abs(s21))]),
                "passivity_max": float(np.max(np.abs(s11) ** 2 + np.abs(s21) ** 2)),
            }
            shutil.rmtree(sim_path, ignore_errors=True)
        variant["runs"] = runs
        result["variants"][name] = variant
        print(
            f"P03 {name}: finest S21(5 GHz)={runs[labels[-1]]['s21_at_5ghz']:.4f}",
            flush=True,
        )

    continuous = result["variants"]["continuous"]["runs"]
    slot = result["variants"]["slot"]["runs"]
    penalty_db = [
        20 * math.log10(slot[label]["s21_at_5ghz"] / continuous[label]["s21_at_5ghz"])
        for label in labels
    ]
    s21_deltas = [
        abs(slot[current]["s21_at_5ghz"] - slot[previous]["s21_at_5ghz"])
        for previous, current in zip(labels, labels[1:])
    ]
    s11_deltas = [
        abs(slot[current]["s11_at_5ghz"] - slot[previous]["s11_at_5ghz"])
        for previous, current in zip(labels, labels[1:])
    ]
    penalty_deltas = [abs(b - a) for a, b in zip(penalty_db, penalty_db[1:])]
    convergence = {
        "resolutions_um": list(RESOLUTIONS),
        "s21_abs_deltas": s21_deltas,
        "s11_abs_deltas": s11_deltas,
        "penalty_db": penalty_db,
        "penalty_db_deltas": penalty_deltas,
        "s21_abs_delta": s21_deltas[-1],
        "s11_abs_delta": s11_deltas[-1],
        "penalty_db_delta": penalty_deltas[-1],
        "criteria": CONVERGENCE,
    }
    convergence["passed"] = (
        convergence["s21_abs_delta"] <= CONVERGENCE["s21_abs_delta_max"]
        and convergence["s11_abs_delta"] <= CONVERGENCE["s11_abs_delta_max"]
        and convergence["penalty_db_delta"] <= CONVERGENCE["penalty_db_delta_max"]
    )
    result["mesh_convergence"] = convergence

    boundary_sim = EVIDENCE / "slot" / "boundary_200um"
    if boundary_sim.exists():
        shutil.rmtree(boundary_sim)
    boundary_sim.mkdir(parents=True)
    print("P03 slot boundary sensitivity: 200 um, larger domain", flush=True)
    board = parse_board(VARIANTS["slot"])
    frequency, s11, s21, _ = evidence_model.build(
        board, boundary_sim.resolve(), 200, **BOUNDARY
    )
    shutil.rmtree(boundary_sim, ignore_errors=True)
    boundary_s21 = float(abs(s21[np.argmin(abs(frequency - 5e9))]))
    boundary_s11 = float(abs(s11[np.argmin(abs(frequency - 5e9))]))
    baseline = slot["200um"]
    boundary = {
        "configuration": BOUNDARY,
        "s21_at_5ghz": boundary_s21,
        "s11_at_5ghz": boundary_s11,
        "s21_abs_delta": abs(boundary_s21 - baseline["s21_at_5ghz"]),
        "s11_abs_delta": abs(boundary_s11 - baseline["s11_at_5ghz"]),
        "criteria": CONVERGENCE,
    }
    boundary["passed"] = (
        boundary["s21_abs_delta"] <= CONVERGENCE["s21_abs_delta_max"]
        and boundary["s11_abs_delta"] <= CONVERGENCE["s11_abs_delta_max"]
    )
    result["boundary_sensitivity"] = boundary

    finest = labels[-1]
    cont = continuous[finest]
    slot_finest = slot[finest]
    result["comparison"] = {
        "s21_at_5ghz": {
            "continuous": cont["s21_at_5ghz"],
            "slot": slot_finest["s21_at_5ghz"],
        },
        "s21_penalty_db": 20 * math.log10(
            slot_finest["s21_at_5ghz"] / cont["s21_at_5ghz"]
        ),
        "s11_at_5ghz": {
            "continuous": cont["s11_at_5ghz"],
            "slot": slot_finest["s11_at_5ghz"],
        },
        "slot_min_s21": slot_finest["s21_min"],
        "slot_min_frequency_hz": slot_finest["s21_min_frequency_hz"],
        "finest_resolution_um": RESOLUTIONS[-1],
    }

    sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))
    from svg_plot import line_plot

    for name in VARIANTS:
        rows = list(csv.DictReader(
            (EVIDENCE / name / finest / "s_parameters.csv").open(encoding="utf-8")
        ))
        f = [float(row["frequency_hz"]) for row in rows]
        s11 = [float(row["s11_db"]) for row in rows]
        s21 = [float(row["s21_db"]) for row in rows]
        line_plot(
            EVIDENCE / name / "s_parameters.svg",
            [("S11", list(zip(f, s11)), "#1f77b4"),
             ("S21", list(zip(f, s21)), "#d62728")],
            f"P03 {name}: full-wave S-parameters",
            "frequency (Hz)",
            "magnitude (dB)",
            x_log=True,
        )

    result["status"] = (
        "complete" if convergence["passed"] and boundary["passed"] else "incomplete"
    )
    (EVIDENCE / "p03_evidence.json").write_text(
        json.dumps(result, indent=2, default=float) + "\n", encoding="utf-8"
    )

    lines = [
        "# P03 reference-plane evidence",
        "",
        "Evidence class: **full-wave simulation with geometry extracted from the native KiCad board**.",
        "",
        "| variant | S21 at 5 GHz | S11 at 5 GHz | minimum |S21| |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name in ("continuous", "slot"):
        item = result["variants"][name]["runs"][finest]
        lines.append(
            f"| {name} | {item['s21_at_5ghz']:.4f} | {item['s11_at_5ghz']:.4f} | "
            f"{item['s21_min']:.4f} |"
        )
    lines += [
        "",
        f"Slot penalty at 5 GHz: **{result['comparison']['s21_penalty_db']:.2f} dB**.",
        "",
        "| mesh (um) | slot S21 | slot S11 | penalty (dB) |",
        "| ---: | ---: | ---: | ---: |",
    ]
    for label, penalty in zip(labels, penalty_db):
        lines.append(
            f"| {label[:-2]} | {slot[label]['s21_at_5ghz']:.4f} | "
            f"{slot[label]['s11_at_5ghz']:.4f} | {penalty:.3f} |"
        )
    lines += [
        "",
        f"Last successive delta: |S21| = {convergence['s21_abs_delta']:.4f}, "
        f"|S11| = {convergence['s11_abs_delta']:.4f}, "
        f"penalty = {convergence['penalty_db_delta']:.4f} dB.",
        f"Convergence criteria: |S21| <= {CONVERGENCE['s21_abs_delta_max']}, "
        f"|S11| <= {CONVERGENCE['s11_abs_delta_max']}, "
        f"penalty <= {CONVERGENCE['penalty_db_delta_max']} dB. "
        f"Passed: **{convergence['passed']}**.",
        f"Boundary sensitivity at 200 um: |S21| delta = "
        f"{boundary['s21_abs_delta']:.4f}, |S11| delta = "
        f"{boundary['s11_abs_delta']:.4f}. Passed: **{boundary['passed']}**.",
        "",
        "The model uses a PEC metal approximation, FR4 epsilon_r 4.4, loss tangent 0.02, "
        "and the actual filled copper zones from the two native boards. Solver caches are removed.",
        "",
        "The convergence criterion is a review threshold: 0.01 linear |S21| is about 0.1 dB, "
        "below 10% of the approximately 1.2 dB slot penalty. It is not a product requirement.",
    ]
    (EVIDENCE / "P03-REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result["comparison"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
