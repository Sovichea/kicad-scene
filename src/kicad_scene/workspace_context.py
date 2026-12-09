"""Provision the public agent interface inside a project, not a source checkout."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
import tempfile

DIRECTORY = ".kicad-scene"
MANIFEST = "context.json"
START = "<!-- kicad-scene:context:start -->"
END = "<!-- kicad-scene:context:end -->"
ENTRY = f"""{START}
## How to use kicad-scene

Your project-local reference kit is at `{DIRECTORY}/`. Read
`{DIRECTORY}/START-HERE.md` first. It maps each design stage to the actual
commands, public API contracts, required inputs and runnable examples.
Read `{DIRECTORY}/CATALOGS.md` before component selection or physical layout.
Use `kicad-scene catalog library search` / `symbol` / `footprint` / `pair`
first, not raw KiCad library scans. Use `kicad-scene catalog reference search`
and `patterns` to find relevant real-board evidence before planning nontrivial
placement and critical routing. Both have pinned public defaults; no repository
access is needed. `catalog status` shows the configured sources.
Read `{DIRECTORY}/AUTHORING.md` before writing schematic or PCB composition code.
For multi-function boards plan a wired root system overview and directional
functional child sheets; common verified global power rails may remain implicit. Use
`{DIRECTORY}/examples/schematic-composition/multi-sheet.mjs` and the public
`composeHierarchy` API rather than reconstructing native hierarchy manually.
Use `pinGeometry`, `placeFacing`, `connectFacing`, `autoFields`, `fitBlock`
and `readabilityReport` for schematic drawing geometry. Resolve findings and
run independent native-file lint and strict ERC on the entire root project.
Load only the relevant skills from `{DIRECTORY}/skills/`, beginning with
`{DIRECTORY}/skills/kicad-scene/SKILL.md` and its linked checklist.
The local `docs/`, `demo/`, `schemas/` and JavaScript runtime are under the
same kit. Paths in those references are relative to the kit root unless
explicitly stated otherwise. Keep authored design files in `source/` and
verification evidence in project `docs/` and `outputs/`, not in the kit.
Run `kicad-scene capabilities --format json` and command-specific `--help`
from the project. Use the installed CLI and documented authoring interfaces;
do not inspect the implementation or request access to the external
kicad-scene repository for ordinary design work. If a documented interface
is missing or fails, report the exact command, input and error; do not
invent an API or bypass verification. Reference demos are examples, not
approved designs for this project. The kit is managed; do not edit it.
{END}
"""


def find_context(path=None):
    """Find the closest project-local kit without accessing the checkout."""
    path = Path.cwd() if path is None else Path(path).resolve()
    for parent in (path, *path.parents):
        kit = parent / DIRECTORY
        if (parent / ".kicad-scene.json").is_file() and (kit / MANIFEST).is_file():
            return kit
    return None


def _copy_public(repo, target):
    # Maintain the checkout's relative link and module layout without Git,
    # Python implementation, tests, experiments, installers or binary tools.
    for name in ("skills", "docs", "demo", "schemas", "examples"):
        shutil.copytree(repo / name, target / name, ignore=shutil.ignore_patterns(
            "__pycache__", "*.pyc", "node_modules", "build", ".git", "outputs", ".venv"))
    authoring = target / "packages/authoring"
    authoring.mkdir(parents=True)
    for file in sorted((repo / "packages/authoring").iterdir()):
        if file.is_file() and (file.name == "README.md" or
                file.suffix == ".mjs" and not file.name.endswith(".test.mjs")):
            shutil.copy2(file, authoring / file.name)
    renderer = target / "packages/renderer"
    renderer.mkdir()
    for name in ("README.md", "package.json"):
        shutil.copy2(repo / "packages/renderer" / name, renderer / name)
    shutil.copytree(repo / "packages/renderer/dist", renderer / "dist")
    # JS imports this shared public layout contract by relative path.
    data = target / "src/kicad_scene/data"
    data.mkdir(parents=True)
    for name in ("page_layouts.json", "font_metrics.json"):
        shutil.copy2(repo / "src/kicad_scene/data" / name, data)
    for name in ("START-HERE.md", "AUTHORING.md", "CATALOGS.md"):
        shutil.copy2(repo / "docs/agent-context" / name, target / name)
    for name in ("LICENSE", "README.md"):
        shutil.copy2(repo / name, target / name)


def _hashes(root):
    return {str(p.relative_to(root).as_posix()): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and p != root / MANIFEST}


def provision(project, repo, *, refresh=False):
    """Create or explicitly refresh the kit; preserve modified files and old snapshots."""
    project, repo = Path(project), Path(repo)
    target = project / DIRECTORY
    if target.is_symlink():
        raise ValueError(f"refusing symlink context: {target}")
    if target.exists():
        if not (target / MANIFEST).is_file():
            raise ValueError(f"refusing to replace existing context directory: {target}")
        manifest = json.loads((target / MANIFEST).read_text(encoding="utf-8"))
        if manifest.get("schema") != "kicad-scene-agent-context/1":
            raise ValueError(f"unsupported context manifest: {target}")
        files = manifest.get("files")
        if not isinstance(files, dict) or not files:
            raise ValueError(f"missing context file manifest: {target}")
        # Validate the provisioned snapshot, but permit generated reference builds
        # or other untracked files alongside it. Never repair by overwriting data.
        for name, digest in files.items():
            file = target / name
            if (not file.resolve().is_relative_to(target.resolve()) or
                    not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != digest):
                raise ValueError(f"modified or missing context file: {name}; archive the kit and reprovision")
        if not refresh:
            return target
    with tempfile.TemporaryDirectory(prefix=".kicad-scene-stage-", dir=project) as stage:
        staging = Path(stage) / "kit"
        staging.mkdir()
        _copy_public(repo, staging)
        from . import __version__
        manifest = {"schema": "kicad-scene-agent-context/1", "version": __version__,
                    "files": _hashes(staging)}
        (staging / MANIFEST).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        if target.exists() or target.is_symlink():
            if not refresh or target.is_symlink():
                raise ValueError(f"context appeared during provisioning: {target}")
            output = project / "outputs"
            if output.is_symlink():
                raise ValueError(f"refusing symlink backup directory: {output}")
            output.mkdir(exist_ok=True)
            backup = Path(tempfile.mkdtemp(prefix="context-backup-", dir=output)) / DIRECTORY
            target.rename(backup)
            try:
                staging.rename(target)
            except OSError:
                backup.rename(target)
                raise
        else:
            staging.rename(target)
    return target


def attach_instructions(project, *, refresh=False):
    """Add managed navigation while preserving project-specific instructions."""
    path = Path(project) / "AGENTS.md"
    if path.is_symlink():
        raise ValueError(f"refusing symlink instructions: {path}")
    original = path.read_text(encoding="utf-8")
    if START in original or END in original:
        if original.count(START) != 1 or original.count(END) != 1 or original.index(START) > original.index(END):
            raise ValueError("malformed context section in AGENTS.md")
        if refresh:
            start, end = original.index(START), original.index(END) + len(END)
            updated = original[:start] + ENTRY.rstrip("\n") + original[end:]
            path.write_text(updated, encoding="utf-8")
        return
    # Supersede legacy generated navigation, not engineering requirements.
    lines = original.splitlines(keepends=True)
    original = "".join(line for line in lines if not (
        line.startswith("Use the compatible kicad-scene checkout at `") and
        line.rstrip().endswith("for the authoring APIs.")))
    replacements = {
        "Read the compatible checkout’s `skills/` and documentation for full linked references.":
            "Use the project-local kit for all usage documentation, public APIs and reference demos.",
        "During G0, follow references/pcb-baseline.md:":
            "During G0, follow .kicad-scene/skills/kicad-scene/references/pcb-baseline.md:",
        "Use the installed kicad-scene references/checklist.md":
            "Use .kicad-scene/skills/kicad-scene/references/checklist.md",
        "at kicad-engineering/references/knowledge/index.md":
            "at .kicad-scene/skills/kicad-engineering/references/knowledge/index.md",
        "Keep the knowledge index current.":
            "Record new knowledge in project docs/; do not edit the managed reference kit.",
    }
    for old, new in replacements.items():
        original = original.replace(old, new)
    if original.startswith("# ") and "\n" in original:
        title, rest = original.split("\n", 1)
        updated = title + "\n\n" + ENTRY + "\n" + rest.lstrip("\n")
    else:
        updated = ENTRY + "\n" + original
    path.write_text(updated, encoding="utf-8")


def ignore_context(project):
    """Keep the generated kit out of project commits without replacing rules."""
    path = Path(project) / ".gitignore"
    if path.is_symlink():
        raise ValueError(f"refusing symlink ignore file: {path}")
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if DIRECTORY + "/" not in text.splitlines():
        with path.open("a", encoding="utf-8") as stream:
            if text and not text.endswith("\n"):
                stream.write("\n")
            stream.write(DIRECTORY + "/\n")
