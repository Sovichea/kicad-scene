"""Create review images from the final native demo project, never a stale scene.

Native KiCad plots every schematic sheet and actual filled copper. rsvg-convert
rasterizes the SVGs without changing aspect ratio. 3D images are native
raytraced previews, not proof of component model coverage or enclosure fit.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import struct
import xml.etree.ElementTree as ET

from kicad_scene import sexpr
from kicad_scene.native import discover
from kicad_scene.pcb_export import schematic_tree
from demo_manufacturing import check_native_report, sha256

PCB_VIEWS = {
    "pcb-top": "F.Cu,F.Paste,F.SilkS,Edge.Cuts",
    "pcb-bottom": "B.Cu,B.Paste,B.SilkS,Edge.Cuts",
    "pcb-all-layers": "F.Cu,In1.Cu,In2.Cu,B.Cu,F.SilkS,B.SilkS,Edge.Cuts",
    "pcb-inner1": "In1.Cu,Edge.Cuts",
    "pcb-inner2": "In2.Cu,Edge.Cuts",
}


def project_hashes(project):
    """Snapshot all native sources, including local libraries and child sheets."""
    return {p.relative_to(project).as_posix(): sha256(p)
            for p in sorted(project.rglob("*")) if p.is_file()
            and p.suffix in (".kicad_pro", ".kicad_pcb", ".kicad_sch",
                             ".kicad_sym", ".kicad_mod", ".kicad_dru")
            or p.is_file() and p.name in ("sym-lib-table", "fp-lib-table")}


def require_svg(path):
    if not path.is_file() or not path.stat().st_size:
        raise RuntimeError(f"missing SVG: {path.name}")
    try:
        root = ET.parse(path).getroot()
    except ET.ParseError as error:
        raise RuntimeError(f"invalid SVG: {path.name}") from error
    if root.tag.split("}")[-1] != "svg" or not len(root):
        raise RuntimeError(f"empty or invalid SVG: {path.name}")


def require_png(path):
    if not path.is_file():
        raise RuntimeError(f"missing PNG: {path.name}")
    with path.open("rb") as f:
        header = f.read(24)
        if (len(header) != 24 or header[:8] != b"\x89PNG\r\n\x1a\n"
                or header[12:16] != b"IHDR"):
            raise RuntimeError(f"invalid PNG: {path.name}")
        width, height = struct.unpack(">II", header[16:24])
        if not width or not height:
            raise RuntimeError(f"invalid PNG dimensions: {path.name}")
        f.seek(-12, 2)
        if f.read(12) != b"\0\0\0\0IEND\xaeB\x60\x82":
            raise RuntimeError(f"incomplete PNG: {path.name}")
    return [width, height]


def root_page(schematic):
    root = sexpr.parse_file(schematic)
    instances = sexpr.child(root, "sheet_instances")
    if instances:
        for instance in sexpr.child_all(instances, "path"):
            if len(instance) > 1 and instance[1] == "/":
                return str(sexpr.value(instance, "page", "1"))
    return "1"


def sheet_count(schematic):
    # The export hierarchy is already constrained to local, acyclic paths.
    # Count sheet instances, not distinct files, so reused children are
    # included in the completeness gate.
    def count(path):
        node = sexpr.parse_file(path)
        total = 1
        for sheet in sexpr.child_all(node, "sheet"):
            filename = next(p[2] for p in sexpr.child_all(sheet, "property")
                            if len(p) > 2 and p[1].casefold() == "sheetfile")
            total += count(path.parent / filename)
        return total
    schematic_tree(schematic, schematic)
    return count(schematic)


def export_renders(export, stem, run, explicit_cli=None, explicit_rasterizer=None, *, require_verified=True):
    export = Path(export)
    project = export / "project"
    board = project / (stem + ".kicad_pcb")
    schematic = project / (stem + ".kicad_sch")
    if require_verified:
        native_report = json.loads((export/"verification"/"native-verification.json").read_text(encoding="utf-8"))
        check_native_report(native_report)
    cli = discover(explicit_cli)
    rasterizer = explicit_rasterizer or os.environ.get("RSVG_CONVERT") or shutil.which("rsvg-convert")
    if cli is None or not rasterizer:
        raise RuntimeError("render export requires KiCad 10 CLI and rsvg-convert")
    if require_verified:
        version = native_report["native"]["version"]
    else:
        import subprocess
        version = subprocess.check_output([str(cli), "version"], text=True).strip()
    if not version.startswith("10."):
        raise RuntimeError("render export requires KiCad 10")
    before = project_hashes(project)
    if not board.is_file() or not schematic.is_file():
        raise RuntimeError("missing final native PCB or schematic")
    destination = export / "render"
    pending = export / "render-pending"
    if destination.exists() or pending.exists():
        raise RuntimeError("render output already exists")
    sheets = pending / "schematic-sheets"
    sheets.mkdir(parents=True)
    def native(name, *args):
        run(name, [str(cli), *map(str, args)])
    def png(svg, width):
        require_svg(svg)
        output = svg.with_suffix(".png")
        width_flag = "--output-width" if Path(rasterizer).stem.lower() == "cairosvg" else "--width"
        run("rasterize " + svg.name, [str(rasterizer), width_flag, str(width),
                                     "--output", str(output), str(svg)])
        require_png(output)
        svg.unlink()
        return output
    native("plot all schematic sheets", "sch", "export", "svg",
           "--output", str(sheets)+"/", schematic)
    pages = sorted(sheets.glob("*.svg"))
    expected = sheet_count(schematic)
    if len(pages) != expected:
        raise RuntimeError(f"expected {expected} schematic sheet plots; got {len(pages)}")
    page_images = [png(page, 2800) for page in pages]
    if len(page_images) == 1:
        shutil.copyfile(page_images[0], pending/"schematic.png")
    else:
        root_dir = pending / "root-page"
        root_dir.mkdir()
        native("plot root schematic sheet", "sch", "export", "svg",
               "--pages", root_page(schematic), "--output", str(root_dir)+"/", schematic)
        root_plots = list(root_dir.glob("*.svg"))
        if len(root_plots) != 1:
            raise RuntimeError("cannot identify the root schematic plot")
        png(root_plots[0], 2800).rename(pending/"schematic.png")
        root_dir.rmdir()
    for name, layers in PCB_VIEWS.items():
        svg = pending/(name+".svg")
        args = ["pcb", "export", "svg", "--mode-single", "--fit-page-to-board",
                "--exclude-drawing-sheet", "--layers", layers,
                "--output", str(svg)]
        native("plot " + name, *args, board)
        png(svg, 2200)
    for side in ("top", "bottom"):
        output = pending/("pcb-"+side+"-3d.png")
        native("render PCB " + side + " 3D", "pcb", "render",
               "--side", side, "--width", 2000, "--height", 1600,
               "--output", output, board)
        require_png(output)
    if project_hashes(project) != before:
        raise RuntimeError("rendering modified the accepted native project")
    files = {}
    for path in sorted(pending.rglob("*")):
        if path.is_file():
            files[path.relative_to(pending).as_posix()] = {
                "sha256": sha256(path), "pixels": require_png(path),
            }
    manifest = {
        "status": "complete", "kicad_version": version,
        "native_verification_required": require_verified,
        "pcb_sha256": before[board.name], "project_sources": before,
        "schematic_sheet_count": expected,
        "schematic_root": "schematic.png",
        "schematic_sheets": [p.relative_to(pending).as_posix() for p in page_images],
        "pcb_views": PCB_VIEWS,
        "pcb_view_orientation": "top",
        "notes": ["All 2D PCB layer plots use the same top-view orientation; bottom 3D is the physical underside.",
                  "All-layer plot overlays copper; use individual layers to inspect obscured traces.",
                  "3D previews depend on installed component models; not mechanical fit evidence."],
        "files": files,
    }
    (pending/"manifest.json").write_text(json.dumps(manifest, indent=2)+"\n", encoding="utf-8")
    pending.rename(destination)
    verify_renders(export, stem)
    return manifest


def verify_renders(export, stem):
    """Recheck completeness and exact project/plot hashes before publication."""
    export = Path(export)
    project = export/"project"
    render = export/"render"
    manifest = json.loads((render/"manifest.json").read_text(encoding="utf-8"))
    sources = project_hashes(project)
    if (manifest.get("status") != "complete" or manifest["project_sources"] != sources
            or manifest["pcb_sha256"] != sources[stem+".kicad_pcb"]):
        raise RuntimeError("stale rendered project")
    if manifest.get("pcb_view_orientation") != "top" or manifest.get("pcb_views") != PCB_VIEWS:
        raise RuntimeError("invalid PCB layer view orientation or inventory")
    expected = sheet_count(project/(stem+".kicad_sch"))
    sheets = manifest["schematic_sheets"]
    if len(set(sheets)) != expected or len(sheets) != expected or manifest["schematic_sheet_count"] != expected:
        raise RuntimeError("incomplete schematic render inventory")
    if manifest["schematic_root"] != "schematic.png":
        raise RuntimeError("invalid root schematic render path")
    required = {"schematic.png", "pcb-top-3d.png", "pcb-bottom-3d.png"}
    required.update(name+".png" for name in PCB_VIEWS)
    for page in sheets:
        p = Path(page)
        if p.parent.as_posix() != "schematic-sheets" or p.suffix != ".png":
            raise RuntimeError("invalid schematic render path")
        required.add(page)
    files = manifest["files"]
    if required != set(files):
        raise RuntimeError("unexpected render inventory")
    actual = {p.relative_to(render).as_posix() for p in render.rglob("*")
              if p.is_file() and p != render/"manifest.json"}
    if actual != set(files):
        raise RuntimeError("render inventory differs from actual files")
    for name, record in files.items():
        path = render/name
        if not path.is_file() or sha256(path) != record["sha256"]:
            raise RuntimeError("missing or modified render: "+name)
        if require_png(path) != record["pixels"]:
            raise RuntimeError("render dimensions changed: "+name)
    return manifest
