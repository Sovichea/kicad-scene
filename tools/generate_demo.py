#!/usr/bin/env python3
"""Generate a complete demo project, or regenerate an individual artifact."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from demo_render import export_renders
from kicad_scene import pdn, viewer
from kicad_scene.native import discover

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/"
STAGES = ("project", "render", "pdn", "preview")


def run(name, command, **kwargs):
    print(name, flush=True)
    subprocess.run([str(arg) for arg in command], cwd=ROOT, check=True, **kwargs)


def generate(demo, argv=None):
    demo = Path(demo).resolve()
    config = json.loads((demo / "scene-project.json").read_text())
    if config["schema"] != "kicad-scene-demo-project/1":
        raise ValueError("unsupported demo project schema")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", nargs="?", choices=("all", *STAGES), default="all")
    parser.add_argument("--output", type=Path, default=demo / "build")
    parser.add_argument("--catalog", default=os.environ.get("KICAD_SCENE_CATALOG", CATALOG))
    parser.add_argument("--dataset", default=os.environ.get("JLCPCB_DATASET"))
    parser.add_argument("--kicad-cli", help="KiCad 10 CLI executable")
    parser.add_argument("--rasterizer", help="rsvg-convert or cairosvg executable")
    args = parser.parse_args(argv)
    if "://" not in args.catalog:
        args.catalog = str(Path(args.catalog).resolve())
    if args.dataset:
        args.dataset = str(Path(args.dataset).resolve())
    out = args.output.resolve()
    source = demo / "source"
    if out == demo or out in demo.parents or out == source or source in out.parents:
        parser.error("output must not overwrite the authored source project")
    native = out / "project" / (config["native_stem"] + ".kicad_pro")
    pcb = native.with_suffix(".kicad_pcb")
    intent_source = demo / "simulation" / "pdn" / "intent.json"
    intent_target = native.parent / "simulation" / "pdn" / "intent.json"

    def project():
        if out.exists():
            raise RuntimeError(f"project build directory already exists: {out}; choose a new --output")
        out.mkdir(parents=True)
        work = out / "work"
        if config["builder"] == "uno-replay":
            command = [sys.executable, source / "build-routed-preview.py",
                       "--output", work, "--catalog", args.catalog, "--project-only"]
            if args.kicad_cli:
                command += ["--kicad-cli", args.kicad_cli]
            run("generate reviewed Uno project", command)
            shutil.copytree(work / "routed", native.parent)
            verification = out / "verification"
            verification.mkdir()
            shutil.copy2(work / "acceptance.json", verification)
            for name in ("native-drc.json", "fill-report.json"):
                if (native.parent / name).is_file():
                    shutil.copy2(native.parent / name, verification)
        else:
            command = [sys.executable, ROOT / "tools/build_demo.py", config["id"],
                       "--output", work, "--catalog", args.catalog]
            if args.dataset:
                command += ["--dataset", args.dataset]
            run("generate reviewed native project", command)
            shutil.copytree(work / "export/project", native.parent)
            shutil.copytree(work / "export/verification", out / "verification")
        if not native.is_file() or not pcb.is_file():
            raise RuntimeError("missing generated native project")
        intent_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(intent_source, intent_target)
        print(f"KiCad project: {native}")

    def require_project():
        if not native.is_file() or not pcb.is_file():
            raise RuntimeError("generate project first")

    def render():
        require_project()
        cli = discover(args.kicad_cli)
        if not cli:
            raise RuntimeError("render requires a working KiCad 10 CLI")
        if (out / "render").exists():
            raise RuntimeError("render already exists; remove that generated directory before regenerating")
        # Rendering is a diagnostic artifact, not native acceptance. The
        # existing publication path retains its native verification gate.
        export_renders(out, config["native_stem"], run, str(cli), args.rasterizer or os.environ.get("RSVG_CONVERT") or shutil.which("rsvg-convert") or shutil.which("cairosvg"),
                       require_verified=False)

    def simulate():
        require_project()
        intent_target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(intent_source, intent_target)
        summaries = pdn.solve(native, force=True)
        for summary in summaries:
            print(f"PDN {summary['scenario']}: {summary['status']}", flush=True)
        if not summaries or any(s["status"] == "failed" for s in summaries):
            raise RuntimeError("one or more PDN scenarios failed; inspect simulation/pdn/results")
        if any(s["status"] != "qualified" for s in summaries):
            raise RuntimeError("one or more PDN scenarios are unqualified; diagnostic results retained")

    def preview():
        require_project()
        path = viewer.export_review(native, force=True)
        print(f"Preview: {path}")

    handlers = {"project": project, "render": render, "pdn": simulate, "preview": preview}
    selected = STAGES if args.stage == "all" else (args.stage,)
    report = {}
    for stage in selected:
        try:
            handlers[stage]()
            report[stage] = {"status": "complete"}
        except (OSError, ValueError, RuntimeError, subprocess.CalledProcessError) as exc:
            report[stage] = {"status": "failed", "reason": str(exc)}
            print(f"{stage}: {exc}", file=sys.stderr)
            if stage == "project":
                break
    if out.is_dir():
        path = out / "generation.json"
        prior = json.loads(path.read_text()) if path.is_file() else {}
        prior.update(report)
        path.write_text(json.dumps(prior, indent=2) + "\n")
    return int(any(item["status"] != "complete" for item in report.values()))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("usage: python tools/generate_demo.py demo/<name> [all|project|render|pdn|preview]")
    raise SystemExit(generate(sys.argv[1], sys.argv[2:]))
