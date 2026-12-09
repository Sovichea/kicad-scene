"""User-facing tool checklist and workspace onboarding regression coverage."""
from pathlib import Path
from types import SimpleNamespace
import json
import shutil
import subprocess
import sys

import pytest

from kicad_scene import setup_cli
from kicad_scene.cli import main

ROOT = Path(__file__).resolve().parents[1]


def test_checklist_defaults_and_optional_toggles():
    def run(answers):
        lines = []
        result = setup_cli.choose_intents(lambda _: next(answers), lines.append)
        return result, "\n".join(lines)
    result, text = run(iter([""]))
    assert result == ["electrical", "routing"]
    assert "[x] Electrical analysis (ngspice [status unknown])" in text
    assert "[x] PCB routing (Freerouting [status unknown])" in text
    assert "DC PDN analysis [embedded]" in text
    assert "[ ] RF and electromagnetic analysis (openEMS [status unknown])" in text
    result, _ = run(iter(["3 4", "4", ""]))
    assert result == ["electrical", "routing", "em"]
    result, _ = run(iter(["2", "", "n", "2", ""]))
    assert result == ["electrical", "routing"]
    assert run(iter(["2", "", "yes"]))[0] == ["electrical"]
    assert run(iter(["q"]))[0] is None
    assert run(iter(["1 2", ""]))[0] == []
    assert "Enter valid" in run(iter(["99", ""]))[1]


def test_intents_expand_shared_dependencies_once():
    assert setup_cli.tools_for_intents(["electrical", "routing", "pdn", "structural", "thermal", "mechanical", "pdn"]) == ["ngspice", "freerouting", "freecad", "gmsh", "ccx"]
    assert setup_cli.tools_for_intents([]) == []
    assert setup_cli.tools_for_intents(["pdn"]) == []
    with pytest.raises(ValueError, match="unknown engineering intent"):
        setup_cli.tools_for_intents(["unknown"])
    assert set(setup_cli.tools_for_intents([key for key, *_ in setup_cli.INTENTS])) == set(setup_cli.TOOL_NAMES)


def test_setup_noninteractive_is_explicit(tmp_path, monkeypatch):
    calls = []
    manager = SimpleNamespace(DEFAULT_ROOT=tmp_path, install_selected=lambda tools, root, offline: calls.append((tools, root, offline)) or [dict(tool=t, status="ready") for t in tools])
    monkeypatch.setattr(setup_cli, "toolchain", lambda repo: manager)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    monkeypatch.delenv("KICAD_SCENE_TOOLCHAIN_ROOT", raising=False)
    assert main(["setup"]) == 2
    assert not calls
    assert main(["setup", "--yes", "--offline", "--tool", "openems"]) == 0
    assert calls == [(["ngspice", "freerouting", "openems"], tmp_path, True)]
    manager.install_selected = lambda *a, **kw: [dict(tool="ngspice", status="manual", detail="missing bison")]
    assert main(["setup", "--yes"]) == 1



def test_setup_intents_and_partial_dependency_failure(tmp_path, monkeypatch, capsys):
    calls = []
    def install(tools, root, offline):
        calls.append(tools)
        return [dict(tool=t, status="manual" if t == "ccx" else "ready") for t in tools]
    monkeypatch.setattr(setup_cli, "toolchain", lambda repo: SimpleNamespace(DEFAULT_ROOT=tmp_path, install_selected=install))
    assert main(["setup", "--intent", "pdn"]) == 2
    assert not calls
    assert main(["setup", "--yes", "--intent", "pdn", "--intent", "thermal", "--intent", "structural", "--tool", "gmsh"]) == 1
    assert calls == [["ngspice", "freerouting", "gmsh", "ccx"]]
    text = capsys.readouterr().out
    assert "Electrical analysis: dependencies ready" in text
    assert "DC PDN analysis: embedded (no separate installation)" in text
    assert "Structural analysis: missing: CalculiX" in text
    assert "Thermal analysis: missing: CalculiX" in text


def test_setup_interactive_expands_selected_group(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True)
    monkeypatch.setattr(setup_cli, "choose_intents", lambda **kwargs: ["electrical", "routing", "thermal"])
    monkeypatch.setattr(setup_cli, "toolchain", lambda repo: SimpleNamespace(DEFAULT_ROOT=tmp_path, inspect_selected=lambda tools, root: {}, install_selected=lambda tools, root, offline: calls.append(tools) or [dict(tool=t, status="ready") for t in tools]))
    assert main(["setup"]) == 0
    assert calls == [["ngspice", "freerouting", "gmsh", "ccx"]]


def test_new_workspace_and_reject_overwrite(tmp_path):
    project = tmp_path / "new board"
    assert main(["new", str(project)]) == 0
    meta = json.loads((project / setup_cli.PROJECT_FILE).read_text())
    assert meta == {"schema": "kicad-scene-workspace/1", "name": "new board", "repo": str(ROOT)}
    instructions = (project / "AGENTS.md").read_text()
    assert "internal M4" in instructions and "human approval" in instructions
    assert "requirements.md" in instructions and str(ROOT) not in instructions
    assert ".kicad-scene/START-HERE.md" in instructions
    assert ".kicad-scene/AUTHORING.md" in instructions
    assert (project / "CLAUDE.md").read_text() == "@AGENTS.md\n"
    assert all((project / directory).is_dir() for directory in ("source", "simulation", "docs", "outputs"))
    assert main(["new", str(project)]) == 2
    assert (project / "AGENTS.md").read_text() == instructions
    assert not list((project / "source").rglob("*.kicad_pcb"))


def test_start_launches_selected_agent_in_project(tmp_path, monkeypatch):
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    ngspice = tmp_path / "sim" / "ngspice"
    calls = []
    which = shutil.which
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: "/mock/codex" if name == "codex" else which(name) if name == "git" else None)
    monkeypatch.setattr(setup_cli, "toolchain", lambda repo: SimpleNamespace(DEFAULT_ROOT=tmp_path / "tools", discover_executable=lambda name, root: ngspice))
    monkeypatch.delenv("KICAD_SCENE_TOOLCHAIN_ROOT", raising=False)
    monkeypatch.setattr(subprocess, "call", lambda cmd, **kw: calls.append((cmd, kw)) or 0)
    assert main(["start", str(project)]) == 0
    cmd, kw = calls[0]
    assert cmd == ["/mock/codex"] and kw["cwd"] == project
    assert kw["env"]["NGSPICE"] == str(ngspice)
    assert kw["env"]["KICAD_SCENE_REPO"] == str(project / ".kicad-scene")
    assert kw["env"]["KICAD_SCENE_TOOLCHAIN_ROOT"] == str(tmp_path / "tools")
    assert main(["start", str(project), "--agent", "claude"]) == 2
    assert len(calls) == 1
    # One-command creation and launch.
    assert main(["new", str(tmp_path / "another"), "--start", "--agent", "codex"]) == 0
    assert len(calls) == 2


def test_start_missing_agent_preserves_project(tmp_path, monkeypatch):
    which = shutil.which
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: which(name) if name == "git" else None)
    project = tmp_path / "board"
    assert main(["new", str(project), "--start"]) == 2
    assert (project / "AGENTS.md").is_file()
    assert main(["start", str(tmp_path)]) == 2


def test_new_cli_from_external_working_directory(tmp_path):
    result = subprocess.run([sys.executable, "-m", "kicad_scene", "new", "board"], cwd=tmp_path, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "board" / "AGENTS.md").is_file()
    assert (tmp_path / "board" / ".git").is_dir()


def test_checklist_displays_discovery_without_changing_selection():
    records = {"ngspice": {"status": "missing"}, "freerouting": {"status": "ready"},
               "gmsh": {"status": "ready"}, "ccx": {"status": "incompatible"},
               "openems": {"status": "ready"}}
    lines = []
    selected = setup_cli.choose_intents(lambda _: "", lines.append, records=records)
    text = "\n".join(lines)
    assert selected == ["electrical", "routing"]
    assert "[x] Electrical analysis (ngspice [missing])" in text
    assert "[x] PCB routing (Freerouting [installed]) - all installed" in text
    assert "[ ] RF and electromagnetic analysis (openEMS [installed]) - all installed" in text
    assert "[ ] Structural analysis (Gmsh [installed], CalculiX [not ready]) - partially installed" in text
    assert "DC PDN analysis [embedded]" in text
    assert not any("PDN analysis" in line and ("[x]" in line or "[ ]" in line) for line in lines)
    lines.clear()
    setup_cli.choose_intents(lambda _: "q", lines.append, records=records, color=True)
    assert "\033[32mFreerouting [installed]\033[0m" in "\n".join(lines)
    assert "\033[32m[embedded]\033[0m" in "\n".join(lines)


def test_pdn_compatibility_argument_needs_no_external_dependencies(tmp_path, monkeypatch, capsys):
    calls = []
    def install(tools, root, offline):
        calls.append(tools)
        return [dict(tool=t, status="ready") for t in tools]
    monkeypatch.setattr(setup_cli, "toolchain", lambda repo: SimpleNamespace(DEFAULT_ROOT=tmp_path, install_selected=install))
    assert main(["setup", "--yes", "--intent", "pdn"]) == 0
    assert calls == [["ngspice", "freerouting"]]
    assert "DC PDN analysis: embedded (no separate installation)" in capsys.readouterr().out


def git_run(project, *args):
    return subprocess.run(["git", *args], cwd=project, capture_output=True, text=True)


def test_new_git_repo_tracks_design_and_ignores_local_artifacts(tmp_path):
    project = setup_cli.create_project(tmp_path / "git board", ROOT)
    assert git_run(project, "rev-parse", "--show-toplevel").stdout.strip() == str(project)
    assert git_run(project, "symbolic-ref", "--short", "HEAD").stdout.strip() == "main"
    assert git_run(project, "rev-parse", "--verify", "HEAD").returncode != 0
    assert git_run(project, "remote").stdout == ""
    keep = ["source/board.kicad_pro", "source/board.kicad_sch", "source/board.kicad_pcb",
            "source/board.kicad_dru", "source/custom.kicad_sym", "source/Custom.pretty/part.kicad_mod",
            "source/Custom.3dshapes/part.step", "source/sym-lib-table", "source/fp-lib-table",
            "source/design.mjs", "simulation/pdn/intent.json", "simulation/circuit.cir",
            "docs/review.svg", "docs/erc.json", "docs/approval.md", "docs/board.review.html",
            "docs/review.png", ".env.example"]
    ignore = ["outputs/board.json", ".kicad-scene/START-HERE.md", "source/board.kicad_prl",
              "source/~board.kicad_pcb.lck", "source/board-backups/backup.zip", "source/fp-info-cache",
              "source/board.review.html", ".venv/bin/python", "source/node_modules/pkg/index.js",
              "source/__pycache__/temp.pyc", ".env", ".env.local", ".pytest_cache/cache"]
    for name in keep + ignore:
        path = project / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not path.exists():
            path.write_text("test")
    for name in keep:
        assert git_run(project, "check-ignore", "-q", "--", name).returncode == 1, name
    for name in ignore:
        assert git_run(project, "check-ignore", "-q", "--", name).returncode == 0, name
    assert git_run(project, "add", ".").returncode == 0
    staged = set(git_run(project, "ls-files").stdout.splitlines())
    assert set(keep + ["AGENTS.md", "CLAUDE.md", "requirements.md", ".gitignore",
                       ".kicad-scene.json", "source/.gitkeep", "simulation/.gitkeep", "docs/.gitkeep"]) <= staged
    assert not set(ignore) & staged


def test_new_requires_git_before_creating_workspace(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(setup_cli.shutil, "which", lambda name: None)
    destination = tmp_path / "board"
    assert main(["new", str(destination)]) == 2
    assert "Git is required" in capsys.readouterr().err
    assert not destination.exists()


def test_new_git_repo_is_independent_of_parent_and_inherited_git_env(tmp_path, monkeypatch):
    assert git_run(tmp_path, "init", "--initial-branch=main").returncode == 0
    monkeypatch.setenv("GIT_DIR", str(tmp_path / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(tmp_path))
    project = setup_cli.create_project(tmp_path / "board", ROOT)
    monkeypatch.delenv("GIT_DIR")
    monkeypatch.delenv("GIT_WORK_TREE")
    assert git_run(project, "rev-parse", "--show-toplevel").stdout.strip() == str(project)
    assert git_run(tmp_path, "rev-parse", "--show-toplevel").stdout.strip() == str(tmp_path)
    assert git_run(tmp_path, "ls-files").stdout == ""
