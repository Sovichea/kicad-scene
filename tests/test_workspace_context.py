"""Exercise project-local public interfaces, not merely instruction text."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from kicad_scene import onboarding, setup_cli, workspace_context
from kicad_scene.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_new_provisions_runtime_and_linked_public_assets(tmp_path, monkeypatch):
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    kit = project / workspace_context.DIRECTORY
    manifest = json.loads((kit / "context.json").read_text())
    assert manifest["schema"] == "kicad-scene-agent-context/1"
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((kit / name).read_bytes()).hexdigest() == digest
    for path in ("START-HERE.md", "AUTHORING.md", "skills/kicad-scene/SKILL.md",
                 "skills/kicad-scene/references/checklist.md", "docs/ROUTING.md",
                 "demo/sensor-filter/source/compose.mjs", "demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_pcb",
                 "packages/authoring/schematic.mjs", "packages/renderer/dist/index.js",
                 "src/kicad_scene/data/page_layouts.json", "src/kicad_scene/data/font_metrics.json",
                 "packages/authoring/composition.mjs", "packages/authoring/hierarchy.mjs",
                 "packages/authoring/hierarchy-routing.mjs",
                 "examples/schematic-composition/multi-sheet.mjs"):
        assert (kit / path).is_file(), path
    for private in (".git", "tools", "experiments", "tests", "src/kicad_scene/cli.py"):
        assert not (kit / private).exists()
    # The generated project and its public kit must both teach visual planning
    # before invoking the schematic engine, not only previewing its output.
    assert "SchematicPlan" in (project / "AGENTS.md").read_text()
    authoring = (kit / "AUTHORING.md").read_text()
    assert "Plan in SVG first, materialize native geometry second" in authoring
    assert "Structured SVG planning recipe" in authoring
    assert (kit / "packages/authoring/schematic-plan.mjs").is_file()
    assert (kit / "docs/SCHEMATIC-PLANNING.md").is_file()
    assert "never an independently drawn plan" not in authoring

    for entry in (project / "AGENTS.md", kit / "START-HERE.md"):
        guidance = entry.read_text()
        assert "subagents whenever possible" in guidance
        assert "parts/catalogs" in guidance and "PCB layout" in guidance
    for name in ("kicad-scene", "kicad-schematic", "kicad-layout", "kicad-library", "kicad-engineering"):
        assert "subagents whenever possible" in (kit / f"skills/{name}/SKILL.md").read_text()
    assert "isolated candidates" in (kit / "docs/AGENT-PARALLEL.md").read_text()
    assert [p.name for p in (project / "source").iterdir()] == [".gitkeep"]
    assert ".kicad-scene/" in (project / ".gitignore").read_text()
    monkeypatch.chdir(project / "source")
    assert onboarding.skill_root() == kit / "skills"
    report = onboarding.capabilities(["new", "context"])
    assert report["agent_context"]["root"] == str(kit)
    assert report["authoring"]["source_root"] == str(kit)
    assert not report["authoring"]["missing_files"]
    assert onboarding.guide("design") == (kit / "skills/kicad-scene/references/design.md").read_text()


def test_migrate_existing_project_and_preserve_instructions(tmp_path, monkeypatch):
    project = tmp_path / "legacy"
    project.mkdir()
    config = {"schema": "kicad-scene-workspace/1", "repo": str(ROOT), "name": "legacy"}
    (project / ".kicad-scene.json").write_text(json.dumps(config))
    (project / ".gitignore").write_text("# custom rule\n/local-data/\n!/source/board.review.html\n")
    agents = project / "AGENTS.md"
    agents.write_text(f"# Project\n\nUse the compatible kicad-scene checkout at `{ROOT}` for the authoring APIs.\nCustom rule: no through-hole connectors.\n")
    assert main(["context", str(project)]) == 0
    first = agents.read_text()
    assert "Custom rule: no through-hole connectors." in first
    assert str(ROOT) not in first
    assert first.count(workspace_context.START) == 1
    assert ".kicad-scene/" in (project / ".gitignore").read_text()
    ignore = (project / ".gitignore").read_text()
    assert ignore.endswith("# custom rule\n/local-data/\n!/source/board.review.html\n")
    assert not (project / ".git").exists()
    # Context must remain usable when the original checkout is unavailable.
    config["repo"] = str(tmp_path / "missing")
    (project / ".kicad-scene.json").write_text(json.dumps(config))
    monkeypatch.setattr(setup_cli, "checkout", lambda *a: pytest.fail("checkout unexpectedly accessed"))
    assert main(["context", str(project)]) == 0
    assert agents.read_text() == first
    assert (project / ".gitignore").read_text() == ignore


def test_context_refuses_unmanaged_directory(tmp_path):
    (tmp_path / ".kicad-scene").mkdir()
    local = tmp_path / ".kicad-scene/custom.md"
    local.write_text("user data")
    with pytest.raises(ValueError, match="refusing"):
        workspace_context.provision(tmp_path, ROOT)
    assert local.read_text() == "user data"


@pytest.mark.skipif(not shutil.which("node"), reason="Node unavailable")
def test_node_public_imports_and_example_outside_checkout(tmp_path):
    project = setup_cli.create_project(tmp_path / "standalone", ROOT)
    source = project / "source" / "probe.mjs"
    source.write_text("""
import {Sheet,uuidFactory} from '../.kicad-scene/packages/authoring/schematic.mjs';
import {Board,boardToScene} from '../.kicad-scene/packages/authoring/pcb.mjs';
import {renderScene,renderLibraryObject} from '../.kicad-scene/packages/renderer/dist/index.js';
import {verifyNative} from '../.kicad-scene/packages/authoring/verify.mjs';
import {openCatalogSource} from '../.kicad-scene/packages/authoring/catalog-node.mjs';
import {sensor} from '../.kicad-scene/demo/sensor-filter/source/compose.mjs';
import {composeHierarchy} from '../.kicad-scene/packages/authoring/hierarchy.mjs';
import {buildFixture} from '../.kicad-scene/examples/schematic-composition/multi-sheet.mjs';
const b=new Board({title:'probe',outline:[0,0,10,10],nets:['GND'],rules:{},catalogId:'probe',packageId:'probe'});
const result=renderScene(boardToScene(b.model,b.objects,'probe'),{layers:['Edge.Cuts']});
if (!result.svg.includes('<svg') || [Sheet,uuidFactory,renderLibraryObject,verifyNative,openCatalogSource,sensor,composeHierarchy,buildFixture].some(f=>typeof f!=='function')) process.exit(1);
""")
    result = subprocess.run(["node", str(source)], cwd=project, capture_output=True, text=True, timeout=30)
    assert result.returncode == 0, result.stderr


def test_context_refuses_modified_managed_file(tmp_path):
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    manual = project / ".kicad-scene/START-HERE.md"
    manual.write_text("local edits")
    assert main(["context", str(project)]) == 2
    assert manual.read_text() == "local edits"


def test_refresh_noop_preserves_project(tmp_path):
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    kit = project / ".kicad-scene"
    instructions = project / "AGENTS.md"
    instructions.write_text(instructions.read_text() + "\nCustom rule: 4 layers.\n")
    (kit / "untracked-evidence.json").write_text("{}")
    (project / "source/board.mjs").write_text("// board")
    before = (kit / "context.json").stat().st_mtime_ns
    assert main(["context", str(project), "--refresh"]) == 0
    assert (kit / "context.json").stat().st_mtime_ns == before
    assert not list((project / "outputs").glob("context-backup-*"))
    assert (kit / "untracked-evidence.json").is_file()
    assert (kit / "CATALOGS.md").is_file()
    assert "Custom rule: 4 layers." in instructions.read_text()
    assert instructions.read_text().count(workspace_context.START) == 1
    assert (project / "source/board.mjs").read_text() == "// board"
    (kit / "CATALOGS.md").write_text("custom edits")
    assert main(["context", str(project), "--refresh"]) == 2
    assert (kit / "CATALOGS.md").read_text() == "custom edits"


def test_reference_research_precedes_component_selection_in_new_workspace(tmp_path):
    project = setup_cli.create_project(tmp_path / "reference-first", ROOT)
    instructions = (project / "AGENTS.md").read_text()
    kit = project / ".kicad-scene"
    for text in (instructions, (kit / "START-HERE.md").read_text(),
                 (kit / "skills/kicad-scene/SKILL.md").read_text()):
        assert text.index("catalog reference search") < text.index("catalog library search")
        assert "docs/reference-research.md" in text
        assert "internet" in text
    assert "provisional" in instructions
    research = (kit / "skills/kicad-schematic/references/architecture/reference-designs.md").read_text()
    assert "no suitable whole-board precedent" in research
    assert "failed requests" in research
    assert "not an additional human approval gate" in research
    assert not (project / "docs/reference-research.md").exists()  # No fabricated evidence.


def test_refresh_migrates_exact_legacy_catalog_guidance(tmp_path):
    project = setup_cli.create_project(tmp_path / "legacy-order", ROOT)
    agents = project / "AGENTS.md"
    original = agents.read_text()
    start = original.index(workspace_context.START)
    end = original.index(workspace_context.END) + len(workspace_context.END)
    legacy = (original[:start] + workspace_context.START + "\nOld managed navigation.\n"
              + workspace_context.END + "\n\n" + workspace_context.LEGACY_CATALOG_GUIDANCE
              + "\n\nCustom rule: preserve the 50 mm board outline.\n")
    agents.write_text(legacy)
    assert main(["context", str(project), "--refresh"]) == 0
    refreshed = agents.read_text()
    assert workspace_context.LEGACY_CATALOG_GUIDANCE not in refreshed
    assert workspace_context.REFERENCE_FIRST_GUIDANCE in refreshed
    assert "Custom rule: preserve the 50 mm board outline." in refreshed
    assert refreshed.count(workspace_context.START) == 1
    assert main(["context", str(project), "--refresh"]) == 0
    assert agents.read_text() == refreshed


def test_complete_delivery_guidance_is_provisioned_and_refreshable(tmp_path):
    project = setup_cli.create_project(tmp_path / "delivery", ROOT)
    kit = project / workspace_context.DIRECTORY
    agents = project / "AGENTS.md"
    assert "generate delivery --force" in agents.read_text()
    for path in ("START-HERE.md", "AUTHORING.md", "skills/kicad-scene/references/delivery.md",
                 "skills/kicad-scene/references/checklist.md"):
        assert "generate delivery --force" in (kit / path).read_text()
    agents.write_text(agents.read_text().replace("stage checks and `generate delivery --force` for complete M6 evidence.", "Legacy navigation text") + "\nCustom rule: keep approved anchors.\n")
    assert main(["context", str(project), "--refresh"]) == 0
    assert "Custom rule: keep approved anchors." in agents.read_text()
    assert "stage checks and `generate delivery --force` for complete M6 evidence." in agents.read_text()


def test_refresh_legacy_missing_checkout_uses_current_installation(tmp_path):
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    config_path = project / setup_cli.PROJECT_FILE
    config = json.loads(config_path.read_text())
    config["repo"] = str(tmp_path / "deleted-checkout")
    config["custom"] = "preserve"
    config_path.write_text(json.dumps(config))
    assert main(["context", str(project), "--refresh"]) == 0
    updated = json.loads(config_path.read_text())
    assert "repo" not in updated and updated["custom"] == "preserve"

def test_changed_refresh_preserves_extra_files_and_rollback(tmp_path, monkeypatch):
    project = tmp_path / "board"; project.mkdir()
    version = {"value": "old"}
    def populate(repo, dest):
        (dest / "managed.md").write_text(version["value"])
    monkeypatch.setattr(workspace_context, "_copy_public", populate)
    kit = workspace_context.provision(project, ROOT)
    (kit / "custom.json").write_text("user evidence")
    version["value"] = "new"
    workspace_context.provision(project, ROOT, refresh=True)
    assert (kit / "managed.md").read_text() == "new"
    assert (kit / "custom.json").read_text() == "user evidence"
    assert not list(project.glob(".kicad-scene-stage-*"))
    assert not list((project / "outputs").glob("context-backup-*"))
    def conflict(repo, dest):
        populate(repo, dest)
        (dest / "custom.json").write_text("new managed content")
    monkeypatch.setattr(workspace_context, "_copy_public", conflict)
    with pytest.raises(ValueError, match="untracked context file conflicts"):
        workspace_context.provision(project, ROOT, refresh=True)
    assert (kit / "custom.json").read_text() == "user evidence"
    monkeypatch.setattr(workspace_context, "_copy_public", populate)
    version["value"] = "third"
    original = Path.rename
    def fail_stage_swap(self, dest):
        if self.name == "kit":
            raise OSError("simulated swap failure")
        return original(self, dest)
    monkeypatch.setattr(Path, "rename", fail_stage_swap)
    with pytest.raises(OSError, match="simulated swap failure"):
        workspace_context.provision(project, ROOT, refresh=True)
    assert (kit / "managed.md").read_text() == "new"
    assert (kit / "custom.json").read_text() == "user evidence"


def test_prune_only_clean_legacy_backups(tmp_path, monkeypatch):
    project = tmp_path / "board"; project.mkdir()
    monkeypatch.setattr(workspace_context, "_copy_public",
                        lambda repo, dest: (dest / "managed.md").write_text("managed"))
    kit = workspace_context.provision(project, ROOT)
    output = project / "outputs"; output.mkdir()
    for name in ("clean", "extra", "edited"):
        shutil.copytree(kit, output / ("context-backup-"+name) / ".kicad-scene")
    (output / "context-backup-extra/.kicad-scene/user.txt").write_text("keep")
    (output / "context-backup-edited/.kicad-scene/managed.md").write_text("keep")
    (output / "other.txt").write_text("keep")
    preview = workspace_context.prune_backups(project)
    assert [r["status"] for r in preview] == ["eligible", "preserved", "preserved"]
    assert (output / "context-backup-clean").is_dir()
    result = workspace_context.prune_backups(project, apply=True)
    assert [r["status"] for r in result] == ["removed", "preserved", "preserved"]
    assert not (output / "context-backup-clean").exists()
    assert (output / "context-backup-extra/.kicad-scene/user.txt").read_text() == "keep"
    assert (output / "context-backup-edited/.kicad-scene/managed.md").read_text() == "keep"
    assert (output / "other.txt").read_text() == "keep"
    assert (kit / "managed.md").read_text() == "managed"
