"""Generate P11 Kelvin-sense evidence from the actual copper routing.

Run with the system Python; ngspice is discovered through the project
toolchain.  Trace resistance is computed from the native track lengths and
widths.  The shunt TCR is an explicit assumption.  The result is simulation
evidence, not a physical shunt measurement.
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))
sys.path.insert(0, str(ROOT / "tools"))

from board_geometry import parse_board, shortest_path, trace_resistance  # noqa: E402
from em_toolchain import discover_executable  # noqa: E402
from svg_plot import line_plot  # noqa: E402

VARIANTS = {
    "kelvin": HERE / "design" / "kelvin" / "p11_kelvin.kicad_pcb",
    "shared": HERE / "design" / "shared" / "p11_shared.kicad_pcb",
}
EVIDENCE = HERE / "evidence"
SHUNT_NOMINAL = 0.010
SHUNT_TCR = 50e-6
COPPER_TCR = 0.00393
COPPER_THICKNESS = 0.035
TAP_P = (8.0, 6.0)
TAP_N = (12.0, 15.0)
PAD_TOLERANCE_MM = 0.05


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def path_resistance(board, net: str, start, end) -> dict:
    path = shortest_path(board, net, start, end)
    resistance = sum(trace_resistance(track.length, track.width, COPPER_THICKNESS) for track in path)
    return {
        "length_mm": sum(track.length for track in path),
        "resistance_ohm": resistance,
        "segments": [{"length_mm": track.length, "width_mm": track.width} for track in path],
    }


def pad_connections(board, ref: str, number: str):
    pad = board.footprints[ref].pads[number]
    tracks = [
        track for track in board.tracks
        if track.net == pad.net and (
            math.dist(track.start, pad.at) <= PAD_TOLERANCE_MM
            or math.dist(track.end, pad.at) <= PAD_TOLERANCE_MM
        )
    ]
    return pad, tracks


def connectivity(board, variant: str) -> dict:
    pads = {}
    for ref, number in (
        ("R1", "1"), ("R1", "2"), ("R1", "3"), ("R1", "4"),
        ("J1", "1"), ("J1", "2"), ("J2", "1"), ("J2", "2"),
    ):
        pad, tracks = pad_connections(board, ref, number)
        pads[f"{ref}.{number}"] = {
            "net": pad.net,
            "connected_tracks": len(tracks),
            "at_mm": [round(pad.at[0], 4), round(pad.at[1], 4)],
        }
    force_path = all(
        pads[key]["connected_tracks"] >= 1
        for key in ("R1.1", "R1.4", "J1.1", "J1.2")
    )
    if variant == "kelvin":
        checks = {
            "kelvin_sense_pads_connected": (
                pads["R1.2"]["connected_tracks"] >= 1
                and pads["R1.3"]["connected_tracks"] >= 1
            ),
            "kelvin_sense_connector_connected": (
                pads["J2.1"]["connected_tracks"] >= 1
                and pads["J2.2"]["connected_tracks"] >= 1
            ),
            "kelvin_sense_nets": (
                pads["R1.2"]["net"] == "SENSE_P"
                and pads["R1.3"]["net"] == "SENSE_N"
                and pads["J2.1"]["net"] == "SENSE_P"
                and pads["J2.2"]["net"] == "SENSE_N"
            ),
            "force_path_connected": force_path,
        }
    else:
        checks = {
            "shared_sense_pads_floating": (
                pads["R1.2"]["connected_tracks"] == 0
                and pads["R1.3"]["connected_tracks"] == 0
            ),
            "shared_taps_on_force": (
                pads["J2.1"]["net"] == "FORCE_P"
                and pads["J2.2"]["net"] == "FORCE_N"
                and pads["J2.1"]["connected_tracks"] >= 1
                and pads["J2.2"]["connected_tracks"] >= 1
            ),
            "force_path_connected": force_path,
        }
    checks["all_checks"] = all(checks.values())
    return {
        "pad_tolerance_mm": PAD_TOLERANCE_MM,
        "pads": pads,
        "checks": checks,
    }


def write_netlist(path: Path, model: dict, temperature: float) -> None:
    lines = [
        "* P11 extracted force and sense copper",
        f".temp {temperature}",
        ".options tnom=20",
        "I1 0 fp 0",
        "Vret fn 0 0",
    ]
    if model["kelvin"]:
        lines += [
            f"Rfp fp sp {model['force_p_ohm']:.12g} tc1={COPPER_TCR}",
            f"Rsh sp sn {SHUNT_NOMINAL:.12g} tc1={SHUNT_TCR}",
            f"Rfn sn fn {model['force_n_ohm']:.12g} tc1={COPPER_TCR}",
        ]
    else:
        lines += [
            f"Rfp1 fp tap_p {model['rest_p_ohm']:.12g} tc1={COPPER_TCR}",
            f"Rfp2 tap_p sp {model['extra_p_ohm']:.12g} tc1={COPPER_TCR}",
            f"Rsh sp sn {SHUNT_NOMINAL:.12g} tc1={SHUNT_TCR}",
            f"Rfn1 sn tap_n {model['extra_n_ohm']:.12g} tc1={COPPER_TCR}",
            f"Rfn2 tap_n fn {model['rest_n_ohm']:.12g} tc1={COPPER_TCR}",
        ]
    vectors = "v(sp) v(sn)" if model["kelvin"] else "v(tap_p) v(tap_n) v(sp) v(sn)"
    lines += [
        ".control",
        "dc I1 0 10 0.5",
        f"wrdata dc.csv {vectors}",
        ".endc",
        ".end",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def read_csv(path: Path) -> list[list[float]]:
    rows = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        parts = line.split()
        if len(parts) >= 3:
            try:
                rows.append([float(value) for value in parts])
            except ValueError:
                continue
    return rows


def main() -> int:
    ngspice = discover_executable("ngspice")
    if ngspice is None:
        raise SystemExit("ngspice not found; run the circuit profile install first")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "em-evidence/1",
        "pattern": "P11",
        "evidence_class": "simulation_with_extracted_geometry_and_assumed_shunt_tcr",
        "tool": {"ngspice": "47", "python": sys.version.split()[0]},
        "assumptions": [
            "shunt nominal 10 mOhm, TCR 50 ppm/K",
            "copper 35 um, resistivity 1.72e-8 Ohm m at 20 C, TCR 0.00393/K",
            "meter uses the 10 mOhm nominal value at every temperature",
            "sense input current is negligible",
        ],
        "variants": {},
    }
    for name, board_path in VARIANTS.items():
        board = parse_board(board_path)
        r1 = board.footprints["R1"]
        j1 = board.footprints["J1"]
        j2 = board.footprints["J2"]
        force_p = path_resistance(board, "FORCE_P", j1.pads["1"].at, r1.pads["1"].at)
        force_n = path_resistance(board, "FORCE_N", j1.pads["2"].at, r1.pads["4"].at)
        is_kelvin = name == "kelvin"
        if is_kelvin:
            sense_p = path_resistance(board, "SENSE_P", r1.pads["2"].at, j2.pads["1"].at)
            sense_n = path_resistance(board, "SENSE_N", r1.pads["3"].at, j2.pads["2"].at)
            extra_p = 0.0
            extra_n = 0.0
        else:
            tap_p_path = path_resistance(board, "FORCE_P", j1.pads["1"].at, TAP_P)
            tap_n_path = path_resistance(board, "FORCE_N", j1.pads["2"].at, TAP_N)
            # The force path is split at the sense tap.  Use the measured
            # segment lengths rather than a guessed fraction.
            extra_p = path_resistance(board, "FORCE_P", TAP_P, r1.pads["1"].at)["resistance_ohm"]
            extra_n = path_resistance(board, "FORCE_N", r1.pads["4"].at, TAP_N)["resistance_ohm"]
            sense_p = path_resistance(board, "FORCE_P", TAP_P, j2.pads["1"].at)
            sense_n = path_resistance(board, "FORCE_N", j2.pads["2"].at, TAP_N)
        model = {
            "kelvin": is_kelvin,
            "force_p_ohm": force_p["resistance_ohm"],
            "force_n_ohm": force_n["resistance_ohm"],
            "extra_p_ohm": extra_p,
            "extra_n_ohm": extra_n,
            "rest_p_ohm": max(force_p["resistance_ohm"] - extra_p, 0.0),
            "rest_n_ohm": max(force_n["resistance_ohm"] - extra_n, 0.0),
            "sense_p_ohm": sense_p["resistance_ohm"],
            "sense_n_ohm": sense_n["resistance_ohm"],
        }
        variant_dir = EVIDENCE / name
        variant_dir.mkdir(parents=True, exist_ok=True)
        runs = {}
        for temperature in (20.0, 45.0):
            netlist = variant_dir / f"dc_{int(temperature)}c.cir"
            write_netlist(netlist, model, temperature)
            proc = subprocess.run([str(ngspice), "-b", "-o", "ngspice.log", netlist.name],
                                  cwd=variant_dir, capture_output=True, text=True, timeout=120)
            if proc.returncode != 0:
                raise RuntimeError(f"ngspice failed for {name} at {temperature} C")
            rows = read_csv(variant_dir / "dc.csv")
            points = []
            for row in rows:
                current = row[0]
                if is_kelvin:
                    sense = row[1] - row[3]  # wrdata repeats the scale per vector
                else:
                    sense = row[1] - row[3]
                measured = sense / SHUNT_NOMINAL
                points.append((current, (measured - current) / current * 100.0 if current else 0.0))
            runs[int(temperature)] = points
        if name == "kelvin":
            (variant_dir / "error_20c.csv").write_text(
                "current_a,error_percent\n" + "\n".join(f"{i:.6g},{e:.9g}" for i, e in runs[20]) + "\n",
                encoding="utf-8")
        else:
            (variant_dir / "error_20c.csv").write_text(
                "current_a,error_percent\n" + "\n".join(f"{i:.6g},{e:.9g}" for i, e in runs[20]) + "\n",
                encoding="utf-8")
        error_20 = max(abs(e) for _, e in runs[20])
        error_45 = max(abs(e) for _, e in runs[45])
        predicted_20 = (extra_p + extra_n) / SHUNT_NOMINAL * 100.0 if not is_kelvin else 0.0
        result["variants"][name] = {
            "board": str(board_path.relative_to(ROOT)),
            "board_sha256": sha256(board_path),
            "model": model,
            "connectivity": connectivity(board, name),
            "max_error_percent_20c": error_20,
            "max_error_percent_45c": error_45,
            "predicted_extra_copper_error_percent_20c": predicted_20,
            "temperature_error_growth_percent": error_45 - error_20,
        }
        line_plot(variant_dir / "error_vs_current.svg",
                  [("20 C", runs[20], "#1f77b4"), ("45 C", runs[45], "#d62728")],
                  f"P11 {name}: current measurement error", "force current (A)", "error (%)")
    kelvin = result["variants"]["kelvin"]
    shared = result["variants"]["shared"]
    result["comparison"] = {
        "error_20c_percent": {"kelvin": kelvin["max_error_percent_20c"], "shared": shared["max_error_percent_20c"]},
        "error_45c_percent": {"kelvin": kelvin["max_error_percent_45c"], "shared": shared["max_error_percent_45c"]},
        "shared_error_predicted_from_copper_percent": shared["predicted_extra_copper_error_percent_20c"],
        "kelvin_sense_path_ohm": kelvin["model"]["sense_p_ohm"] + kelvin["model"]["sense_n_ohm"],
    }
    result["status"] = "complete"
    (EVIDENCE / "p11_evidence.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# P11 Kelvin-sensing evidence",
        "",
        "Evidence class: **simulation with geometry-extracted copper resistance and an assumed shunt TCR**.",
        "",
        "| variant | extra copper error at 20 C | error at 45 C | predicted copper error |",
        "| --- | ---: | ---: | ---: |",
        f"| kelvin | {kelvin['max_error_percent_20c']:.4f}% | {kelvin['max_error_percent_45c']:.4f}% | {kelvin['predicted_extra_copper_error_percent_20c']:.4f}% |",
        f"| shared | {shared['max_error_percent_20c']:.4f}% | {shared['max_error_percent_45c']:.4f}% | {shared['predicted_extra_copper_error_percent_20c']:.4f}% |",
        "",
        "The Kelvin variant uses the shunt's dedicated sense pads. The shared variant taps the force traces, "
        "so the measured voltage includes the copper drop between the tap and the shunt. "
        "The shunt TCR is assumed, not measured. This is not a calibrated current-sense accuracy claim.",
        "",
        "## Native connectivity",
        "",
        "| variant | R1.2 tracks | R1.3 tracks | J2.1 tracks | J2.2 tracks | checks |",
        "| --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for name in ("kelvin", "shared"):
        pads = result["variants"][name]["connectivity"]["pads"]
        checks = result["variants"][name]["connectivity"]["checks"]
        lines.append(
            f"| {name} | {pads['R1.2']['connected_tracks']} | "
            f"{pads['R1.3']['connected_tracks']} | "
            f"{pads['J2.1']['connected_tracks']} | "
            f"{pads['J2.2']['connected_tracks']} | "
            f"{'pass' if checks['all_checks'] else 'fail'} |"
        )
    lines += [
        "",
        "Connectivity uses actual track endpoints within 0.05 mm of the pad centre. "
        "Net names alone are not accepted as proof of connection. The shared variant "
        "intentionally leaves the shunt sense pads floating and taps the force traces at J2.",
    ]
    (EVIDENCE / "P11-REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result["comparison"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
