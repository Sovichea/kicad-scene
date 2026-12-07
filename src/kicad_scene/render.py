"""Create review images from the final native project, never a stale scene.

Native KiCad plots every schematic sheet and actual filled copper. rsvg-convert
rasterizes the SVGs without changing aspect ratio. 3D images are native
raytraced previews, not proof of component model coverage or enclosure fit.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import struct
import xml.etree.ElementTree as ET

from kicad_scene import sexpr
from kicad_scene.native import discover
from kicad_scene.pcb_export import schematic_tree
from .native_artifacts import check_native_report, sha256

PCB_VIEWS = {
    "pcb-top": "F.Cu,F.Paste,F.SilkS,Edge.Cuts",
    "pcb-bottom": "B.Cu,B.Paste,B.SilkS,Edge.Cuts",
    "pcb-all-layers": "F.Cu,In1.Cu,In2.Cu,B.Cu,F.SilkS,B.SilkS,Edge.Cuts",
    "pcb-inner1": "In1.Cu,Edge.Cuts",
    "pcb-inner2": "In2.Cu,Edge.Cuts",
}

def pcb_views(board, *, include_inner=True):
    """Plan layer plots for the actual copper stack, not a fixed four-layer board.

    Quick renders keep only the top and bottom copper views because dense
    inner-plane SVGs are much slower to rasterize. Full publication renders
    add the combined and per-inner-layer views.
    """
    node = sexpr.child(sexpr.parse_file(board), "layers")
    if node is None:
        if include_inner:
            return dict(PCB_VIEWS)
        return {name: PCB_VIEWS[name] for name in ("pcb-top", "pcb-bottom")}
    copper = [entry[1] for entry in node[1:] if isinstance(entry, list)
              and len(entry) > 1 and isinstance(entry[1], str) and entry[1].endswith(".Cu")]
    if "F.Cu" not in copper or "B.Cu" not in copper:
        raise ValueError("PCB layer table must contain F.Cu and B.Cu")
    inner = [layer for layer in copper if layer not in ("F.Cu", "B.Cu")]
    views = {
        "pcb-top": PCB_VIEWS["pcb-top"],
        "pcb-bottom": PCB_VIEWS["pcb-bottom"],
    }
    if not include_inner:
        return views
    views["pcb-all-layers"] = ",".join(
        ["F.Cu", *inner, "B.Cu", "F.SilkS", "B.SilkS", "Edge.Cuts"])
    for i, layer in enumerate(inner, 1):
        views[f"pcb-inner{i}"] = f"{layer},Edge.Cuts"
    return views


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


def export_renders(export, stem, run, explicit_cli=None, explicit_rasterizer=None, *,
                   require_verified=True, include_inner=True, quick=False):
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
    schematic_width = 1600 if quick else 2800
    pcb_width = 1600 if quick else 2200
    render_width, render_height = (1600, 1200) if quick else (2000, 1600)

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
    views = pcb_views(board, include_inner=include_inner)
    root_dir = pending / "root-page"

    def root_image():
        root_dir.mkdir()
        native("plot root schematic sheet", "sch", "export", "svg",
               "--pages", root_page(schematic), "--output", str(root_dir)+"/", schematic)
        root_plots = list(root_dir.glob("*.svg"))
        if len(root_plots) != 1:
            raise RuntimeError("cannot identify the root schematic plot")
        return png(root_plots[0], schematic_width)

    def pcb_image(name, layers):
        svg = pending/(name+".svg")
        native("plot " + name, "pcb", "export", "svg", "--mode-single",
               "--fit-page-to-board", "--exclude-drawing-sheet",
               "--layers", layers, "--output", svg, board)
        return png(svg, pcb_width)

    def render_3d(side):
        output = pending/("pcb-"+side+"-3d.png")
        native("render PCB " + side + " 3D", "pcb", "render",
               "--side", side, "--width", render_width, "--height", render_height,
               "--output", output, board)
        require_png(output)
        return output

    workers = min(4, max(1, os.cpu_count() or 1))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        page_futures = [pool.submit(png, page, schematic_width) for page in pages]
        root_future = pool.submit(root_image) if len(pages) > 1 else None
        view_futures = {name: pool.submit(pcb_image, name, layers)
                        for name, layers in views.items()}
        side_futures = {side: pool.submit(render_3d, side)
                        for side in ("top", "bottom")}
        page_images = [future.result() for future in page_futures]
        if len(page_images) == 1:
            shutil.copyfile(page_images[0], pending/"schematic.png")
        elif root_future is not None:
            root_future.result().rename(pending/"schematic.png")
            root_dir.rmdir()
        for future in view_futures.values():
            future.result()
        for future in side_futures.values():
            future.result()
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
        "include_inner_layers": include_inner,
        "quick_render": quick,
        "pcb_sha256": before[board.name], "project_sources": before,
        "schematic_sheet_count": expected,
        "schematic_root": "schematic.png",
        "schematic_sheets": [p.relative_to(pending).as_posix() for p in page_images],
        "pcb_views": views,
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
    views = pcb_views(project / (stem + ".kicad_pcb"),
                      include_inner=manifest.get("include_inner_layers", True))
    if manifest.get("pcb_view_orientation") != "top" or manifest.get("pcb_views") != views:
        raise RuntimeError("invalid PCB layer view orientation or inventory")
    expected = sheet_count(project/(stem+".kicad_sch"))
    sheets = manifest["schematic_sheets"]
    if len(set(sheets)) != expected or len(sheets) != expected or manifest["schematic_sheet_count"] != expected:
        raise RuntimeError("incomplete schematic render inventory")
    if manifest["schematic_root"] != "schematic.png":
        raise RuntimeError("invalid root schematic render path")
    required = {"schematic.png", "pcb-top-3d.png", "pcb-bottom-3d.png"}
    required.update(name+".png" for name in views)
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
