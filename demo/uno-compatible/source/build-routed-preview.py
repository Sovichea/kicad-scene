#!/usr/bin/env python3
"""Reproduce the reviewed Uno Rev3e routed preview from committed sources.

The script generates the corrected schematic, reconstructs the official
placement parent with the demo catalog, replays the reviewed copper, fills the
zones, writes the single-file viewer and optionally publishes native previews.
It does not route, qualify the design or create a manufacturing release.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SOURCE = ROOT / "demo" / "uno-compatible" / "source"
EXPORT = ROOT / "demo" / "uno-compatible" / "export"
DEFAULT_CATALOG = "https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/"
FABRICATION = ("jlcpcb", "fr4-4l-o1-i0.5-standard-color-routed", "JLC04161H-1080A")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(name: str, command: list[str], *, required: bool = True, quiet: bool = False) -> int:
    print(name, flush=True)
    process = subprocess.run(command, cwd=ROOT, text=True, capture_output=True)
    if process.returncode and process.stdout and not quiet:
        print(process.stdout)
    if process.stderr:
        print(process.stderr, file=sys.stderr)
    if required and process.returncode:
        raise RuntimeError(f"{name} failed ({process.returncode})")
    return process.returncode


def verify_parent(board_path: Path, placement_path: Path) -> None:
    board = json.loads(board_path.read_text(encoding="utf-8"))
    placement = json.loads(placement_path.read_text(encoding="utf-8"))
    if board.get("outline") != placement.get("outline"):
        raise RuntimeError("generated parent outline differs from the placement record")
    parts = {part["id"]: part for part in board.get("parts", [])}
    for expected in placement["parts"]:
        if expected["reference"].startswith("H"):
            continue
        actual = parts.get(expected["reference"])
        if actual is None:
            raise RuntimeError(f"generated parent is missing {expected['reference']}")
        if actual.get("footprint") != expected.get("footprint"):
            raise RuntimeError(f"generated parent footprint differs for {expected['reference']}")
        if any(abs(float(a) - float(b)) > 1e-6
               for a, b in zip(actual.get("origin", [0, 0]), expected.get("origin", [0, 0]))):
            raise RuntimeError(f"generated parent origin differs for {expected['reference']}")
        if abs((float(actual.get("angle", 0)) - float(expected.get("angle", 0))) % 360) > 1e-6:
            raise RuntimeError(f"generated parent angle differs for {expected['reference']}")


def render_previews(kicad_cli: str, board: Path, preview: Path) -> dict:
    preview.mkdir(parents=True, exist_ok=False)
    top = preview / "pcb-top-3d.png"
    bottom = preview / "pcb-bottom-3d.png"
    for side, output in (("top", top), ("bottom", bottom)):
        run(f"render {side} 3D", [
            kicad_cli, "pcb", "render", "--side", side, "--width", "2000",
            "--height", "1600", "--output", str(output), str(board),
        ])
    try:
        import cairosvg
    except ImportError as error:
        raise RuntimeError("CairoSVG is required to publish PNG layer previews") from error
    layers = {
        "top": "F.Cu,F.Paste,F.SilkS,Edge.Cuts",
        "bottom": "B.Cu,B.Paste,B.SilkS,Edge.Cuts",
    }
    images = {"top3d": top, "bottom3d": bottom}
    for name, layer_set in layers.items():
        svg = preview / f"pcb-{name}.svg"
        run(f"plot {name} copper", [
            kicad_cli, "pcb", "export", "svg", "--mode-single",
            "--fit-page-to-board", "--exclude-drawing-sheet", "--layers", layer_set,
            "--output", str(svg), str(board),
        ])
        png = preview / f"pcb-{name}.png"
        cairosvg.svg2png(url=str(svg), write_to=str(png), output_width=2200)
        images[name] = png
    return images


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True,
                        help="new build directory; generated files stay outside Git")
    parser.add_argument("--catalog", default=DEFAULT_CATALOG)
    parser.add_argument("--kicad-cli", help="KiCad 10 CLI; otherwise discovered")
    parser.add_argument("--publish", action="store_true",
                        help="copy verified preview PNGs to demo/uno-compatible/export")
    parser.add_argument("--project-only", action="store_true", help="generate and fill native project only")
    parser.add_argument("--no-render", action="store_true",
                        help="skip KiCad preview rendering")
    args = parser.parse_args()

    out = args.output.resolve()
    if out.exists():
        parser.error("output directory already exists")
    out.parent.mkdir(parents=True, exist_ok=True)
    steps = []
    status = "incomplete"
    reason = None
    parent_sha256 = None
    routed_sha256 = None
    preview = None
    viewer = None

    def step(name: str, command: list[str], *, required: bool = True,
             quiet: bool = False) -> int:
        code = run(name, command, required=required, quiet=quiet)
        steps.append({"name": name, "exit_code": code})
        return code

    try:
        python = sys.executable
        step("generate corrected schematic", [
            "node", str(SOURCE / "generate-schematic.mjs"), "--output", str(out / "schematic"),
        ])
        step("generate official placement parent", [
            "node", str(SOURCE / "generate-routed-parent.mjs"), args.catalog, str(out / "parent"),
        ])
        from kicad_scene.native import discover
        kicad_cli = discover(args.kicad_cli)
        netlist_options = []
        if kicad_cli is not None:
            netlist = out / "parent" / "schematic.net"
            step("export schematic netlist", [
                str(kicad_cli), "sch", "export", "netlist", "-o", str(netlist),
                str(out / "schematic" / "uno-compatible.kicad_sch"),
            ])
            netlist_options = ["--native-netlist", str(netlist)]
        elif not args.project_only and not args.no_render:
            raise RuntimeError("KiCad 10 CLI is required for native preview rendering")
        parent_board = out / "parent" / "uno-compatible.kicad_pcb"
        manufacturer, profile, stackup = FABRICATION
        flags = ["--manufacturer", manufacturer, "--profile", profile, "--stackup", stackup]
        step("export native placement parent", [
            python, "-m", "kicad_scene", "export-native", str(out / "parent" / "board.json"),
            "-o", str(parent_board), "--schematic", str(out / "schematic" / "uno-compatible.kicad_sch"),
            "--project", str(out / "parent" / "uno-compatible.kicad_pro"),
            *netlist_options, *flags, "--format", "text",
        ], required=False, quiet=True)
        if not parent_board.is_file():
            raise RuntimeError("native placement parent was not written")
        verify_parent(out / "parent" / "board.json", SOURCE / "layout-source" / "placement.json")
        parent_sha256 = sha256(parent_board)
        candidate = json.loads((SOURCE / "layout-source" / "routed-copper.json").read_text(encoding="utf-8"))
        candidate["native_parent_sha256"] = parent_sha256
        rebound = out / "parent" / "routed-copper.json"
        rebound.write_text(json.dumps(candidate, indent=2) + "\n", encoding="utf-8")
        step("replay reviewed copper", [
            python, str(SOURCE / "layout-source" / "replay.py"),
            str(out / "parent"), str(rebound), str(out / "routed"),
        ])
        routed_board = out / "routed" / "uno-compatible.kicad_pcb"
        step("fill routed zones", [
            python, "-m", "kicad_scene", "fill", str(routed_board), "-o", str(routed_board),
            "--force", *flags, "--report", str(out / "routed" / "fill-report.json"),
            "--format", "json",
        ])
        routed_sha256 = sha256(routed_board)
        step("serialized native parity", [
            python, "-m", "kicad_scene", "parity", str(out / "routed" / "uno-compatible.kicad_pro"), "--strict",
        ])
        step("serialized standalone DRC", [
            python, "-m", "kicad_scene", "drc", str(out / "routed" / "uno-compatible.kicad_pro"),
            *flags, "--strict", "--require-current-zones", "--format", "json",
            "-o", str(out / "routed" / "native-drc.json"),
        ])
        if not args.project_only:
            step("write single-file viewer", [
                python, "-m", "kicad_scene", "viewer", str(out / "routed"),
                "--export", "--force", "--no-open", "--format", "json",
            ])
            viewer = out / "routed" / "uno-compatible.review.html"
            if args.no_render:
                preview = "skipped"
            else:
                images = render_previews(kicad_cli, routed_board, out / "preview")
                preview = {name: str(path) for name, path in images.items()}
                if args.publish:
                    target = EXPORT / "render"
                    target.mkdir(parents=True, exist_ok=True)
                    for name in ("pcb-top-3d.png", "pcb-bottom-3d.png", "pcb-top.png", "pcb-bottom.png"):
                        shutil.copyfile(out / "preview" / name, target / name)
        status = "project-generated" if args.project_only else "preview-generated"
    except (OSError, ValueError, RuntimeError) as error:
        status = "incomplete"
        reason = str(error)
        print(reason, file=sys.stderr)

    acceptance = {
        "schema": "kicad-scene-uno-routed-preview/1",
        "status": status,
        "reason": reason,
        "steps": steps,
        "source": "demo/uno-compatible/source",
        "parent_sha256": parent_sha256,
        "routed_pcb_sha256": routed_sha256,
        "viewer": str(viewer) if viewer and viewer.is_file() else None,
        "preview": preview,
        "electrical_qualification": "not established",
        "manufacturing_release": False,
        "limitations": [
            "The placement parent is reconstructed from the committed placement record; the original native parent digest is not stored in the repository.",
            "The routed candidate is a diagnostic preview, not a new routing pass or a fabrication release.",
            "Current density, impedance, thermal, assembly and hardware qualification remain incomplete.",
        ],
    }
    out.mkdir(parents=True, exist_ok=True)
    (out / "acceptance.json").write_text(json.dumps(acceptance, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(acceptance, indent=2))
    return 0 if status in ("preview-generated", "project-generated") else 1


if __name__ == "__main__":
    raise SystemExit(main())
