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

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/"
DEMOS = {
    "sensor-filter": "sensor-filter",
    "buck-converter": "buck",
    "compact-radio": "radio",
    "uno-compatible": "uno-compatible",
}


def filled_audit_model(board):
    """Audit generated conducting islands, not their unfilled zone outlines.

    This adapter is for completed fills only. Preserve the source model and
    require every region to contain generated islands on its declared layer.
    """
    audit_regions = []
    for region in board["regions"]:
        if region.get("fill_status") != "generated" or not region.get("fills"):
            raise ValueError("missing generated copper fill for " + region["id"])
        for index, island in enumerate(region["fills"]):
            if island["layer"] != region["layer"]:
                raise ValueError("unexpected fill layer for " + region["id"])
            audit_regions.append({
                "id": f'{region["id"]}:{index}', "net": region["net"],
                "layer": island["layer"], "shape": island["shape"],
            })
    return {**board, "regions": audit_regions}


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

    def build_scene_project():
        generate = ["node", str(source / "generate-project.mjs"), args.catalog]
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
        if args.placement_only:
            project = export / "project" / f"{stem}.kicad_pro"
            pcb = project.with_suffix(".kicad_pcb")
            code = cli("export unrouted placement", "export-native", board, "-o", pcb,
                       "--schematic", sch, "--project", project, *flags, required=False)
            if code not in (0, 1) or not (project.is_file() and pcb.is_file()):
                raise RuntimeError("placement project export failed")
            cli("serialized native parity", "parity", project, "--strict")
            print(f"Unrouted placement project: {project}")
            return None
        routed = out / "routed.json"
        if args.demo == "sensor-filter":
            prefill = out / "reviewed-prefill.json"
            run("replay exact authored routing checkpoints", [sys.executable,
                str(ROOT / "tools/replay_demo_route.py"), str(board), "--plan",
                str(out / "route-plan.json"), "--constraints", str(out / "constraints.json"),
                "--output", str(prefill), "--evidence", str(out / "checkpoints"), *flags])
            cli("fill reviewed sensor geometry", "fill", prefill, "-o", routed,
                *flags, "--report", out / "fill-report.json")
        elif args.demo == "buck-converter":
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
        audit_input = routed
        if args.demo == "buck-converter":
            # The routing audit treats region outlines as copper. For a
            # completed fill, audit each actual conducting island separately,
            # not the unfilled outline (which can cross other-net copper).
            # The original filled board still receives strict DRC below.
            audit_input = out / "filled-audit-input.json"
            audit_input.write_text(json.dumps(filled_audit_model(final),
                                               indent=2) + "\n", encoding="utf-8")
        cli("independent geometry audit", "route", audit_input, "--audit",
            "-o", out / "audit.json")
        audit = json.loads((out / "audit.json").read_text(encoding="utf-8"))
        if audit["joined_links"] != audit["required_links"] or any(
                audit[k] for k in ("findings", "baseline_pad_findings", "fixed_overlap")):
            raise RuntimeError("geometry or physical connectivity is incomplete")
        cli("strict fabrication DRC", "drc", routed, *flags, "--strict",
            "-o", out / "drc.json", "--format", "json")
        if args.demo != "buck-converter":
            run("render exact routed board", [*generate, "render"])
        native = export / "project"
        native.mkdir(parents=True)
        verification.mkdir()
        pcb = native / (stem + ".kicad_pcb")
        export_options = []
        if args.manufacturing or args.publish:
            kicad_cli = discover(args.kicad_cli)
            if kicad_cli is None:
                raise RuntimeError("KiCad CLI is required for native export verification")
            native_netlist = verification / "schematic.net"
            run("export native schematic netlist",
                [str(kicad_cli), "sch", "export", "netlist", "-o",
                 str(native_netlist), str(sch)])
            export_options = ["--native-netlist", native_netlist, "--place-references"]
        cli("native export", "export-native", routed, "-o", pcb,
            "--schematic", sch, "--project", native / (stem + ".kicad_pro"),
            *flags, *export_options, "--format", "json", stdout=out / "native-export.json")
        # Refill in place so the verified, opened and plotted board is
        # the exact same file and shares its project basename and rules.
        cli("serialized native fill", "fill", pcb, "-o", pcb, "--force", *flags,
            "--report", out / "native-fill.json")
        project = native / (stem + ".kicad_pro")
        cli("serialized native parity", "parity", project,
            "--strict", stdout=out / "native-parity.txt")
        cli("serialized native DRC", "drc", project, *flags, "--strict",
            "--require-current-zones", "--format", "json",
            "-o", out / "native-drc.json")
        for name in ("fabrication.json", "constraints.json", "audit.json",
                     "erc.txt", "parity.txt", "drc.json", "native-export.json",
                     "native-fill.json", "native-parity.txt", "native-drc.json",
                     "routing-report.json", "fill-report.json", "mechanical-placement.json"):
            if (out/name).is_file():
                shutil.copyfile(out/name, verification/name)
        if args.demo == "sensor-filter":
            shutil.copytree(out / "checkpoints", verification / "checkpoints")
            shutil.copyfile(out / "route-plan.json", verification / "route-plan.json")
        return project

    try:
        if args.demo == "compact-radio":
            radio_command = [sys.executable, str(source / "generate-project.py"), str(out)]
            if args.dataset:
                radio_command.extend(["--dataset", args.dataset])
            run("generate compact radio project", radio_command)
            project = export / "project" / f"{stem}.kicad_pro"
        else:
            project = build_scene_project()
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
