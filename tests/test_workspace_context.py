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
    assert not list((project / "source").iterdir())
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
    agents = project / "AGENTS.md"
    agents.write_text(f"# Project\n\nUse the compatible kicad-scene checkout at `{ROOT}` for the authoring APIs.\nCustom rule: no through-hole connectors.\n")
    assert main(["context", str(project)]) == 0
    first = agents.read_text()
    assert "Custom rule: no through-hole connectors." in first
    assert str(ROOT) not in first
    assert first.count(workspace_context.START) == 1
    assert ".kicad-scene/" in (project / ".gitignore").read_text()
    # Context must remain usable when the original checkout is unavailable.
    config["repo"] = str(tmp_path / "missing")
    (project / ".kicad-scene.json").write_text(json.dumps(config))
    monkeypatch.setattr(setup_cli, "checkout", lambda *a: pytest.fail("checkout unexpectedly accessed"))
    assert main(["context", str(project)]) == 0
    assert agents.read_text() == first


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


def test_refresh_archives_context_and_preserves_project(tmp_path):
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    kit = project / ".kicad-scene"
    instructions = project / "AGENTS.md"
    instructions.write_text(instructions.read_text() + "\nCustom rule: 4 layers.\n")
    (kit / "untracked-evidence.json").write_text("{}")
    (project / "source/board.mjs").write_text("// board")
    assert main(["context", str(project), "--refresh"]) == 0
    backups = list((project / "outputs").glob("context-backup-*/.kicad-scene"))
    assert len(backups) == 1 and (backups[0] / "untracked-evidence.json").is_file()
    assert (kit / "CATALOGS.md").is_file()
    assert "Custom rule: 4 layers." in instructions.read_text()
    assert instructions.read_text().count(workspace_context.START) == 1
    assert (project / "source/board.mjs").read_text() == "// board"
    (kit / "CATALOGS.md").write_text("custom edits")
    assert main(["context", str(project), "--refresh"]) == 2
    assert (kit / "CATALOGS.md").read_text() == "custom edits"
