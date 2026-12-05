"""Generate and verify a production demo using one physical JLCPCB selection.

Never accept an incomplete route, stale fill, or unverified native export.
Native KiCad execution is optional, but its absence is explicitly reported.
An accepted standalone candidate is not manufacturing or electrical approval.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/"
DEMOS = {
    "sensor-filter": "sensor-filter",
    "buck-converter": "buck",
    "compact-radio": "radio",
    "uno-compatible": "uno-compatible",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("demo", choices=DEMOS)
    parser.add_argument("--catalog", default=CATALOG)
    parser.add_argument("--dataset", default=os.environ.get("JLCPCB_DATASET"))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.exists():
        parser.error("output directory already exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = DEMOS[args.demo]
    source = ROOT / "demo" / args.demo
    env = dict(os.environ, PYTHON=sys.executable)
    env.pop("JLCPCB_DATASET", None)
    if args.dataset:
        args.dataset = str(Path(args.dataset).resolve())
        env["JLCPCB_DATASET"] = args.dataset
    steps = []

    def run(name, command, *, stdout=None, required=True):
        print(name, flush=True)
        proc = subprocess.run(command, cwd=ROOT, env=env,
                              text=True, capture_output=True)
        steps.append({"name": name, "exit_code": proc.returncode})
        if stdout:
            stdout.write_text(proc.stdout, encoding="utf-8")
        if proc.stderr:
            print(proc.stderr, file=sys.stderr)
        if not stdout and proc.stdout:
            print(proc.stdout)
        if required and proc.returncode:
            raise RuntimeError(f"{name} failed ({proc.returncode})")
        return proc.returncode

    def cli(name, *arguments, **kwargs):
        return run(name, [sys.executable, "-m", "kicad_scene",
                          *map(str, arguments)], **kwargs)

    status = "incomplete"
    reason = None
    try:
        generate = ["node", str(source / "generate.mjs"), args.catalog]
        if args.demo == "compact-radio":
            local = out.with_name(out.name + "-local-library")
            if local.exists():
                raise ValueError("local library output already exists")
            cli("compile local radio library", "library", "build",
                "--symbols", source / "library/symbols",
                "--footprints", source / "library/footprints",
                "--output", local, "--source-version", "compact-radio-local")
            generate.append(str(local / "api/v1"))
        generate.append(str(out))
        run("compose schematic and PCB", generate)
        fab = json.loads((out / "fabrication.json").read_text(encoding="utf-8"))
        flags = ["--manufacturer", fab["manufacturer"], "--profile", fab["profile"],
                 "--stackup", fab["stackup_id"]]
        if args.dataset:
            flags += ["--dataset", args.dataset]
        board = out / "board.json"
        sch = out / (stem + ".kicad_sch")
        baseline = json.loads(board.read_text(encoding="utf-8"))
        cli("resolve fabrication constraints", "constraints", board,
            *flags, "-o", out / "constraints.json")
        cli("schematic ERC", "erc", sch, "--strict",
            stdout=out / "erc.txt")
        cli("schematic parity", "parity", sch, "--board", board, "--strict",
            stdout=out / "parity.txt")
        routed = out / "routed.json"
        if args.demo == "buck-converter":
            # Preserve explicitly authored power-loop copper; do not
            # replace it with an unconstrained automatic route.
            cli("fill authored power layout", "fill", board, "-o", routed,
                *flags, "--report", out / "fill-report.json")
        else:
            cli("route and fill", "route", board, "--intent",
                out / "routing-intent.json", "-o", routed, "--report",
                out / "routing-report.json", *flags, "--fill",
                "--allow-partial", "--format", "json")
        final = json.loads(routed.read_text(encoding="utf-8"))
        anchors = {p["id"]: p for p in baseline["parts"] if p.get("fixed")}
        current = {p["id"]: p for p in final["parts"]}
        for ref, part in anchors.items():
            for key in ("origin", "angle", "footprint", "envelope"):
                if current[ref][key] != part[key]:
                    raise ValueError(f"mechanical anchor moved: {ref} {key}")
        (out / "mechanical-placement.json").write_text(json.dumps({
            "status": "reference-demo-proposal",
            "anchors": [{"ref": ref, "origin": p["origin"], "angle": p["angle"],
                         "footprint": p["footprint"]} for ref, p in anchors.items()],
            "verification": "fixed geometry preserved; enclosure fit unverified",
        }, indent=2) + "\n", encoding="utf-8")
        cli("independent geometry audit", "route", routed, "--audit",
            "-o", out / "audit.json")
        audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
        if audit["joined_links"] != audit["required_links"] or any(
                audit[k] for k in ("findings", "baseline_pad_findings", "fixed_overlap")):
            raise RuntimeError("geometry or physical connectivity is incomplete")
        cli("strict fabrication DRC", "drc", routed, *flags, "--strict",
            "-o", out / "drc.json", "--format", "json")
        if args.demo != "buck-converter":
            run("render exact routed board", [*generate, "render"])
        native = out / "native"
        native.mkdir()
        pcb = native / (stem + ".kicad_pcb")
        cli("native export", "export-native", routed, "-o", pcb,
            "--schematic", sch, "--project", native / (stem + ".kicad_pro"),
            *flags, "--format", "json", stdout=out / "native-export.json")
        # The filled board must have the same basename as its project.
        filled = native / (stem + "-filled.kicad_pcb")
        cli("serialized native fill", "fill", pcb, "-o", filled, *flags,
            "--report", out / "native-fill.json")
        # Explicitly use the project to resolve its authored rules for DRC.
        cli("serialized native parity", "parity", native / (stem + ".kicad_sch"),
            "--board", filled, "--strict", stdout=out / "native-parity.txt")
        cli("serialized native DRC", "drc", filled, *flags, "--strict",
            "--require-current-zones", "--format", "json",
            "-o", out / "native-drc.json")
        status = "standalone-candidate-accepted"
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        reason = str(error)
        print(reason, file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    (out / "acceptance.json").write_text(json.dumps({
        "demo": args.demo, "status": status, "reason": reason, "steps": steps,
        "native_kicad": "not run", "electrical_qualification": "not established",
        "manufacturing_release": False,
    }, indent=2) + "\n", encoding="utf-8")
    return int(status != "standalone-candidate-accepted")


if __name__ == "__main__":
    raise SystemExit(main())
