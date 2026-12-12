"""Installed, read-only discovery and portable agent guidance."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from importlib import resources
from pathlib import Path

from . import __version__, native
from .workspace_context import find_context
from .catalog_cli import describe as describe_catalogs

TOPICS = ("start", "design", "modify", "components", "routing", "verification", "delivery")
MASTER = "kicad-scene"
CATALOG = "https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/"


def skill_root():
    local = find_context()
    if local is not None:
        return local / "skills"
    # Prefer the canonical checkout for editable installations; wheels carry
    # the identical Markdown tree as a separate data-only Python package.
    source = Path(__file__).resolve().parents[2] / "skills"
    if (source / MASTER / "SKILL.md").is_file():
        return source
    return resources.files("kicad_scene_skills")


def _walk(root, prefix=()):
    for child in sorted(root.iterdir(), key=lambda item: item.name):
        parts = (*prefix, child.name)
        if child.is_dir() and not child.name.startswith(".") and child.name != "__pycache__":
            yield from _walk(child, parts)
        elif child.is_file() and child.name.endswith(".md"):
            yield parts, child


def skill_names(root=None):
    root = skill_root() if root is None else root
    return sorted(item.name for item in root.iterdir()
                  if item.is_dir() and item.joinpath("SKILL.md").is_file())


def guide(topic="start", root=None):
    if topic not in TOPICS:
        raise ValueError(f"unknown guide topic: {topic}")
    root = skill_root() if root is None else root
    entry = root.joinpath(MASTER, "SKILL.md") if topic == "start" else root.joinpath(
        MASTER, "references", topic + ".md"
    )
    return entry.read_text(encoding="utf-8")


def export_skills(destination, root=None):
    """Copy the complete linked skill tree; never replace differing files."""
    root = skill_root() if root is None else root
    destination = Path(destination).expanduser().resolve()
    source_files = [(parts, child.read_bytes()) for parts, child in _walk(root)]
    if not source_files or MASTER not in skill_names(root):
        raise ValueError("master skill assets are missing")
    conflicts = []
    for parts, content in source_files:
        target = destination.joinpath(*parts)
        for parent in (target, *target.parents):
            if parent == destination:
                break
            if parent.is_symlink():
                conflicts.append(str(parent))
                break
            if parent != target and parent.exists() and not parent.is_dir():
                conflicts.append(str(parent))
                break
        else:
            pass
        if target.exists() and (not target.is_file() or target.read_bytes() != content):
            conflicts.append(str(target))
    if destination.exists() and not destination.is_dir():
        conflicts.append(str(destination))
    if conflicts:
        raise ValueError("skill export would overwrite or traverse conflicting paths: "
                         + ", ".join(sorted(set(conflicts))[:8]))
    written = 0
    for parts, content in source_files:
        target = destination.joinpath(*parts)
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.exists():
            # Exclusive creation also protects a file created since preflight.
            with target.open("xb") as stream:
                stream.write(content)
            written += 1
    return {"schema": "kicad-scene-skill-export/1", "status": "complete",
            "destination": str(destination), "skill_count": len(skill_names(root)),
            "files": len(source_files), "written": written,
            "activation": "not_checked"}


def _authoring(repo):
    from .runtime import runtime_root
    try:
        candidate = runtime_root(repo) if repo else (find_context() or runtime_root())
    except ValueError:
        candidate = Path(repo).expanduser().resolve() if repo else Path(__file__).resolve().parent / "runtime"
    required = ("packages/authoring/schematic.mjs", "packages/authoring/pcb.mjs",
                "packages/authoring/catalog-node.mjs", "packages/authoring/composition.mjs",
                "packages/authoring/hierarchy.mjs", "packages/authoring/text-metrics.mjs",
                "packages/authoring/schematic-plan.mjs",
                "packages/renderer/dist/index.js", "src/kicad_scene/data/font_metrics.json")
    missing = [name for name in required if not (candidate / name).is_file()]
    node = shutil.which("node")
    return {"status": "discoverable" if node and not missing else "unavailable",
            "node": node, "source_root": str(candidate) if not missing else None,
            "missing_files": missing, "execution": "not_tested",
            "python": {"status": "discoverable", "migration": "partial", "execution": "not_tested",
                       "apis": ["kicad_scene.catalog.Catalog", "kicad_scene.catalog.ReferenceCatalog",
                                "kicad_scene.schematic_plan.SchematicPlan", "kicad_scene.hierarchy_plan.HierarchyPlan",
                                "kicad_scene.board_plan.BoardPlan", "kicad_scene.native_corrections", "kicad_scene.pcb_corrections"],
                       "limits": "Single-sheet and flat hierarchy subset, portable PCB geometry and scoped native corrections; see AUTHORING.md."},
            "legacy_js": {"status": "discoverable" if node and not missing else "unavailable", "node": node},
            "note": "Prefer Python for supported operations. Top-level status describes the legacy JS compatibility runtime; Node remains necessary for unported features."}


def capabilities(commands, repo=None, probe_routing=False, probe_headless=False):
    """Discover installed surfaces without network, builds or native execution by default."""
    native_path = native.discover()
    from .routing import kernel_info
    try:
        # Explicit Python backend avoids compiling or loading a native binary
        # during ordinary discovery. A requested probe may build the cache.
        bounded = kernel_info(prefer="auto" if probe_routing else "python")
    except (ImportError, OSError, RuntimeError) as exc:
        bounded = {"status": "unavailable", "reason": str(exc)}
    from .routing.freerouting import discover as discover_freerouting
    freerouting_path = discover_freerouting()
    freerouting = {"status": "discoverable" if freerouting_path else "unavailable",
                  "path": freerouting_path, "execution": "not_tested",
                  "command": "route", "experimental": False}
    bounded.update(command="route --backend bounded", experimental=True)
    routing = {"status": freerouting["status"], "backend": "freerouting",
               "default_backend": "freerouting", "fallback": None,
               "freerouting": freerouting, "bounded": bounded}
    routing["native_preparation"] = "route --prepare"
    routing["probe"] = "auto" if probe_routing else "python_only"
    routing["native_backend"] = "probed" if probe_routing else "not_probed"
    local_context = find_context()
    from .headless_backend import discover as discover_headless
    return {
        "schema": "kicad-scene-capabilities/1", "version": __version__,
        "commands": sorted(commands),
        "standalone": ["netlist", "electrical-assertions", "pcb-diagnose", "erc", "parity", "constraints", "drc", "fill", "export-native", "package-check", "pair-audit", "group-audit", "placement-optimize"],
        "routing": routing,
        "project_lifecycle": {
            "schema": "kicad-scene-project/1",
            "manifest": "scene-project.json",
            "commands": ["new", "start", "context", "workflow instructions", "memory status", "knowledge search", "init", "generate all", "generate project",
                         "generate render", "generate pdn", "generate preview", "generate delivery"],
            "complete_delivery": {"command": "generate delivery",
                                  "stages": ["project", "verify", "pdn", "render", "preview"],
                                  "requires": ["authored PDN intent", "KiCad 10 CLI", "rasterizer"],
                                  "human_m6_approval": "required"},
        },
        "pdn": {
            "solver": "kicad-scene-dc-mesh/1",
            "backend": "scipy-sparse",
            "intent": "simulation/pdn/intent.json",
            "results": "simulation/pdn/results",
            "commands": ["pdn validate", "pdn solve", "pdn status"],
        },
        "viewer": {
            "command": "viewer",
            "artifact": "<stem>.review.html",
            "offline": True,
            "pdn_stage": True,
        },
        "native_kicad": {"status": "discoverable" if native_path else "unavailable",
                         "path": str(native_path) if native_path else None, "execution": "not_tested"},
        "authoring": _authoring(repo),
        "headless_backend": discover_headless(probe=probe_headless),
        "catalog": {"example": CATALOG, **describe_catalogs()},
        "skills": {"names": skill_names(), "guide_topics": list(TOPICS), "activation": "not_checked"},
        "agent_context": {"status": "available" if local_context else "not_provisioned",
                          "root": str(local_context) if local_context else None,
                          "entry": str(local_context / "START-HERE.md") if local_context else None,
                          "authoring_guide": str(local_context / "AUTHORING.md") if local_context else None},
        "limits": ["Freerouting general routing; bounded routing is experimental",
                   "DC PDN is a conduction model, not an AC, transient, field or thermal solver",
                   "clean supported checks do not establish fabrication or circuit function"],
    }


def _discover(args):
    result = capabilities(args.commands, args.repo, args.probe_routing, args.probe_headless)
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print("kicad-scene " + result["version"])
        print("commands: " + ", ".join(result["commands"]))
        for key in ("routing", "native_kicad", "authoring", "headless_backend"):
            item = result[key]
            print(f"{key}: {item['status']}" + (f" ({item['backend']})" if item.get("backend") else ""))
        print(f"  bounded (experimental): {result['routing']['bounded']['status']}; select --backend bounded")
        print("pdn: " + result["pdn"]["solver"] + " (" + result["pdn"]["backend"] + ")")
        print("viewer: " + result["viewer"]["command"])
        print("catalogs: catalog library search; catalog reference search; catalog status")
        print("guides: " + ", ".join(TOPICS))
        if result["agent_context"]["entry"]:
            print("agent context: " + result["agent_context"]["entry"])
        print("Use kicad-scene guide start and <command> --help; discovery is not design verification.")
    return 0


def _guide(args):
    print(guide(args.topic), end="\n")
    return 0


def _skills(args):
    try:
        if args.action == "list":
            result = {"skills": skill_names(), "activation": "not_checked"}
        else:
            result = export_skills(args.destination)
    except (OSError, ValueError) as exc:
        print(f"skills: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2))
    return 0


def add_parsers(sub):
    for name in ("capabilities", "doctor"):
        command = sub.add_parser(name, help="discover available agent workflows and dependencies")
        command.add_argument("--format", choices=("text", "json"), default="text")
        command.add_argument("--repo", help="explicit developer runtime source override for JavaScript authoring")
        command.add_argument("--probe-routing", action="store_true",
                             help="explicitly load or build the native routing kernel")
        command.add_argument("--probe-headless", action="store_true",
                             help="verify configured pinned worker checkout and KiCad 10 binding import")
        command.set_defaults(func=_discover)
    command = sub.add_parser("guide", help="read one installed agent workflow recipe")
    command.add_argument("topic", nargs="?", choices=TOPICS, default="start")
    command.set_defaults(func=_guide)
    command = sub.add_parser("skills", help="list or export portable agent skills")
    actions = command.add_subparsers(dest="action", required=True)
    actions.add_parser("list", help="list packaged skill names").set_defaults(func=_skills)
    export = actions.add_parser("export", help="copy skills without overwriting different files")
    export.add_argument("--destination", required=True)
    export.set_defaults(func=_skills)
    for name in ("capabilities", "doctor"):
        sub.choices[name].set_defaults(commands=tuple(sub.choices))
