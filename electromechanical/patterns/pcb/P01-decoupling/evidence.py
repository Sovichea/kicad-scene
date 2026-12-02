"""Generate P01 PDN evidence from the native boards and ngspice.

The trace resistance and inductance are extracted from the actual routed
copper.  Capacitor ESR/ESL values are explicitly assumed and are identical in
both variants, so the local-versus-remote difference is attributable to the
board geometry.  Results are simulation evidence, not measurement.
"""

from __future__ import annotations

import csv
import hashlib
import heapq
import json
import math
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "electromechanical" / "lib"))
sys.path.insert(0, str(ROOT / "tools"))

from board_geometry import (  # noqa: E402
    Board,
    microstrip_inductance_per_mm,
    parse_board,
    trace_resistance,
    via_inductance,
)
from em_toolchain import discover_executable  # noqa: E402
from svg_plot import line_plot  # noqa: E402

VARIANTS = {
    "local": HERE / "design" / "local" / "p01_local.kicad_pcb",
    "remote": HERE / "design" / "remote" / "p01_remote.kicad_pcb",
}
EVIDENCE = HERE / "evidence"
DESIGN_C1 = 100e-9
DESIGN_C2 = 10e-6
ESR_C1 = 0.020
ESL_C1 = 0.4e-9
ESR_C2 = 0.005
ESL_C2 = 1.0e-9
SOURCE_R = 0.05
LOAD_R = 10.0
STEP_A = 0.5
RISE_S = 10e-9


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def shortest_path(board: Board, net: str, start: tuple[float, float], end: tuple[float, float]) -> list[tuple[tuple[float, float], tuple[float, float], float]]:
    tracks = board.tracks_for(net)
    nodes = set()
    for track in tracks:
        nodes.add(track.start)
        nodes.add(track.end)

    def nearest(point: tuple[float, float]) -> tuple[float, float]:
        if point in nodes:
            return point
        return min(nodes, key=lambda candidate: math.dist(candidate, point))

    source = nearest(start)
    target = nearest(end)
    adjacency: dict[tuple[float, float], list[tuple[tuple[float, float], float, tuple[tuple[float, float], tuple[float, float], float]]]] = {node: [] for node in nodes}
    for track in tracks:
        weight = track.length
        adjacency[track.start].append((track.end, weight, (track.start, track.end, track.width)))
        adjacency[track.end].append((track.start, weight, (track.start, track.end, track.width)))
    distances = {source: 0.0}
    previous: dict[tuple[float, float], tuple[tuple[float, float], tuple[tuple[float, float], tuple[float, float], float]]] = {}
    queue = [(0.0, source)]
    while queue:
        distance, node = heapq.heappop(queue)
        if distance != distances.get(node):
            continue
        if node == target:
            break
        for neighbour, weight, info in adjacency[node]:
            new_distance = distance + weight
            if new_distance < distances.get(neighbour, float("inf")):
                distances[neighbour] = new_distance
                previous[neighbour] = (node, info)
                heapq.heappush(queue, (new_distance, neighbour))
    if target not in distances:
        raise RuntimeError(f"no {net} path from {source} to {target}")
    path = []
    node = target
    while node != source:
        parent, info = previous[node]
        path.append(info)
        node = parent
    path.reverse()
    return path


def trace_model(path: list[tuple[tuple[float, float], tuple[float, float], float]], height: float) -> dict:
    resistance = 0.0
    inductance = 0.0
    length = 0.0
    for start, end, width in path:
        segment_length = math.dist(start, end)
        length += segment_length
        resistance += trace_resistance(segment_length, width, 0.035)
        inductance += microstrip_inductance_per_mm(width, height) * segment_length
    return {"length_mm": length, "resistance_ohm": resistance, "inductance_h": inductance}


def write_netlist(path: Path, model: dict, transient: bool, tstep: str, include_bulk: bool = True) -> None:
    lines = ["* P01 extracted PDN model", "V1 src 0 DC 5 AC 0", f"Rsrc src n1 {SOURCE_R:.9g}",
             f"Rload_tr n1 n2 {model['load']['resistance_ohm']:.12g}",
             f"Lload_tr n2 vdd {model['load']['inductance_h']:.12g}",
             f"Rc1 vdd c1n {model['c1']['resistance_ohm'] + ESR_C1:.12g}",
             f"Lc1 c1n c1p {model['c1']['inductance_h'] + ESL_C1:.12g}",
             f"Cc1 c1p 0 {DESIGN_C1:.12g}"]
    if include_bulk:
        lines += [
            f"Rc2 vdd c2n {model['c2']['resistance_ohm'] + ESR_C2:.12g}",
            f"Lc2 c2n c2p {model['c2']['inductance_h'] + ESL_C2:.12g}",
            f"Cc2 c2p 0 {DESIGN_C2:.12g}",
        ]
    if transient:
        rise = RISE_S
        lines += [
            f"Istep vdd 0 PWL(0 0 1u 0 {1e-6 + rise:.9g} {STEP_A} 10u {STEP_A} {10e-6 + rise:.9g} 0 20u 0)",
            ".control",
            f"tran {tstep} 20u",
            "wrdata tran.csv v(vdd)",
            ".endc",
        ]
    else:
        lines += [
            "Iac vdd 0 AC 1",
            f"Rload vdd 0 1e12",
            ".control",
            "ac dec 240 1k 100Meg",
            "wrdata ac.csv v(vdd)",
            ".endc",
        ]
    lines.append(".end")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def run_ngspice(ngspice: Path, directory: Path, netlist: Path) -> None:
    result = subprocess.run([str(ngspice), "-b", "-o", "ngspice.log", netlist.name],
                            cwd=directory, capture_output=True, text=True, timeout=300)
    if result.returncode != 0:
        raise RuntimeError(f"ngspice failed: {result.stdout[-500:]} {result.stderr[-500:]}")
    log = (directory / "ngspice.log").read_text(encoding="utf-8", errors="replace")
    if "Error" in log and "no error" not in log.lower():
        raise RuntimeError(f"ngspice log error: {log[-800:]}")


def read_wrdata(path: Path) -> list[tuple[float, float]]:
    points = []
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            parts = line.split()
            if len(parts) >= 2:
                try:
                    if len(parts) >= 3:
                        points.append((float(parts[0]), math.hypot(float(parts[1]), float(parts[2]))))
                    else:
                        points.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    continue
    return points


def metrics(points: list[tuple[float, float]]) -> dict:
    after = [(t, v) for t, v in points if t >= 1.1e-6]
    if not after:
        after = points
    window = [(t, v) for t, v in points if 1.0e-6 <= t <= 1.03e-6] or after
    minimum = min(after, key=lambda item: item[1])
    window_minimum = min(window, key=lambda item: item[1])
    maximum = max(after, key=lambda item: item[1])
    return {
        "min_v": minimum[1],
        "min_time_s": minimum[0],
        "max_v": maximum[1],
        "droop_v": 5.0 - minimum[1],
        "droop_initial_v": 5.0 - window_minimum[1],
        "droop_initial_time_s": window_minimum[0],
    }


def main() -> int:
    ngspice = discover_executable("ngspice")
    if ngspice is None:
        raise SystemExit("ngspice not found; run python tools/em_toolchain.py install --profile circuit --yes")
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "em-evidence/1",
        "pattern": "P01",
        "evidence_class": "simulation_with_extracted_parameters",
        "tool": {
            "ngspice": "47",
            "python": sys.version.split()[0],
            "kicad_scene": "0.1.0",
        },
        "assumptions": [
            "100 nF C1: ESR 20 mOhm, ESL 0.4 nH (assumed, same in both variants)",
            "10 uF C2: ESR 5 mOhm, ESL 1.0 nH (assumed, same in both variants)",
            "FR-4 epsilon_r 4.4 and 0.2 mm F.Cu-to-In1.Cu dielectric from the native stackup",
            "copper resistivity 1.72e-8 Ohm m at 20 C; 35 um outer copper",
            "ideal 5 V source with 50 mOhm series resistance",
            "transient load step 0.5 A with 10 ns linear rise",
        ],
        "variants": {},
        "convergence": {},
    }
    for name, board_path in VARIANTS.items():
        board = parse_board(board_path)
        height = board.dielectric_height("F.Cu", "In1.Cu")
        c1 = board.footprints["C1"].pads["1"].at
        c2 = board.footprints["C2"].pads["1"].at
        load = board.footprints["R1"].pads["1"].at
        source = board.footprints["J1"].pads["1"].at
        model = {
            "source": source,
            "c1_pad": c1,
            "c2_pad": c2,
            "load_pad": load,
            "dielectric_height_mm": height,
            "c1": trace_model(shortest_path(board, "+5V", source, c1), height),
            "c2": trace_model(shortest_path(board, "+5V", source, c2), height),
            "load": trace_model(shortest_path(board, "+5V", source, load), height),
            "ground_via_count": len(board.vias_for("GND")),
            "ground_via_inductance_h": via_inductance(board.stackup.get("dielectric_total", 1.6), 0.6),
        }
        directory = EVIDENCE / name
        directory.mkdir(parents=True, exist_ok=True)
        ac_netlist = directory / "pdn_ac.cir"
        tran_netlist = directory / "pdn_tran.cir"
        write_netlist(ac_netlist, model, False, "10n")
        write_netlist(tran_netlist, model, True, "10n")
        run_ngspice(ngspice, directory, ac_netlist)
        run_ngspice(ngspice, directory, tran_netlist)
        ac = read_wrdata(directory / "ac.csv")
        tran = read_wrdata(directory / "tran.csv")
        impedance = [(freq, voltage) for freq, voltage in ac]
        minimum = min(impedance, key=lambda item: item[1])

        def at(freq: float) -> float:
            return min(impedance, key=lambda item: abs(item[0] - freq))[1]

        tran_metrics = metrics(tran)
        # Isolate the local capacitor by removing the fixed bulk capacitor.
        no_bulk = directory / "pdn_tran_no_bulk.cir"
        write_netlist(no_bulk, model, True, "10n", include_bulk=False)
        run_ngspice(ngspice, directory, no_bulk)
        no_bulk_points = read_wrdata(directory / "tran.csv")
        (directory / "tran_no_bulk.csv").write_text((directory / "tran.csv").read_text(encoding="utf-8"), encoding="utf-8")
        no_bulk_metrics = metrics(no_bulk_points)
        # Convergence: a second transient run at half the time step.
        fast = directory / "pdn_tran_fine.cir"
        write_netlist(fast, model, True, "5n")
        run_ngspice(ngspice, directory, fast)
        fine = read_wrdata(directory / "tran.csv")
        (directory / "tran_fine.csv").write_text((directory / "tran.csv").read_text(encoding="utf-8"), encoding="utf-8")
        fine_metrics = metrics(fine)
        # Re-run the nominal step to restore tran.csv for the committed plot.
        write_netlist(tran_netlist, model, True, "10n")
        run_ngspice(ngspice, directory, tran_netlist)
        tran = read_wrdata(directory / "tran.csv")
        tran_metrics = metrics(tran)
        result["variants"][name] = {
            "board": str(board_path.relative_to(ROOT)),
            "board_sha256": sha256(board_path),
            "schematic_sha256": sha256(board_path.with_suffix(".kicad_sch")),
            "model": model,
            "pdn": {
                "impedance_min_ohm": minimum[1],
                "impedance_min_hz": minimum[0],
                "impedance_at_1mhz_ohm": at(1e6),
                "impedance_at_10mhz_ohm": at(1e7),
                "impedance_at_100mhz_ohm": at(1e8),
            },
            "transient": tran_metrics,
            "transient_without_bulk": no_bulk_metrics,
            "convergence": {
                "tstep_s_nominal": 10e-9,
                "tstep_s_fine": 5e-9,
                "droop_delta_v": abs(tran_metrics["droop_v"] - fine_metrics["droop_v"]),
            },
        }
        result["convergence"][name] = result["variants"][name]["convergence"]
        line_plot(directory / "pdn_impedance.svg",
                  [(f"{name} |Z|", impedance, "#1f77b4" if name == "local" else "#d62728")],
                  f"P01 {name}: PDN impedance", "frequency (Hz)", "|Z| (ohm)", x_log=True, y_log=True)
        line_plot(directory / "load_step.svg",
                  [(name, tran, "#1f77b4" if name == "local" else "#d62728")],
                  f"P01 {name}: 0.5 A load step", "time (s)", "V(+5V) (V)")
        # A compact CSV is committed; the ngspice CSV itself is reproducible and kept too.
        (directory / "summary.json").write_text(
            json.dumps(result["variants"][name], indent=1) + "\n", encoding="utf-8")
    local = result["variants"]["local"]
    remote = result["variants"]["remote"]
    result["comparison"] = {
        "c1_trace_length_mm": {"local": local["model"]["c1"]["length_mm"], "remote": remote["model"]["c1"]["length_mm"]},
        "c1_trace_inductance_nh": {"local": local["model"]["c1"]["inductance_h"] * 1e9, "remote": remote["model"]["c1"]["inductance_h"] * 1e9},
        "droop_v": {"local": local["transient"]["droop_v"], "remote": remote["transient"]["droop_v"]},
        "droop_initial_v": {"local": local["transient"]["droop_initial_v"], "remote": remote["transient"]["droop_initial_v"]},
        "remote_penalty_v": remote["transient"]["droop_initial_v"] - local["transient"]["droop_initial_v"],
        "remote_penalty_ratio": remote["transient"]["droop_initial_v"] / local["transient"]["droop_initial_v"] if local["transient"]["droop_initial_v"] else None,
        "no_bulk_droop_initial_v": {"local": local["transient_without_bulk"]["droop_initial_v"], "remote": remote["transient_without_bulk"]["droop_initial_v"]},
        "no_bulk_remote_penalty_v": remote["transient_without_bulk"]["droop_initial_v"] - local["transient_without_bulk"]["droop_initial_v"],
    }
    result["analytical_checks"] = [
        {
            "name": "trace resistance from geometry",
            "method": "R = rho * L / (w * t) summed over routed +5V segments",
            "local_ohm": local["model"]["c1"]["resistance_ohm"],
            "remote_ohm": remote["model"]["c1"]["resistance_ohm"],
            "status": "computed",
        },
        {
            "name": "microstrip loop inductance",
            "method": "Hammerstad-Jensen Z0 and L = Z0 * sqrt(eps_eff) / c per unit length",
            "local_nh": local["model"]["c1"]["inductance_h"] * 1e9,
            "remote_nh": remote["model"]["c1"]["inductance_h"] * 1e9,
            "status": "computed",
        },
        {
            "name": "capacitor self-resonance",
            "method": "f = 1 / (2*pi*sqrt(ESL*C)), using the assumed ESL",
            "c1_hz": 1 / (2 * math.pi * math.sqrt(ESL_C1 * DESIGN_C1)),
            "c2_hz": 1 / (2 * math.pi * math.sqrt(ESL_C2 * DESIGN_C2)),
            "status": "computed",
        },
    ]
    if abs(result["comparison"]["remote_penalty_v"]) < 1e-6:
        result["comparison"]["note"] = "no numerical difference; investigate before claiming a placement effect"
    result["status"] = "complete"
    (HERE / "evidence" / "p01_evidence.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    # Human-readable compact report.
    lines = [
        "# P01 local versus remote decoupling evidence",
        "",
        f"Evidence class: **{result['evidence_class']}**.",
        "",
        "| variant | C1 trace (mm) | C1 loop L (nH) | |Z| at 10 MHz (ohm) | 30 ns droop, bulk (mV) | 30 ns droop, no bulk (mV) |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for name in ("local", "remote"):
        item = result["variants"][name]
        lines.append(
            f"| {name} | {item['model']['c1']['length_mm']:.3f} | "
            f"{item['model']['c1']['inductance_h'] * 1e9:.3f} | "
            f"{item['pdn']['impedance_at_10mhz_ohm']:.4f} | "
            f"{item['transient']['droop_initial_v'] * 1e3:.2f} | "
            f"{item['transient_without_bulk']['droop_initial_v'] * 1e3:.2f} |"
        )
    lines += [
        "",
        f"Remote placement penalty with bulk C2: **{result['comparison']['remote_penalty_v'] * 1e3:.2f} mV** "
        f"({result['comparison']['remote_penalty_ratio']:.2f}x local droop).",
        f"With C2 removed to isolate C1: **{result['comparison']['no_bulk_remote_penalty_v'] * 1e3:.2f} mV** additional droop.",
        "",
        "Capacitor ESR/ESL are assumed and identical in both variants.  The comparison isolates "
        "the actual routed C1 branch geometry and is not a measurement of a physical coupon.",
        "",
        "## Reproduce",
        "",
        "```powershell",
        '& "C:/Program Files/KiCad/10.0/bin/python.exe" generate.py',
        "python evidence.py",
        "```",
    ]
    (HERE / "evidence" / "P01-REPORT.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result["comparison"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
