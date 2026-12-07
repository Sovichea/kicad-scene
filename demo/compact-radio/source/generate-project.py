"""Rebuild the compact radio as a self-contained KiCad project."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys

DEMO = Path(__file__).resolve().parent
FABRICATION = {
    "manufacturer": "jlcpcb",
    "profile": "fr4-4l-o1-i0.5-standard-color-routed",
    "stackup_id": "JLC04161H-1080A",
}


def run(*command):
    subprocess.run([str(arg) for arg in command], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new build directory")
    parser.add_argument("--dataset", type=Path)
    args = parser.parse_args()
    output = args.output.resolve()
    if output.exists():
        parser.error("output directory already exists")
    project = output / "export" / "project"
    project.mkdir(parents=True)
    cli = (sys.executable, "-m", "kicad_scene")
    catalogs = []
    for name, library in (("pinned", DEMO / "library" / "pinned"),
                          ("local", DEMO / "library")):
        catalog = output / "catalogs" / name
        run(*cli, "library", "build", "--symbols", library / "symbols",
            "--footprints", library / "footprints", "--output", catalog,
            "--source-version", f"compact-radio-{name}")
        catalogs.append(catalog / "api" / "v1")
    run("node", DEMO / "generate-schematic.mjs", *catalogs, project)
    verification = output / "export" / "verification"
    verification.mkdir(parents=True, exist_ok=True)
    render = project / "render"
    if render.is_dir():
        shutil.move(str(render), verification / "schematic-render")
    for name in ("composition-report.json",):
        source_file = project / name
        if source_file.is_file():
            shutil.move(str(source_file), verification / name)
    run(sys.executable, DEMO / "generate-pcb.py", project)
    run(sys.executable, DEMO / "verify-pcb.py", project)
    native = project / "radio.kicad_pro"
    pcb = project / "radio.kicad_pcb"
    run(*cli, "erc", native, "--strict")
    run(*cli, "parity", native, "--strict")
    flags = ["--manufacturer", FABRICATION["manufacturer"], "--profile",
             FABRICATION["profile"], "--stackup", FABRICATION["stackup_id"]]
    if args.dataset:
        flags += ["--dataset", args.dataset]
    (verification / "fabrication.json").write_text(
        json.dumps(FABRICATION, indent=2) + "\n", encoding="utf-8")
    run(*cli, "fill", pcb, "-o", pcb, "--force", *flags,
        "--report", verification / "native-fill.json")
    run(*cli, "drc", native, *flags, "--require-current-zones", "--strict",
        "--format", "json", "-o", verification / "native-drc.json")
    print(f"KiCad project: {native}")


if __name__ == "__main__":
    main()
