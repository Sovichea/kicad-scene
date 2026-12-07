"""Exercise the demo render contract without invoking native KiCad in routine CI."""
import json
from pathlib import Path
import struct
import sys
import zlib

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"tools"))
import demo_render


def write_png(path):
    def chunk(tag, data):
        return struct.pack(">I", len(data))+tag+data+struct.pack(">I", zlib.crc32(tag+data)&0xffffffff)
    path.write_bytes(b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">IIBBBBB",8,8,8,2,0,0,0))
                     +chunk(b"IDAT",zlib.compress(b"\0"*200))+chunk(b"IEND",b""))


def fixture(tmp_path, monkeypatch, multi=True):
    export=tmp_path/"export"
    project=export/"project"
    project.mkdir(parents=True)
    (project/"test.kicad_pcb").write_text("(kicad_pcb)")
    (project/"test.kicad_pro").write_text("{}")
    sheet='(sheet (property "Sheetfile" "child.kicad_sch"))' if multi else ""
    (project/"test.kicad_sch").write_text('(kicad_sch (sheet_instances (path "/" (page "1"))) '+sheet+')')
    if multi:
        (project/"child.kicad_sch").write_text("(kicad_sch)")
    verification=export/"verification"
    verification.mkdir()
    (verification/"native-verification.json").write_text(json.dumps({"native":{
        "available":True,"clean":True,"version":"10.0.8",
        "checks":{
            "erc":{"status":"clean","collections":["violations"]},
            "drc":{"status":"clean","collections":["violations","unconnected_items"]},
            "parity":{"status":"clean","collections":["schematic_parity"]},
        }}}))
    monkeypatch.setattr(demo_render,"discover",lambda _:Path("kicad-cli"))
    svg='<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 8 8"><path d="M0 0L8 8"/></svg>'
    commands=[]
    def run(name, cmd):
        commands.append(cmd)
        output=Path(cmd[cmd.index("--output")+1])
        if cmd[1:4]==["sch","export","svg"]:
            (output/"test.svg").write_text(svg)
            if multi and "--pages" not in cmd:
                (output/"test-child.svg").write_text(svg)
        elif output.suffix==".svg":
            output.write_text(svg)
        else:
            write_png(output)
    return export,project,run,commands


@pytest.mark.parametrize("multi",[False,True])
def test_complete_native_render_package(tmp_path,monkeypatch,multi):
    export,project,run,commands=fixture(tmp_path,monkeypatch,multi)
    report=demo_render.export_renders(export,"test",run,explicit_rasterizer="rsvg-convert")
    assert report["schematic_sheet_count"]==(2 if multi else 1)
    assert report["pcb_sha256"]==demo_render.sha256(project/"test.kicad_pcb")
    assert (export/"render"/"schematic.png").is_file()
    assert (export/"render"/"pcb-bottom-3d.png").is_file()
    plots = [cmd for cmd in commands if cmd[1:4] == ["pcb", "export", "svg"]]
    assert len(plots) == len(demo_render.PCB_VIEWS)
    assert all("--mirror" not in cmd for cmd in plots)
    assert any("B.Cu,B.Paste,B.SilkS,Edge.Cuts" in cmd for cmd in plots)
    assert report["pcb_view_orientation"] == "top"
    assert any(cmd[1:3] == ["pcb", "render"] and cmd[cmd.index("--side")+1] == "bottom"
               for cmd in commands)
    assert demo_render.verify_renders(export,"test")==report
    (export/"render"/"pcb-top.png").unlink()
    with pytest.raises(RuntimeError,match="inventory"):
        demo_render.verify_renders(export,"test")


def test_quick_render_omits_inner_layers(tmp_path, monkeypatch):
    export, project, run, commands = fixture(tmp_path, monkeypatch, multi=False)
    report = demo_render.export_renders(
        export, "test", run, explicit_rasterizer="rsvg-convert",
        include_inner=False, quick=True)
    assert report["include_inner_layers"] is False
    assert report["quick_render"] is True
    assert set(report["pcb_views"]) == {"pcb-top", "pcb-bottom"}
    plots = [cmd for cmd in commands if cmd[1:4] == ["pcb", "export", "svg"]]
    assert len(plots) == 2
    assert demo_render.verify_renders(export, "test") == report


def test_reject_incomplete_sheet_output(tmp_path,monkeypatch):
    export,project,run,_=fixture(tmp_path,monkeypatch)
    def missing_page(name,cmd):
        run(name,cmd)
        if name=="plot all schematic sheets":
            (export/"render-pending"/"schematic-sheets"/"test-child.svg").unlink()
    with pytest.raises(RuntimeError,match="expected 2 schematic"):
        demo_render.export_renders(export,"test",missing_page,explicit_rasterizer="rsvg-convert")
    assert not (export/"render").exists()


def test_reject_changed_project(tmp_path,monkeypatch):
    export,project,run,_=fixture(tmp_path,monkeypatch)
    demo_render.export_renders(export,"test",run,explicit_rasterizer="rsvg-convert")
    (project/"child.kicad_sch").write_text("(kicad_sch (version 20250101))")
    with pytest.raises(RuntimeError,match="stale rendered project"):
        demo_render.verify_renders(export,"test")


def test_reject_wrong_layer_orientation(tmp_path, monkeypatch):
    export, project, run, _ = fixture(tmp_path, monkeypatch)
    demo_render.export_renders(export, "test", run, explicit_rasterizer="rsvg-convert")
    path = export/"render"/"manifest.json"
    report = json.loads(path.read_text())
    report["pcb_view_orientation"] = "mirrored"
    path.write_text(json.dumps(report))
    with pytest.raises(RuntimeError, match="orientation"):
        demo_render.verify_renders(export, "test")
