#!/usr/bin/env python3
"""Small independent smoke tests for the optional engineering toolchain.

These tests are deliberately separate from the pattern evidence.  They answer
"can this installed tool solve a known problem?" before a pattern is trusted.
"""

from __future__ import annotations

import json
import math
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from em_toolchain import discover_executable  # noqa: E402


def run_rc(ngspice: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="em-rc-") as temp:
        directory = Path(temp)
        netlist = directory / "rc.cir"
        netlist.write_text(
            "* RC smoke test\n"
            "V1 in 0 PULSE(0 1 0 1n 1n 10u 20u)\n"
            "R1 in out 1k\nC1 out 0 1n\n"
            ".control\ntran 10n 5u\nwrdata rc.csv v(out)\n.endc\n.end\n",
            encoding="utf-8",
        )
        result = subprocess.run([str(ngspice), "-b", "-o", "rc.log", netlist.name],
                                cwd=directory, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(result.stdout[-800:] + result.stderr[-800:])
        points = []
        for line in (directory / "rc.csv").read_text(encoding="utf-8").splitlines():
            parts = line.split()
            if len(parts) >= 2:
                try:
                    points.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    pass
        target = 1 - math.exp(-1)
        crossing = next((t for t, v in points if v >= target), None)
        return {"tau_measured_s": crossing, "tau_expected_s": 1e-6,
                "relative_error": abs(crossing - 1e-6) / 1e-6 if crossing else None,
                "points": len(points)}


def run_cad(freecad: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="em-cad-") as temp:
        directory = Path(temp)
        script = directory / "solid.py"
        script.write_text(
            "import FreeCAD as App, Part, json\n"
            "b=Part.makeBox(10,20,30)\n"
            "b.exportStep(str(App.getUserAppDataDir()+'/box.step'))\n"
            "print(json.dumps({'volume':b.Volume,'bbox':[b.BoundBox.XLength,b.BoundBox.YLength,b.BoundBox.ZLength]}))\n",
            encoding="utf-8",
        )
        result = subprocess.run([str(freecad), str(script)], capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(result.stdout[-800:] + result.stderr[-800:])
        payload = None
        for line in result.stdout.splitlines():
            if line.startswith("{"):
                payload = json.loads(line)
        if payload is None:
            raise RuntimeError("FreeCAD did not return a JSON solid report")
        expected = 10 * 20 * 30
        return {"volume_mm3": payload["volume"], "expected_mm3": expected,
                "relative_error": abs(payload["volume"] - expected) / expected,
                "bbox_mm": payload["bbox"]}


def run_cantilever(ccx: Path) -> dict:
    with tempfile.TemporaryDirectory(prefix="em-ccx-") as temp:
        directory = Path(temp)
        L, H, T = 100.0, 10.0, 5.0
        NX, NY = 40, 8
        E, NU, P = 200000.0, 0.3, 100.0
        nodes = []
        for j in range(NY + 1):
            for i in range(NX + 1):
                nodes.append((i * L / NX, j * H / NY))
        index = lambda i, j: j * (NX + 1) + i + 1
        elements = []
        for j in range(NY):
            for i in range(NX):
                elements.append((index(i, j), index(i + 1, j), index(i + 1, j + 1), index(i, j + 1)))
        left = [index(0, j) for j in range(NY + 1)]
        tip = index(NX, NY // 2)
        lines = ["*NODE"]
        lines += [f"{n}, {x:.9g}, {y:.9g}, 0.0" for n, (x, y) in enumerate(nodes, 1)]
        lines.append("*ELEMENT, TYPE=CPE4, ELSET=EALL")
        lines += [f"{n}, {a}, {b}, {c}, {d}" for n, (a, b, c, d) in enumerate(elements, 1)]
        lines += ["*NSET, NSET=FIX"] + [str(n) for n in left]
        lines += ["*NSET, NSET=TIP"] + [str(tip)]
        lines += ["*MATERIAL, NAME=STEEL", "*ELASTIC", f"{E}, {NU}",
                  "*SOLID SECTION, ELSET=EALL, MATERIAL=STEEL", f"{T}",
                  "*STEP", "*STATIC", "*BOUNDARY", "FIX, 1, 2", "*CLOAD",
                  f"{tip}, 2, {-P}", "*NODE PRINT, NSET=TIP", "U", "*END STEP"]
        inp = directory / "cantilever.inp"
        inp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        result = subprocess.run([str(ccx), "-i", "cantilever"], cwd=directory, capture_output=True, text=True, timeout=120)
        if result.returncode != 0:
            raise RuntimeError(result.stdout[-800:] + result.stderr[-800:])
        dat = (directory / "cantilever.dat").read_text(encoding="utf-8", errors="replace")
        values = []
        for line in dat.splitlines():
            parts = line.split()
            if len(parts) >= 4 and parts[0] == str(tip):
                try:
                    values.append(float(parts[2]))
                except ValueError:
                    pass
        if not values:
            raise RuntimeError("tip displacement not found in CalculiX output")
        measured = abs(min(values))
        expected = P * L**3 / (3 * E * (T * H**3 / 12))
        return {"tip_displacement_mm": measured, "expected_mm": expected,
                "relative_error": abs(measured - expected) / expected}


def main() -> int:
    report = {"schema": "em-smoke/1", "checks": {}, "status": "complete"}
    ngspice = discover_executable("ngspice")
    freecad = discover_executable("freecad")
    ccx = discover_executable("ccx")
    if ngspice:
        report["checks"]["rc"] = run_rc(ngspice)
    if freecad:
        report["checks"]["cad_solid"] = run_cad(freecad)
    if ccx:
        report["checks"]["cantilever"] = run_cantilever(ccx)
    report["missing"] = [name for name, path in (("ngspice", ngspice), ("freecad", freecad), ("ccx", ccx)) if path is None]
    if report["missing"]:
        report["status"] = "partial"
    out = ROOT / "outputs" / "toolchain" / "smoke.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
