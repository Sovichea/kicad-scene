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
import shutil
import tempfile

from demo_manufacturing import export_manufacturing, sha256
from demo_render import export_renders, verify_renders
from kicad_scene.native import discover
from kicad_scene.scene_builder import build_scene_project, filled_audit_model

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
    parser.add_argument("--kicad-cli", help="path to KiCad 10 CLI")
    parser.add_argument("--rasterizer", help="path to rsvg-convert; otherwise RSVG_CONVERT or PATH")
    parser.add_argument("--manufacturing", action="store_true", help="require native checks, manufacturing files and rendered previews")
    parser.add_argument("--publish", action="store_true", help="publish verified PNG previews and reports")
    parser.add_argument("--placement-only", action="store_true", help="export the unrouted Uno placement preview")
    args = parser.parse_args()
    if args.placement_only and (args.demo != "uno-compatible" or args.publish or args.manufacturing):
        parser.error("--placement-only is available for the Uno preview build")
    out = args.output.resolve()
    if out.exists():
        parser.error("output directory already exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    stem = DEMOS[args.demo]
    demo = ROOT / "demo" / args.demo
    source = demo / "source"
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
    native_status = "not run"
    manufacturing_status = "not generated"
    render_status = "not generated"
    export = out / "export"
    verification = export / "verification"

    def build_candidate():
        return build_scene_project(
            source, out, stem, args.catalog, args.dataset, run, cli,
            route_mode={"sensor-filter": "replay", "buck-converter": "fill"}.get(args.demo, "route"),
            replay_script=ROOT / "tools/replay_demo_route.py",
            render_scene=args.demo != "buck-converter",
            placement_only=args.placement_only,
            native_netlist=args.manufacturing or args.publish,
            kicad_cli_path=args.kicad_cli,
        )

    try:
        if args.demo == "compact-radio":
            radio_command = [sys.executable, str(source / "generate-project.py"), str(out)]
            if args.dataset:
                radio_command.extend(["--dataset", args.dataset])
            run("generate compact radio project", radio_command)
            project = export / "project" / f"{stem}.kicad_pro"
        else:
            project = build_candidate()
            if project is None:
                return 0
        status = "standalone-candidate-accepted"
        if args.manufacturing or args.publish:
            options = ["--kicad-cli", args.kicad_cli] if args.kicad_cli else []
            native_status = "failed or unavailable"
            # The dedicated strict checks above cover fabrication rules.
            # The scene linter has narrower coverage than either DRC engine.
            cli("native KiCad verification", "verify", project, "--native",
                "--parity", "--format", "json", *options,
                stdout=verification/"native-verification.json")
            from demo_manufacturing import check_native_report
            check_native_report(json.loads((verification/"native-verification.json").read_text(encoding="utf-8")))
            native_status = "clean"
            if args.manufacturing:
                manufacturing_status = "failed or incomplete"
                export_manufacturing(export, stem, run, args.kicad_cli)
                manufacturing_status = "generated"
            render_status = "failed or incomplete"
            export_renders(export, stem, run, args.kicad_cli, args.rasterizer)
            verify_renders(export, stem)
            render_status = "complete"
            status = ("native-verified-manufacturing-candidate" if args.manufacturing
                      else "native-verified-candidate")
    except (OSError, ValueError, RuntimeError, KeyError) as error:
        status = "incomplete"
        reason = str(error)
        print(reason, file=sys.stderr)
    out.mkdir(parents=True, exist_ok=True)
    acceptance = {
        "demo": args.demo, "status": status, "reason": reason, "steps": steps,
        "native_kicad": native_status, "manufacturing": manufacturing_status,
        "renders": render_status,
        "electrical_qualification": "not established", "manufacturing_release": False,
    }
    if (export/"project"/(stem+".kicad_pcb")).is_file():
        acceptance["pcb_sha256"] = sha256(export/"project"/(stem+".kicad_pcb"))
    if render_status == "complete":
        acceptance["render_manifest_sha256"] = sha256(export/"render"/"manifest.json")
    (out/"acceptance.json").write_text(json.dumps(acceptance,indent=2)+"\n",encoding="utf-8")
    if export.is_dir():
        verification = export/"verification"
        verification.mkdir(exist_ok=True)
        shutil.copyfile(out/"acceptance.json",verification/"acceptance.json")
    if args.publish and render_status == "complete":
        # Stage the replacement beside the destination. Never delete an
        # earlier verified export before a complete replacement exists.
        target = demo/"export"
        with tempfile.TemporaryDirectory(prefix=".export-stage-",dir=source) as tmp:
            staged,previous = Path(tmp)/"new",Path(tmp)/"old"
            verify_renders(export, stem)
            staged.mkdir()
            for name in ("render", "verification"):
                shutil.copytree(export / name, staged / name, ignore=shutil.ignore_patterns("*.svg", "checkpoints"))
            if target.exists():
                target.rename(previous)
            try:
                staged.rename(target)
            except OSError:
                if previous.exists():
                    previous.rename(target)
                raise
        print(f"Published PNG previews and verification reports to {target}. Native project: {project}")
    return int(status not in ("standalone-candidate-accepted", "native-verified-candidate",
                              "native-verified-manufacturing-candidate"))


if __name__ == "__main__":
    raise SystemExit(main())
