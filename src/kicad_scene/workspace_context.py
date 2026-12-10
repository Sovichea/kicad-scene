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
IGNORE_START = "# BEGIN kicad-scene managed project ignores"
IGNORE_END = "# END kicad-scene managed project ignores"
PROJECT_IGNORE = f"""{IGNORE_START}
# Reproducible project output and managed local reference kit
/outputs/
/.kicad-scene/
/.kicad-scene-stage-*/
/build/
/dist/
/*.review.html
/source/**/*.review.html
/.openviking/config.local.json

# KiCad local session state, locks and automatic backups
*.kicad_prl
~*.lck
*-backups/
*.kicad_sch-bak
*.kicad_pcb-bak
*.kicad_pro-bak
fp-info-cache

# Local dependencies, bytecode and test caches
.venv/
venv/
node_modules/
__pycache__/
*.py[cod]
.pytest_cache/
.mypy_cache/
.ruff_cache/
*.egg-info/

# Local secrets and OS metadata
.env
.env.*
!.env.example
.DS_Store
Thumbs.db
{IGNORE_END}
"""
ENTRY = f"""{START}
## Agent entry point
Read `requirements.md`; run `kicad-scene workflow instructions` on startup and
after compaction for stage guidance and decisions. Load only relevant guides. Use `workflow instructions --checklist`
before completing the current gate; see `{DIRECTORY}/START-HERE.md` for navigation.
For new boards, `catalog reference search` precedes `catalog library search`;
if no suitable board exists, research the internet. Record evidence and
provisional assumptions in `docs/reference-research.md`.
At M1/M2 preserve manufacturer symbol arrangement and circuit wiring; pass
`schematic-audit` before requesting schematic approval.
Delegate independent ready work concurrently to actual subagents when supported;
see `{DIRECTORY}/docs/AGENT-PARALLEL.md`. Report serial fallback honestly.
Use `memory search` before edits and `knowledge search` for reusable experience.
Every user turn: use `memory add` for new requirements, corrections, preferences
and decisions before edits or replying, even chat-only. Confirm ID; supersede
rather than duplicate. After verification use `memory learn --share` for permitted
de-identified reusable lessons. Report recording failures; no confidential sharing.
Persist progress with `workflow checkpoint`; reopen affected gates when changes
invalidate approvals. Explicit human approval is required at G0, M1, M2, M3 and
M6. The internal M4/M5 are agent gates, not extra human approval stops. Follow current
stage checks and `generate delivery --force` for complete M6 evidence.
Use `{DIRECTORY}/AUTHORING.md` only for the relevant authoring section. Installed
CLI `--help` and the local kit are the public interface; no framework source
checkout exploration. Report missing interfaces or failed checks honestly.
{END}
"""


# Exact historical generated text, not a pattern matching user instructions.
LEGACY_CATALOG_GUIDANCE = """Discover exact components with `kicad-scene catalog library search`, `symbol`,
`footprint` and `pair`; consult the pinned component catalog before inspecting
raw KiCad libraries. For nontrivial PCB functional blocks, search the engineering
reference catalog and inspect applicable patterns before placement and critical
routing. Record references and applicability, or why none is suitable. Use
`.kicad-scene/CATALOGS.md`; catalog data is not automatic design approval."""
REFERENCE_FIRST_GUIDANCE = """Follow the reference-first research sequence in the managed context section
above before component selection and the initial G0/M1 proposal. Record
research in `docs/reference-research.md` and revisit it during physical layout.
Use the library catalog for exact component definitions, not raw library scans.
Reference designs are inspiration, not approved geometry or qualification."""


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
    for name in ("START-HERE.md", "AUTHORING.md", "CATALOGS.md", "OPERATING-MANUAL.md"):
        shutil.copy2(repo / "docs/agent-context" / name, target / name)
    for name in ("LICENSE", "README.md"):
        shutil.copy2(repo / name, target / name)


def _hashes(root):
    return {str(p.relative_to(root).as_posix()): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and p != root / MANIFEST}


def provision(project, repo, *, refresh=False):
    """Create or explicitly refresh the kit; preserve modified files and old snapshots."""
    project = Path(project)
    repo = Path(repo) if repo is not None else None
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
        if repo is None:
            raise ValueError("runtime source is required to provision a new kit")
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
            updated = (original[:start] + ENTRY.rstrip("\n") + original[end:]).replace(
                LEGACY_CATALOG_GUIDANCE, REFERENCE_FIRST_GUIDANCE)
            # Replace only the exact previously generated instructions. If users
            # edited that body, preserve their words instead of guessing.
            from importlib import resources
            data = resources.files("kicad_scene").joinpath("data")
            legacy = data.joinpath("project-agents-legacy.md").read_text(encoding="utf-8")
            compact = data.joinpath("project-agents.md").read_text(encoding="utf-8")
            updated = updated.replace(legacy, compact)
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
    original = original.replace(LEGACY_CATALOG_GUIDANCE, REFERENCE_FIRST_GUIDANCE)
    if original.startswith("# ") and "\n" in original:
        title, rest = original.split("\n", 1)
        updated = title + "\n\n" + ENTRY + "\n" + rest.lstrip("\n")
    else:
        updated = ENTRY + "\n" + original
    path.write_text(updated, encoding="utf-8")


def ignore_context(project):
    """Add project defaults to legacy workspaces without replacing user rules."""
    path = Path(project) / ".gitignore"
    if path.is_symlink():
        raise ValueError(f"refusing symlink ignore file: {path}")
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if IGNORE_START in text or IGNORE_END in text:
        if (text.count(IGNORE_START) != 1 or text.count(IGNORE_END) != 1 or
                text.index(IGNORE_START) > text.index(IGNORE_END)):
            raise ValueError("malformed managed section in .gitignore")
        # Add only the new default; preserve deliberate custom rules after the block.
        rule = "/.openviking/config.local.json"
        if rule not in text.splitlines():
            path.write_text(text.replace(IGNORE_END, rule + "\n" + IGNORE_END, 1), encoding="utf-8")
        return
    # User rules follow the defaults, so explicit negations still take precedence.
    path.write_text(PROJECT_IGNORE + ("\n" + text if text else ""), encoding="utf-8")
