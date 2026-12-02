"""Slice the M03 printable parts with PrusaSlicer and inspect the G-code."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from em_toolchain import discover_executable  # noqa: E402

CAD = HERE / "cad"
OUT = HERE / "slicer"
PROFILE = OUT / "petg_0p2.ini"


def parse_gcode(path: Path) -> dict:
    text = path.read_text(encoding="utf-8", errors="replace")
    layers = re.findall(r";LAYER_COUNT:(\d+)", text)
    layer_changes = len(re.findall(r"^;LAYER_CHANGE", text, re.M))
    z_values = [float(v) for v in re.findall(r"^;Z:([0-9.]+)", text, re.M)]
    types = {}
    for value in re.findall(r"^;TYPE:(.+)$", text, re.M):
        types[value.strip()] = types.get(value.strip(), 0) + 1
    filament_mm = re.search(r"; filament used \[mm\] = ([0-9.]+)", text)
    filament_cm3 = re.search(r"; filament used \[cm3\] = ([0-9.]+)", text)
    filament_g = re.search(r"; total filament used \[g\] = ([0-9.]+)", text)
    time = re.search(r"; estimated printing time \(normal mode\) = (.+)", text)
    first_layer = re.search(r"; first_layer_height = ([0-9.]+)", text)
    perimeters = re.search(r"; perimeters = ([0-9]+)", text)
    fill = re.search(r"; fill_density = ([0-9]+%)", text)
    return {
        "bytes": len(text),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "layer_count": int(layers[0]) if layers else (layer_changes or None),
        "z_min_mm": min(z_values) if z_values else None,
        "z_max_mm": max(z_values) if z_values else None,
        "toolpath_types": types,
        "filament_mm": float(filament_mm.group(1)) if filament_mm else None,
        "filament_cm3": float(filament_cm3.group(1)) if filament_cm3 else None,
        "filament_g": (float(filament_g.group(1)) if filament_g and float(filament_g.group(1)) > 0
                       else (float(filament_cm3.group(1)) * 1.27 if filament_cm3 else None)),
        "estimated_time": time.group(1).strip() if time else None,
        "first_layer_height_mm": float(first_layer.group(1)) if first_layer else None,
        "perimeters": int(perimeters.group(1)) if perimeters else None,
        "fill_density": fill.group(1) if fill else None,
        "support_material": types.get("Support material", 0) > 0,
    }


def main() -> int:
    slicer = discover_executable("slicer")
    if slicer is None:
        raise SystemExit("slicer not found; run the print profile install")
    OUT.mkdir(parents=True, exist_ok=True)
    result = {
        "schema": "em-slicer/1",
        "pattern": "M03",
        "evidence_class": "native_observation",
        "slicer": {
            "name": "PrusaSlicer",
            "version": "2.9.7",
            "resolved_by": "tools/em_toolchain.py",
        },
        "profile": PROFILE.relative_to(HERE).as_posix(),
        "parts": {},
    }
    for stem in ("m03_base", "m03_base_obstructed", "m03_lid"):
        stl = CAD / f"{stem}.stl"
        gcode = OUT / f"{stem}.gcode"
        command = [str(slicer), "--load", str(PROFILE), "--export-gcode", "--output", str(gcode), str(stl)]
        proc = subprocess.run(command, capture_output=True, text=True, timeout=600)
        if proc.returncode != 0 or not gcode.is_file():
            raise RuntimeError(proc.stdout[-1500:] + proc.stderr[-1500:])
        result["parts"][stem] = parse_gcode(gcode)
    result["status"] = "complete"
    (OUT / "slicer_evidence.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    lines = [
        "# M03 slicer evidence",
        "",
        "PrusaSlicer 2.9.7, 0.4 mm nozzle, PETG, 0.2 mm layers, 3 perimeters, 20% grid infill.",
        "",
        "| part | layers | Z max | filament | time | supports |",
        "| --- | ---: | ---: | ---: | --- | --- |",
    ]
    for name, item in result["parts"].items():
        grams = f"{item['filament_g']:.2f} g" if item["filament_g"] is not None else "not computed"
        lines.append(f"| {name} | {item['layer_count']} | {item['z_max_mm']:.2f} mm | "
                     f"{grams} | {item['estimated_time']} | {item['support_material']} |")
    lines += [
        "",
        "These are actual slicer toolpaths from the exported STL files.  The profile is a printability "
        "check, not a validated machine-specific profile.  No physical print was produced.",
    ]
    (OUT / "M03-SLICER.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
