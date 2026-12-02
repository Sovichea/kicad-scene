"""Four-port full-wave P05 evidence with openEMS.

Run with the project-local openEMS environment:

    $env:CSXCAD_INSTALL_PATH = "...\\outputs\\toolchain\\openems\\0.37.0\\openEMS"
    outputs\\toolchain\\openems\\venv\\Scripts\\python.exe evidence.py

The model is built from the native differential zones, signal vias, ground
vias and inner-plane antipads.  The symmetric and asymmetric variants differ
only in the N signal-via position.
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

try:
    from CSXCAD import ContinuousStructure
    from openEMS import openEMS
    from openEMS.physical_constants import EPS0
except Exception as exc:  # pragma: no cover
    raise SystemExit("openEMS Python modules are not importable: " + str(exc))

VARIANTS = {
    "symmetric": HERE / "design" / "symmetric" / "p05_symmetric.kicad_pcb",
    "asymmetric": HERE / "design" / "asymmetric" / "p05_asymmetric.kicad_pcb",
}
EVIDENCE = HERE / "evidence"
F_MAX = 6e9
ER = 4.4
LOSS_TANGENT = 0.02
COARSE_UM = 400
FINE_UM = 320
U = 1000.0  # mm -> um


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def split_plane(rect, holes):
    rects = [rect]
    for hole in holes:
        hx0, hy0, hx1, hy1 = hole
        new = []
        for x0, y0, x1, y1 in rects:
            if hx1 <= x0 or hx0 >= x1 or hy1 <= y0 or hy0 >= y1:
                new.append((x0, y0, x1, y1))
                continue
            if hx0 > x0:
                new.append((x0, y0, hx0, y1))
            if hx1 < x1:
                new.append((hx1, y0, x1, y1))
            if hy0 > y0:
                new.append((max(x0, hx0), y0, min(x1, hx1), hy0))
            if hy1 < y1:
                new.append((max(x0, hx0), hy1, min(x1, hx1), y1))
        rects = new
    return rects


def build_model(board, sim_path: Path, resolution_um: int, excite_port: int):
    zones = [zone for zone in board.zones if zone.net in ("RF_P", "RF_N", "GND")]
    signal_tracks = {}
    for net in ("RF_P", "RF_N"):
        for layer in ("F.Cu", "B.Cu"):
            zone = next((z for z in zones if z.net == net and z.layer == layer), None)
            if zone:
                signal_tracks[(net, layer)] = bbox(zone.outline)
    plane = next(z for z in zones if z.net == "GND" and z.layer == "In1.Cu")
    gx0, gy0, gx1, gy1 = bbox(plane.outline)
    holes = [bbox(hole) for hole in plane.holes]
    bx0, by0, bx1, by1 = bbox(board.outline)
    h = board.dielectric_height("F.Cu", "B.Cu")
    h_um = h * U
    z_in1 = h_um - 0.2 * U
    z_in2 = 0.2 * U
    copper = 35.0

    signal_vias = [via for via in board.vias if via.net in ("RF_P", "RF_N")]
    ground_vias = [via for via in board.vias if via.net == "GND"]
    via_by_net = {via.net: via for via in signal_vias}
    if len(via_by_net) != 2:
        raise RuntimeError(f"expected two signal vias, got {len(signal_vias)}")

    FDTD = openEMS(EndCriteria=1e-3)
    FDTD.SetNumberOfTimeSteps(80000)
    FDTD.SetGaussExcite(F_MAX / 2, F_MAX / 2)
    FDTD.SetBoundaryCond(["PML_8", "PML_8", "PML_8", "PML_8", "PEC", "MUR"])
    CSX = ContinuousStructure()
    FDTD.SetCSX(CSX)
    mesh = CSX.GetGrid()
    mesh.SetDeltaUnit(1e-6)

    margin = 3000
    for axis, start, stop in (
        ("x", bx0 * U - margin, bx1 * U + margin),
        ("y", by0 * U - margin, by1 * U + margin),
        ("z", -1000, 4000),
    ):
        mesh.AddLine(axis, [start, stop])
        mesh.SmoothMeshLines(axis, resolution_um, ratio=1.5)
    xs = [bx0 * U, bx1 * U, gx0 * U, gx1 * U]
    ys = [by0 * U, by1 * U, gy0 * U, gy1 * U]
    for (x0, y0, x1, y1) in signal_tracks.values():
        xs += [x0 * U, x1 * U]
        ys += [y0 * U, y1 * U]
    for via in signal_vias + ground_vias:
        xs += [(via.at[0] - via.size / 2) * U, (via.at[0] + via.size / 2) * U]
        ys += [(via.at[1] - via.size / 2) * U, (via.at[1] + via.size / 2) * U]
    for hx0, hy0, hx1, hy1 in holes:
        xs += [hx0 * U, hx1 * U]
        ys += [hy0 * U, hy1 * U]
    mesh.AddLine("x", xs)
    mesh.AddLine("y", ys)
    mesh.SmoothMeshLines("x", resolution_um, ratio=1.5)
    mesh.SmoothMeshLines("y", resolution_um, ratio=1.5)
    mesh.SmoothMeshLines("z", resolution_um, ratio=1.5)
    # Keep the 35 um copper layers on explicit cell boundaries.  Smoothing
    # before adding these lines prevents the thin layers from being merged
    # away and discarded by the FDTD engine.
    mesh.AddLine("z", [
        0, copper,
        z_in2 - copper / 2, z_in2 + copper / 2,
        z_in1 - copper / 2, z_in1 + copper / 2,
        h_um - copper, h_um,
    ])

    substrate = CSX.AddMaterial("FR4", epsilon=ER, kappa=2 * math.pi * F_MAX * EPS0 * ER * LOSS_TANGENT)
    substrate.AddBox([bx0 * U, by0 * U, 0], [bx1 * U, by1 * U, h_um])

    # Top and bottom differential traces from the actual filled zones.
    for (net, layer), (x0, y0, x1, y1) in signal_tracks.items():
        metal = CSX.AddMetal(f"{net}_{layer}")
        if layer == "F.Cu":
            z0, z1 = h_um - copper, h_um
        else:
            z0, z1 = 0.0, copper
        metal.AddBox([x0 * U, y0 * U, z0], [x1 * U, y1 * U, z1], priority=10)

    # Inner ground planes with exact rectangular antipads around signal vias.
    for layer, z_plane in (("In1.Cu", z_in1), ("In2.Cu", z_in2)):
        ground = CSX.AddMetal(f"gnd_{layer}")
        for x0, y0, x1, y1 in split_plane((gx0 * U, gy0 * U, gx1 * U, gy1 * U),
                                          [(hx0 * U, hy0 * U, hx1 * U, hy1 * U) for hx0, hy0, hx1, hy1 in holes]):
            ground.AddBox(
                [x0, y0, z_plane - copper / 2],
                [x1, y1, z_plane + copper / 2],
                priority=10,
            )

    # Signal and ground via barrels.
    for via in signal_vias:
        metal = CSX.AddMetal(f"via_{via.net}")
        metal.AddCylinder([via.at[0] * U, via.at[1] * U, 0], [via.at[0] * U, via.at[1] * U, h_um],
                          via.size / 2 * U, priority=100)
    for via in ground_vias:
        metal = CSX.AddMetal(f"gnd_via_{via.at[0]:.2f}_{via.at[1]:.2f}")
        metal.AddCylinder([via.at[0] * U, via.at[1] * U, 0], [via.at[0] * U, via.at[1] * U, h_um],
                          via.size / 2 * U, priority=100)

    # Four single-ended 50 ohm ports: top P/N and bottom P/N.
    ports = []
    top_y = {net: (y0 + y1) / 2 for (net, layer), (x0, y0, x1, y1) in signal_tracks.items() if layer == "F.Cu"}
    bottom_y = {net: (y0 + y1) / 2 for (net, layer), (x0, y0, x1, y1) in signal_tracks.items() if layer == "B.Cu"}
    top_half = {net: (y1 - y0) / 2 for (net, layer), (x0, y0, x1, y1) in signal_tracks.items() if layer == "F.Cu"}
    bottom_half = {net: (y1 - y0) / 2 for (net, layer), (x0, y0, x1, y1) in signal_tracks.items() if layer == "B.Cu"}
    port_defs = [
        (1, "RF_P", "top"),
        (2, "RF_N", "top"),
        (3, "RF_P", "bottom"),
        (4, "RF_N", "bottom"),
    ]
    for number, net, side in port_defs:
        if side == "top":
            y = top_y[net] * U
            half = top_half[net] * U
            start = [3.5 * U, y - half, h_um]
            stop = [3.5 * U, y + half, z_in1 + copper / 2]
        else:
            y = bottom_y[net] * U
            half = bottom_half[net] * U
            start = [26.5 * U, y - half, z_in2 - copper / 2]
            stop = [26.5 * U, y + half, 0.0]
        excite = 1.0 if number == excite_port else 0.0
        ports.append(FDTD.AddLumpedPort(number, 50, start, stop, "z", excite=excite,
                                        priority=100, edges2grid="all"))

    CSX.Write2XML(str(sim_path / "model.xml"))
    FDTD.Run(str(sim_path), cleanup=False)
    f = np.linspace(1e9, F_MAX, 701)
    for port in ports:
        port.CalcPort(str(sim_path), f, ref_impedance=50)
    incident = ports[excite_port - 1].uf_inc
    columns = {}
    for index, port in enumerate(ports, start=1):
        columns[index] = port.uf_ref / incident
    return f, columns, {
        "resolution_um": resolution_um,
        "top_ports_y_mm": {net: y for net, y in top_y.items()},
        "bottom_ports_y_mm": {net: y for net, y in bottom_y.items()},
        "signal_vias": [{"net": via.net, "at_mm": list(via.at), "diameter_mm": via.size} for via in signal_vias],
        "ground_vias": len(ground_vias),
        "plane_holes_mm": [list(hole) for hole in holes],
        "substrate_height_mm": h,
    }


def run_case(board, sim_dir: Path, resolution: int, excite: int):
    sim_dir.mkdir(parents=True, exist_ok=True)
    return build_model(board, sim_dir, resolution, excite)


def mixed_mode(s: np.ndarray) -> dict:
    # s[i, j] is S_{i+1, j+1}.  Ports: 1 top P, 2 top N, 3 bottom P, 4 bottom N.
    sdd11 = 0.5 * (s[0, 0] - s[0, 1] - s[1, 0] + s[1, 1])
    sdd21 = 0.5 * (s[2, 0] - s[2, 1] - s[3, 0] + s[3, 1])
    scd21 = 0.5 * (s[2, 0] - s[2, 1] + s[3, 0] - s[3, 1])
    return {"sdd11": sdd11, "sdd21": sdd21, "scd21": scd21}


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "em-evidence/1",
        "pattern": "P05",
        "evidence_class": "four_port_full_wave_simulation_with_extracted_geometry",
        "solver": {"name": "openEMS", "version": "0.37.0", "csxcad": "0.7.0"},
        "geometry_source": "native KiCad filled differential zones, vias and inner-plane antipads",
        "excitation": f"Gaussian, 1-{F_MAX/1e9:.0f} GHz",
        "reference_impedance_ohm": 50,
        "mixed_mode_convention": "Sdd=(S11-S12-S21+S22)/2; Scd21=(S31-S32+S41-S42)/2",
        "variants": {},
    }
    for name, board_path in VARIANTS.items():
        board = parse_board(board_path)
        columns = {}
        geometry = None
        for excite in (1, 2, 3, 4):
            sim_dir = EVIDENCE / name / f"sim_coarse_{excite}"
            if sim_dir.exists():
                shutil.rmtree(sim_dir)
            f, cols, geom = run_case(board, sim_dir, COARSE_UM, excite)
            geometry = geom
            columns.update({(number, excite): value for number, value in cols.items()})
            shutil.rmtree(sim_dir, ignore_errors=True)
        s = np.zeros((4, 4, len(f)), dtype=complex)
        for i in range(4):
            for j in range(4):
                s[i, j] = columns[(i + 1, j + 1)]
        mm = mixed_mode(s)
        # Fine mesh convergence on both differential input columns.  These
        # two columns contain every term needed by Sdd11, Sdd21 and Scd21.
        fine_s = np.zeros((4, 4, len(f)), dtype=complex)
        for excite in (1, 2):
            fine_f, fine_cols, fine_geom = run_case(board, EVIDENCE / name / f"sim_fine_{excite}", FINE_UM, excite)
            for i in range(4):
                fine_s[i, excite - 1] = fine_cols[i + 1]
            shutil.rmtree(EVIDENCE / name / f"sim_fine_{excite}", ignore_errors=True)
        fine_mm = mixed_mode(fine_s)

        def at_frequency(array, freq):
            return array[np.argmin(abs(f - freq))]

        coarse = {
            "sdd11_db": 20 * np.log10(abs(at_frequency(mm["sdd11"], 5e9)) + 1e-15),
            "sdd21_db": 20 * np.log10(abs(at_frequency(mm["sdd21"], 5e9)) + 1e-15),
            "scd21_db": 20 * np.log10(abs(at_frequency(mm["scd21"], 5e9)) + 1e-15),
            "sdd11_mag": float(abs(at_frequency(mm["sdd11"], 5e9))),
            "sdd21_mag": float(abs(at_frequency(mm["sdd21"], 5e9))),
            "scd21_mag": float(abs(at_frequency(mm["scd21"], 5e9))),
        }
        fine = {
            "sdd11_db": 20 * np.log10(abs(at_frequency(fine_mm["sdd11"], 5e9)) + 1e-15),
            "sdd21_db": 20 * np.log10(abs(at_frequency(fine_mm["sdd21"], 5e9)) + 1e-15),
            "scd21_db": 20 * np.log10(abs(at_frequency(fine_mm["scd21"], 5e9)) + 1e-15),
        }
        # Committed CSVs: coarse full 4x4 and fine differential column.
        out_dir = EVIDENCE / name
        out_dir.mkdir(parents=True, exist_ok=True)
        with (out_dir / "s_parameters_coarse.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["frequency_hz", "s11_db", "s21_db", "s31_db", "s41_db",
                             "s12_db", "s22_db", "s32_db", "s42_db",
                             "s13_db", "s23_db", "s33_db", "s43_db",
                             "s14_db", "s24_db", "s34_db", "s44_db"])
            for k in range(len(f)):
                row = [f"{f[k]:.6e}"]
                for i in range(4):
                    for j in range(4):
                        row.append(f"{20*math.log10(abs(s[i,j,k])+1e-15):.6f}")
                writer.writerow(row)
        with (out_dir / "mixed_mode_coarse.csv").open("w", newline="", encoding="utf-8") as handle:
            writer = csv.writer(handle)
            writer.writerow(["frequency_hz", "sdd11_db", "sdd21_db", "scd21_db"])
            for k in range(len(f)):
                writer.writerow([
                    f"{f[k]:.6e}",
                    f"{20*math.log10(abs(mm['sdd11'][k])+1e-15):.6f}",
                    f"{20*math.log10(abs(mm['sdd21'][k])+1e-15):.6f}",
                    f"{20*math.log10(abs(mm['scd21'][k])+1e-15):.6f}",
                ])
        # Group delay of Sdd21.
        phase = np.unwrap(np.angle(mm["sdd21"]))
        omega = 2 * np.pi * f
        group_delay = -np.gradient(phase, omega)
        delay_at_5g = float(np.interp(5e9, f, group_delay))
        result["variants"][name] = {
            "board": str(board_path.relative_to(ROOT)),
            "board_sha256": sha256(board_path),
            "geometry": geometry,
            "coarse": coarse,
            "fine": fine,
            "mesh_convergence": {
                "resolution_coarse_um": COARSE_UM,
                "resolution_fine_um": FINE_UM,
                "sdd11_db_delta": abs(fine["sdd11_db"] - coarse["sdd11_db"]),
                "sdd21_db_delta": abs(fine["sdd21_db"] - coarse["sdd21_db"]),
                "scd21_db_delta": abs(fine["scd21_db"] - coarse["scd21_db"]),
            },
            "group_delay_at_5ghz_s": delay_at_5g,
        }
        print(f"P05 {name}: coarse Sdd21={coarse['sdd21_db']:.3f} dB, "
              f"Scd21={coarse['scd21_db']:.3f} dB, fine delta={result['variants'][name]['mesh_convergence']['sdd21_db_delta']:.3f} dB",
              flush=True)

    sym = result["variants"]["symmetric"]
    asym = result["variants"]["asymmetric"]
    result["comparison"] = {
        "sdd21_at_5ghz_db": {"symmetric": sym["coarse"]["sdd21_db"], "asymmetric": asym["coarse"]["sdd21_db"]},
        "sdd11_at_5ghz_db": {"symmetric": sym["coarse"]["sdd11_db"], "asymmetric": asym["coarse"]["sdd11_db"]},
        "scd21_at_5ghz_db": {"symmetric": sym["coarse"]["scd21_db"], "asymmetric": asym["coarse"]["scd21_db"]},
        "mode_conversion_penalty_db": asym["coarse"]["scd21_db"] - sym["coarse"]["scd21_db"],
        "delay_imbalance_s": asym["group_delay_at_5ghz_s"] - sym["group_delay_at_5ghz_s"],
    }
    mesh_deltas = {
        name: {
            "sdd11_db": result["variants"][name]["mesh_convergence"]["sdd11_db_delta"],
            "sdd21_db": result["variants"][name]["mesh_convergence"]["sdd21_db_delta"],
            "scd21_db": result["variants"][name]["mesh_convergence"]["scd21_db_delta"],
        }
        for name in VARIANTS
    }
    mesh_passed = all(
        abs(item["sdd21_db"]) <= 1.0
        and abs(item["sdd11_db"]) <= 1.0
        and abs(item["scd21_db"]) <= 1.0
        for item in mesh_deltas.values()
    )
    result["mesh_convergence"] = {
        "criterion_db": 1.0,
        "deltas": mesh_deltas,
        "passed": mesh_passed,
    }
    if sym["coarse"]["sdd21_db"] < -60 or asym["coarse"]["sdd21_db"] < -60:
        result["status"] = "failed"
        result["failure"] = (
            "The four-port model reports no meaningful differential transmission "
            "(Sdd21 below -60 dB). Treat these numbers as a model construction "
            "failure, not a physical result."
        )
    elif not mesh_passed:
        result["status"] = "blocked"
        result["failure"] = (
            "The four-port model now uses the actual conductors, but mesh refinement "
            "from 400 to 320 um changes Sdd21 by more than 1 dB and the solver "
            "reached the maximum timesteps before the end criterion. The result is "
            "not converged."
        )
    else:
        result["status"] = "complete"
    (EVIDENCE / "p05_evidence.json").write_text(json.dumps(result, indent=2, default=float) + "\n", encoding="utf-8")
    sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))
    from svg_plot import line_plot

    for name in VARIANTS:
        rows = list(csv.DictReader((EVIDENCE / name / "mixed_mode_coarse.csv").open(encoding="utf-8")))
        freq = [float(row["frequency_hz"]) for row in rows]
        series = [(key.upper(), [(float(row["frequency_hz"]), float(row[key])) for row in rows], colour)
                  for key, colour in (("sdd11_db", "#1f77b4"), ("sdd21_db", "#d62728"), ("scd21_db", "#2ca02c"))]
        line_plot(EVIDENCE / name / "mixed_mode.svg", series,
                  f"P05 {name}: mixed-mode S-parameters", "frequency (Hz)", "magnitude (dB)", x_log=True)
    lines = [
        "# P05 differential-transition evidence",
        "",
        "Evidence class: **four-port full-wave simulation with geometry extracted from the native KiCad board**.",
        "",
        "| variant | Sdd21 at 5 GHz | Sdd11 at 5 GHz | Scd21 at 5 GHz | group delay at 5 GHz |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name in ("symmetric", "asymmetric"):
        item = result["variants"][name]
        lines.append(f"| {name} | {item['coarse']['sdd21_db']:.3f} dB | {item['coarse']['sdd11_db']:.3f} dB | "
                     f"{item['coarse']['scd21_db']:.3f} dB | {item['group_delay_at_5ghz_s']*1e12:.2f} ps |")
    lines += [
        "",
        f"Mode-conversion penalty: **{result['comparison']['mode_conversion_penalty_db']:.3f} dB**.",
        f"Propagation-delay imbalance: **{result['comparison']['delay_imbalance_s']*1e12:.3f} ps**.",
        "",
        "The full 4x4 single-ended matrix is in `s_parameters_coarse.csv`.  Mixed-mode terms use "
        "the convention recorded in the JSON.  Mesh convergence is reported for the differential "
        "input column; solver caches are removed.",
    ]
    if result["status"] != "complete":
        lines += ["", f"**MODEL {result['status'].upper()}:** " + result["failure"]]
    (EVIDENCE / "P05-REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result["comparison"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
