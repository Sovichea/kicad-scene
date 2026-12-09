"""Installed project lifecycle: independent of the checkout and safe to rebuild."""
import json
from pathlib import Path

import pytest

from kicad_scene import scene_project, render
from kicad_scene.cli import main


def load(path):
    return json.loads(path.read_text())


def statuses(root):
    return {k: v["status"] for k, v in load(root / "build/generation.json").items()
            if k != "_project"}


def test_init_current_directory_and_preview(tmp_path, monkeypatch):
    root = tmp_path / "test-board"
    root.mkdir()
    inode = root.stat().st_ino
    monkeypatch.chdir(root)
    assert main(["init"]) == 0
    assert root.stat().st_ino == inode
    config = load(root / "scene-project.json")
    assert config["schema"] == scene_project.SCHEMA
    assert config["builder"]["type"] == "native"
    assert not (root / "build").exists()
    authored = root / "source/test-board.kicad_pcb"
    before = authored.read_bytes()
    assert main(["init"]) != 0
    assert authored.read_bytes() == before
    monkeypatch.chdir(root / "source")
    assert main(["generate", "project"]) == 0
    assert (root / "build/project/test-board.kicad_pcb").read_bytes() == before
    assert main(["generate", "preview"]) == 0
    assert (root / "build/project/test-board.review.html").is_file()
    assert main(["generate", "pdn"]) != 0
    assert statuses(root) == {"project": "complete", "preview": "complete", "pdn": "failed"}
    assert main(["generate", "project", "--force"]) == 0
    assert statuses(root) == {"project": "complete"}
    assert not (root / "build/project/test-board.review.html").exists()
    assert authored.read_bytes() == before


def test_all_full_continues_after_render_failure_without_pdn(tmp_path, monkeypatch):
    root = scene_project.init_project(tmp_path / "board")
    monkeypatch.setattr(scene_project, "discover", lambda _: None)
    assert main(["generate", "all", str(root), "--full"]) == 1
    assert statuses(root) == {"project": "complete", "render": "failed",
                              "preview": "complete"}


def test_all_skips_render_and_pdn_by_default(tmp_path, monkeypatch):
    root = scene_project.init_project(tmp_path / "board")
    intent = root / "simulation/pdn/intent.json"
    intent.write_text('{"scenario": "authored"}')
    calls = []
    monkeypatch.setattr(scene_project, "discover", lambda _: Path("kicad-cli"))

    def render_stub(out, stem, run, cli, rasterizer, **kwargs):
        calls.append("render")

    def solve_stub(native, force):
        calls.append("pdn")
        return [{"scenario": "test", "status": "qualified"}]

    def preview_stub(native, force, quick=None):
        assert quick is True
        calls.append("preview")
        return native.with_suffix(".review.html")

    monkeypatch.setattr(scene_project, "export_renders", render_stub)
    monkeypatch.setattr(scene_project.pdn, "solve", solve_stub)
    monkeypatch.setattr(scene_project.viewer, "export_review", preview_stub)
    assert main(["generate", "all", str(root), "--rasterizer", "test"]) == 0
    assert calls == ["preview"]
    assert statuses(root) == {"project": "complete", "preview": "complete"}


def test_all_quick_order_with_optional_pdn(tmp_path, monkeypatch):
    root = scene_project.init_project(tmp_path / "board")
    intent = root / "simulation/pdn/intent.json"
    intent.write_text('{"scenario": "authored"}')
    calls = []
    monkeypatch.setattr(scene_project, "discover", lambda _: Path("kicad-cli"))

    def render_stub(out, stem, run, cli, rasterizer, **kwargs):
        calls.append("render")

    def solve_stub(native, force):
        assert force
        assert (native.parent / "simulation/pdn/intent.json").read_bytes() == intent.read_bytes()
        calls.append("pdn")
        return [{"scenario": "test", "status": "qualified"}]

    def preview_stub(native, force, quick=None):
        assert force
        assert quick is True
        calls.append("preview")
        return native.with_suffix(".review.html")

    monkeypatch.setattr(scene_project, "export_renders", render_stub)
    monkeypatch.setattr(scene_project.pdn, "solve", solve_stub)
    monkeypatch.setattr(scene_project.viewer, "export_review", preview_stub)
    assert main(["generate", "all", str(root), "--pdn", "--rasterizer", "test"]) == 0
    assert calls == ["pdn", "preview"]
    assert all(status == "complete" for status in statuses(root).values())


def test_all_full_uses_native_render_and_full_preview(tmp_path, monkeypatch):
    root = scene_project.init_project(tmp_path / "board")
    intent = root / "simulation/pdn/intent.json"
    intent.write_text('{"scenario": "authored"}')
    calls = []
    monkeypatch.setattr(scene_project, "discover", lambda _: Path("kicad-cli"))

    def render_stub(out, stem, run, cli, rasterizer, **kwargs):
        assert kwargs == {"require_verified": False, "include_inner": True, "quick": False}
        calls.append("render")

    def solve_stub(native, force):
        calls.append("pdn")
        return [{"scenario": "test", "status": "qualified"}]

    def preview_stub(native, force, quick=None):
        assert quick is False
        calls.append("preview")
        return native.with_suffix(".review.html")

    monkeypatch.setattr(scene_project, "export_renders", render_stub)
    monkeypatch.setattr(scene_project.pdn, "solve", solve_stub)
    monkeypatch.setattr(scene_project.viewer, "export_review", preview_stub)
    assert main(["generate", "all", str(root), "--full", "--pdn",
                 "--rasterizer", "test"]) == 0
    assert calls == ["render", "pdn", "preview"]
    assert all(status == "complete" for status in statuses(root).values())


def test_explicit_missing_pdn_is_failure(tmp_path, monkeypatch):
    root = scene_project.init_project(tmp_path / "board")
    path = root / "scene-project.json"
    manifest = load(path)
    manifest["pdn"] = "simulation/pdn/required.json"
    scene_project.write_json(path, manifest)
    monkeypatch.setattr(scene_project, "discover", lambda _: None)
    assert main(["generate", "all", str(path), "--pdn"]) == 1
    assert statuses(root)["pdn"] == "failed"
    assert statuses(root)["preview"] == "complete"


@pytest.mark.parametrize("destination", ["source", "simulation", "library", "export", ".", ".."])
def test_reject_protected_output(tmp_path, destination):
    root = scene_project.init_project(tmp_path / "board")
    assert main(["generate", "project", str(root), "--output", destination, "--force"]) != 0
    assert (root / "source/board.kicad_pcb").is_file()


def test_unmanaged_directory_protected_and_failure_preserves_old_build(tmp_path):
    root = scene_project.init_project(tmp_path / "board")
    unrelated = root / "other"
    unrelated.mkdir()
    (unrelated / "keep").write_text("keep")
    assert main(["generate", "project", str(root), "--output", "other", "--force"]) != 0
    assert (unrelated / "keep").read_text() == "keep"
    assert main(["generate", "project", str(root)]) == 0
    built = root / "build/project/board.kicad_pcb"
    before = built.read_bytes()
    (root / "source/board.kicad_pcb").unlink()
    assert main(["generate", "project", str(root), "--force"]) == 1
    assert built.read_bytes() == before
    assert statuses(root) == {"project": "complete"}
    failed = list(root.glob("build.failed-*"))
    assert len(failed) == 1
    assert load(failed[0] / "generation.json")["project"]["status"] == "failed"


def test_trusted_command_builder(tmp_path):
    root = scene_project.init_project(tmp_path / "code-board")
    path = root / "scene-project.json"
    manifest = load(path)
    manifest["builder"] = {
        "type": "command",
        "command": ["{python}", "{source}/build.py", "{work}", "{stem}"],
        "project_dir": "native", "verification_files": ["report.json"],
        "optional_verification_files": ["optional.json"],
    }
    scene_project.write_json(path, manifest)
    (root / "source/build.py").write_text(
        "from pathlib import Path\nimport shutil,sys\n"
        "work=Path(sys.argv[1]); stem=sys.argv[2]\n"
        "assert Path.cwd().name == 'code-board'\n"
        "native=work/'native';native.mkdir(parents=True)\n"
        "for path in Path('source').glob(stem+'.kicad_*'): shutil.copy2(path,native/path.name)\n"
        "(work/'report.json').write_text('{}')\n")
    assert main(["generate", "project", str(path)]) == 0
    assert (root / "build/project/code-board.kicad_pcb").is_file()
    assert (root / "build/verification/report.json").is_file()
    assert not (root / "build/verification/optional.json").exists()


def test_optional_command_evidence_is_copied_when_present(tmp_path):
    root = scene_project.init_project(tmp_path / "code-board")
    path = root / "scene-project.json"
    manifest = load(path)
    manifest["builder"] = {
        "type": "command",
        "command": ["{python}", "{source}/build.py", "{work}", "{stem}"],
        "project_dir": "native", "optional_verification_files": ["optional.json"],
    }
    scene_project.write_json(path, manifest)
    (root / "source/build.py").write_text(
        "from pathlib import Path\nimport shutil,sys\n"
        "work=Path(sys.argv[1]); stem=sys.argv[2]\n"
        "native=work/'native';native.mkdir(parents=True)\n"
        "for path in Path('source').glob(stem+'.kicad_*'): shutil.copy2(path,native/path.name)\n"
        "(work/'optional.json').write_text('{}')\n")
    assert main(["generate", "project", str(path)]) == 0
    assert (root / "build/verification/optional.json").is_file()


def test_two_layer_render_plan(tmp_path):
    root = scene_project.init_project(tmp_path / "board")
    views = render.pcb_views(root / "source/board.kicad_pcb")
    assert set(views) == {"pcb-top", "pcb-bottom", "pcb-all-layers"}
    assert "In1.Cu" not in views["pcb-all-layers"]
    assert "F.Cu,B.Cu" in views["pcb-all-layers"]


def test_demo_manifests_share_core_schema():
    repo = Path(__file__).resolve().parents[1]
    names = ["buck-converter", "sensor-filter", "compact-radio", "uno-compatible"]
    for name in names:
        demo = repo / "demo" / name
        config, source = scene_project.load_manifest(demo)
        assert config["id"] == name
        assert source == demo / "source"
        assert not (demo / "generate.py").exists()
        assert (demo / config["pdn"]).is_file()


def _delivery_fixture(tmp_path, monkeypatch, *, fail_check=None, omit=None, stale=False):
    """Isolate the stage orchestration from numerical and native renderer tests."""
    import base64

    root = scene_project.init_project(tmp_path / "board")
    intent = root / "simulation/pdn/intent.json"
    intent.write_text(json.dumps({"scenarios": [{"id": "test"}]}))
    calls = []
    for name, module in (("erc", scene_project.erc), ("parity", scene_project.parity),
                         ("drc", scene_project.drc)):
        def check(native, name=name, **kwargs):
            assert native == root / "build/project/board.kicad_pro"
            if name == "drc":
                assert kwargs["require_current_zones"] is True
            calls.append(name)
            return {"status": "incomplete" if fail_check == name else "clean", "findings": []}
        monkeypatch.setattr(module, "check", check)

    def solve_stub(native, force):
        assert force
        calls.append("pdn")
        assert (native.parent / "simulation/pdn/intent.json").read_bytes() == intent.read_bytes()
        return [{"scenario": "test", "status": "qualified"}]

    def render_stub(out, stem, run, cli, rasterizer, **kwargs):
        calls.append("render")
        assert kwargs["include_inner"] and not kwargs["quick"]
        (out / "render").mkdir()
        for side in ("top", "bottom"):
            (out / "render" / f"pcb-{side}-3d.png").write_bytes(side.encode())

    def preview_stub(native, force, quick):
        calls.append("preview")
        assert not quick and force
        target = native.with_suffix(".review.html")
        images = ['<img src="data:image/png;base64,' + base64.b64encode(side.encode()).decode() + f'" alt="pcb-{side}-3d.png">'
                  for side in ("top", "bottom") if side != omit]
        payload = {"results": [] if omit == "pdn" else [{"scenario": "test", "images": {"test": {}}}]}
        target.write_text("\n".join(images) + '<script id="pdn-data" type="application/json">'
                          + json.dumps(payload) + '</script>')
        return target

    monkeypatch.setattr(scene_project, "discover", lambda _: Path("kicad-cli"))
    monkeypatch.setattr(scene_project, "export_renders", render_stub)
    monkeypatch.setattr(scene_project, "verify_renders", lambda out, stem: calls.append("verify_renders"))
    monkeypatch.setattr(scene_project.pdn, "solve", solve_stub)
    monkeypatch.setattr(scene_project.pdn, "status", lambda native: {"results": [
        {"scenario": "test", "status": "qualified", "fresh": not stale}]})
    monkeypatch.setattr(scene_project.viewer, "export_review", preview_stub)
    return root, calls


def test_delivery_runs_all_required_stages_in_order(tmp_path, monkeypatch):
    root, calls = _delivery_fixture(tmp_path, monkeypatch)
    assert main(["generate", "delivery", str(root), "--rasterizer", "test"]) == 0
    assert calls == ["erc", "parity", "drc", "pdn", "render", "preview", "verify_renders"]
    assert statuses(root) == dict.fromkeys((*scene_project.DELIVERY_STAGES, "delivery"), "complete")
    assert load(root / "build/generation.json")["delivery"]["manufacturing_release"] is False
    assert load(root / "build/verification/delivery-verification.json")["project_sources"]


def test_delivery_failed_strict_check_blocks_analysis_and_renders(tmp_path, monkeypatch):
    root, calls = _delivery_fixture(tmp_path, monkeypatch, fail_check="drc")
    assert main(["generate", "delivery", str(root), "--rasterizer", "test"]) == 1
    assert calls == ["erc", "parity", "drc", "preview"]
    assert statuses(root) == {"project": "complete", "verify": "failed", "pdn": "blocked",
                              "render": "blocked", "preview": "complete", "delivery": "failed"}
    assert load(root / "build/verification/delivery-verification.json")["failed_checks"] == ["drc"]


@pytest.mark.parametrize("omit,stale", [("top", False), ("bottom", False), ("pdn", False), (None, True)])
def test_delivery_rejects_missing_review_evidence_or_stale_pdn(tmp_path, monkeypatch, omit, stale):
    root, _ = _delivery_fixture(tmp_path, monkeypatch, omit=omit, stale=stale)
    assert main(["generate", "delivery", str(root), "--rasterizer", "test"]) == 1
    assert statuses(root)["preview"] == statuses(root)["delivery"] == "failed"


def test_delivery_missing_intent_is_not_optional(tmp_path, monkeypatch):
    root, calls = _delivery_fixture(tmp_path, monkeypatch)
    (root / "simulation/pdn/intent.json").unlink()
    assert main(["generate", "delivery", str(root), "--rasterizer", "test"]) == 1
    assert "pdn" not in calls
    assert statuses(root)["pdn"] == statuses(root)["delivery"] == "failed"


def test_delivery_uses_approved_fabrication_options_and_invalidates_independent_stage(tmp_path, monkeypatch):
    root, _ = _delivery_fixture(tmp_path, monkeypatch)
    observed = {}
    original = scene_project.drc.check

    def check(native, **kwargs):
        observed.update(kwargs)
        return original(native, **kwargs)

    monkeypatch.setattr(scene_project.drc, "check", check)
    assert main(["generate", "delivery", str(root), "--rasterizer", "test",
                 "--manufacturer", "jlcpcb", "--profile", "approved-profile",
                 "--stackup", "approved-stackup"]) == 0
    assert observed["manufacturer_name"] == "jlcpcb"
    assert observed["profile_id"] == "approved-profile"
    assert observed["stackup_id"] == "approved-stackup"
    assert main(["generate", "pdn", str(root)]) == 0
    assert statuses(root)["delivery"] == "pending"
