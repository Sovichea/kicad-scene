"""Manufacturing exports from a verified, final native KiCad board.

Use native plotting so copper apertures, zones and oval drills are not
reconstructed from the internal routing approximation.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import zipfile

from kicad_scene.native import discover

LAYERS = ("F.Cu", "In1.Cu", "In2.Cu", "B.Cu", "F.Mask", "B.Mask",
          "F.SilkS", "B.SilkS", "F.Paste", "B.Paste", "Edge.Cuts")


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def require_files(directory, suffix, minimum=1):
    files = sorted(p for p in directory.glob("*"+suffix)
                   if p.is_file() and p.stat().st_size)
    if len(files) < minimum:
        raise RuntimeError(f"missing {suffix} manufacturing outputs in {directory.name}")
    return files


def check_native_report(report):
    data = report.get("native", {})
    collections = {
        "erc": {"violations"},
        "drc": {"violations", "unconnected_items"},
        "parity": {"schematic_parity"},
    }
    checks = data.get("checks", {})
    if not data.get("available") or not data.get("clean") or any(
        checks.get(key, {}).get("status") != "clean"
        or not required.issubset(checks[key].get("collections", []))
        for key, required in collections.items()
    ):
        raise RuntimeError("native ERC, DRC and schematic parity must all be clean")


def export_manufacturing(export, stem, run, explicit_cli=None):
    export = Path(export)
    board = export / "project" / (stem + ".kicad_pcb")
    schematic = export / "project" / (stem + ".kicad_sch")
    verification = export / "verification"
    check_native_report(json.loads((verification/"native-verification.json").read_text(encoding="utf-8")))
    cli = discover(explicit_cli)
    if cli is None:
        raise RuntimeError("KiCad CLI 10 is required for manufacturing export")
    version = json.loads((verification/"native-verification.json").read_text(encoding="utf-8"))["native"]["version"]
    if not version.startswith("10."):
        raise RuntimeError("manufacturing export requires KiCad 10; found "+version)
    before = sha256(board)
    destination = export / "manufacturing"
    pending = export / "manufacturing-pending"
    if destination.exists() or pending.exists():
        raise RuntimeError("manufacturing output already exists")
    gerber = pending / "gerbers"
    drill = pending / "drill"
    gerber.mkdir(parents=True)
    drill.mkdir()
    def native(name, *args):
        run(name, [str(cli), *map(str,args)])
    native("plot all fabrication layers", "pcb", "export", "gerbers",
           "--layers", ",".join(LAYERS), "--no-protel-ext",
           "--output", str(gerber)+"/", board)
    native("export plated and non-plated drills", "pcb", "export", "drill",
           "--format", "excellon", "--excellon-units", "mm",
           "--excellon-separate-th", "--output", str(drill)+"/", board)
    native("export BOM", "sch", "export", "bom", "--exclude-dnp",
           "--fields", "Reference,Value,Footprint,Datasheet,MPN,LCSC",
           "--labels", "Designator,Value,Footprint,Datasheet,MPN,LCSC Part #",
           "--group-by", "Value,Footprint,MPN,LCSC",
           "--output", pending/"BOM.csv", schematic)
    native("export assembly positions", "pcb", "export", "pos",
           "--side", "both", "--format", "csv", "--units", "mm",
           "--smd-only", "--exclude-dnp", "--output", pending/"placement.csv", board)
    files = require_files(gerber, ".gbr", len(LAYERS)) + require_files(drill, ".drl")
    for name in ("BOM.csv", "placement.csv"):
        if not (pending/name).is_file() or not (pending/name).stat().st_size:
            raise RuntimeError("missing "+name)
    if sha256(board) != before:
        raise RuntimeError("native export modified the accepted PCB")
    shutil.copyfile(verification/"fabrication.json", pending/"fabrication.json")
    with zipfile.ZipFile(pending/"gerbers-and-drill.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for path in files:
            z.write(path, path.name)
    with zipfile.ZipFile(pending/"gerbers-and-drill.zip") as z:
        if z.testzip() is not None:
            raise RuntimeError("manufacturing archive CRC failure")
    manifest = {
        "status": "native-verified-manufacturing-candidate",
        "pcb_sha256": before, "kicad_version": version,
        "gerber_layers": list(LAYERS),
        "assembly": "SMT position CSV; through-hole assembly separate",
        "procurement": "MPN/LCSC fields are not guaranteed populated or verified",
        "manufacturing_release": False,
        "files": {str(p.relative_to(pending)).replace("\\","/"): sha256(p)
                  for p in sorted(pending.rglob("*")) if p.is_file()},
    }
    (pending/"manifest.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    pending.rename(destination)
    return manifest
