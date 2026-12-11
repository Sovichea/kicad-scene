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
after compaction for stage guidance and decisions. Refresh context only after an
intentional installation update, not as routine startup. Use `workflow instructions --checklist`
before completing the current gate; see `{DIRECTORY}/START-HERE.md` for navigation.
For new boards, `catalog reference search` precedes `catalog library search`;
if no suitable board exists, research the internet. Record evidence and
provisional assumptions in `docs/reference-research.md`.
At M1/M2 preserve manufacturer symbol arrangement and circuit wiring. For new
or substantially rearranged blocks, use `SchematicPlan` with actual catalog
symbols; review SVGs and save plan JSON. Prefer installed Python planning APIs
where supported; use the legacy JS workflow for unported features. See
`{DIRECTORY}/AUTHORING.md` for exact interfaces and limitations. Pass
`schematic-audit` before requesting schematic approval. Check report freshness
with `schematic-audit --check-report` and use `schematic-diagnose` before
inspecting framework internals; see `{DIRECTORY}/docs/SCHEMATIC-DIAGNOSTICS.md`.
Use actual subagents whenever possible for independent research, parts/catalogs,
sheets/blocks, PCB layout, and other tasks. Dispatch concurrently; isolate edits,
verify integration and report fallback. See `{DIRECTORY}/docs/AGENT-PARALLEL.md`.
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


def _link(path):
    return path.is_symlink() or getattr(path, "is_junction", lambda: False)()


def _inventory(root):
    """Reject links instead of following them during copy or cleanup."""
    if _link(root):
        raise ValueError(f"refusing linked context directory: {root}")
    paths = sorted(root.rglob("*"))
    if any(_link(p) for p in paths):
        raise ValueError(f"linked files in context; reconcile manually: {root}")
    if any(not p.is_file() and not p.is_dir() for p in paths):
        raise ValueError(f"unsupported context file type: {root}")
    return paths


def _verify_managed(root):
    if _link(root) or not (root / MANIFEST).is_file() or _link(root / MANIFEST):
        raise ValueError(f"refusing unmanaged or linked context directory: {root}")
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    if not isinstance(manifest, dict) or manifest.get("schema") != "kicad-scene-agent-context/1":
        raise ValueError(f"unsupported context manifest: {root}")
    files = manifest.get("files")
    if not isinstance(files, dict) or not files:
        raise ValueError(f"missing context file manifest: {root}")
    for name, digest in files.items():
        rel = Path(name)
        file = root / rel
        if (rel.is_absolute() or ".." in rel.parts or rel.as_posix() != name or
                name == MANIFEST or _link(file) or
                not file.resolve().is_relative_to(root.resolve()) or
                not file.is_file() or hashlib.sha256(file.read_bytes()).hexdigest() != digest):
            raise ValueError(f"modified or missing context file: {name}; archive the kit and reprovision")
    return manifest


def _preserve_extras(target, staging, old):
    """Keep non-managed data in the new kit, or refuse conflicting upgrades."""
    managed = old["files"]
    for file in _inventory(target):
        name = file.relative_to(target).as_posix()
        if name == MANIFEST or name in managed:
            continue
        dest = staging / name
        if file.is_dir():
            if dest.exists() and not dest.is_dir():
                raise ValueError(f"untracked context directory conflicts with upgrade: {name}")
            dest.mkdir(parents=True, exist_ok=True)
        else:
            if dest.exists():
                raise ValueError(f"untracked context file conflicts with upgrade: {name}; move it first")
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, dest)


def provision(project, repo, *, refresh=False):
    """Refresh only changed kit content; retain untracked data and rollback on error."""
    project = Path(project)
    repo = Path(repo) if repo is not None else None
    target = project / DIRECTORY
    if _link(target):
        raise ValueError(f"refusing symlink context: {target}")
    old = None
    if target.exists():
        old = _verify_managed(target)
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
        if old is not None:
            # An unchanged refresh must not rename the existing directory or
            # create a backup; AGENTS.md migration still occurs in the caller.
            if _verify_managed(target) != old:
                raise ValueError("context changed during refresh; retry after other writers stop")
            if old == manifest:
                return target
            _inventory(target)
            before = _hashes(target)
            _preserve_extras(target, staging, old)
            if _verify_managed(target) != old or _hashes(target) != before:
                raise ValueError("context changed during staging; retry after other writers stop")
            # Use a separate temporary rollback location: if restoration fails,
            # it must survive cleanup of the staging TemporaryDirectory.
            rollback = Path(tempfile.mkdtemp(prefix=".kicad-scene-stage-rollback-", dir=project))
            backup = rollback / DIRECTORY
            try:
                target.rename(backup)
            except OSError:
                rollback.rmdir()
                raise
            try:
                staging.rename(target)
            except OSError:
                try:
                    backup.rename(target)
                except OSError as exc:
                    raise ValueError(f"context restore failed; original kit retained at {backup}") from exc
                rollback.rmdir()
                raise
            # A verified old kit is reproducible, and untracked data has been
            # copied above. Keep no permanent duplicate after a successful swap.
            shutil.rmtree(rollback)
        else:
            if target.exists() or _link(target):
                raise ValueError(f"context appeared during provisioning: {target}")
            staging.rename(target)
    return target


def prune_backups(project, *, apply=False):
    """List or explicitly remove only complete, unchanged legacy kit backups."""
    project = Path(project)
    # Never discard historical kits without a verified active replacement.
    _verify_managed(project / DIRECTORY)
    output = project / "outputs"
    if _link(output):
        raise ValueError(f"refusing linked backup directory: {output}")
    results = []
    for folder in sorted(output.glob("context-backup-*")):
        result = {"path": folder.relative_to(project).as_posix()}
        try:
            if _link(folder) or not folder.is_dir():
                raise ValueError("not a regular backup directory")
            kit = folder / DIRECTORY
            if set(folder.iterdir()) != {kit}:
                raise ValueError("backup contains other data")
            manifest = _verify_managed(kit)
            paths = _inventory(kit)
            actual = {p.relative_to(kit).as_posix() for p in paths if p.is_file()}
            if actual != set(manifest["files"]) | {MANIFEST}:
                raise ValueError("backup contains untracked files")
            result["bytes"] = sum(p.stat().st_size for p in paths if p.is_file())
        except (OSError, ValueError, TypeError, KeyError) as exc:
            result.update(status="preserved", reason=str(exc))
        else:
            result["status"] = "eligible"
            if apply:
                shutil.rmtree(folder)
                result["status"] = "removed"
        results.append(result)
    return results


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
