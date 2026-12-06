"""Rebuild the reviewed compact radio as a self-contained KiCad project."""
import argparse
from pathlib import Path
import subprocess
import sys

DEMO = Path(__file__).resolve().parent
FABRICATION = (
    "--manufacturer", "jlcpcb",
    "--profile", "fr4-4l-o1-i0.5-standard-color-routed",
    "--stackup", "JLC04161H-1080A",
)


def run(*command):
    subprocess.run([str(arg) for arg in command], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new build directory")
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
    run(sys.executable, DEMO / "author-layout.py", project)
    run(sys.executable, DEMO / "verify-authored-layout.py", project)
    native = project / "radio.kicad_pro"
    pcb = project / "radio.kicad_pcb"
    run(*cli, "erc", native, "--strict")
    run(*cli, "parity", native, "--strict")
    run(*cli, "fill", pcb, "-o", pcb, "--force", *FABRICATION)
    run(*cli, "drc", native, *FABRICATION, "--require-current-zones", "--strict")
    print(f"KiCad project: {native}")


if __name__ == "__main__":
    main()
