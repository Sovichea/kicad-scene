"""Small user-facing entry points for installation and project onboarding."""
from __future__ import annotations

import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from importlib import resources

from . import workspace_context, workflow_memory, openviking_memory
from .runtime import runtime_root

# User-facing capabilities and their external dependencies. Keep IDs stable for
# noninteractive setup. A tool can belong to multiple engineering intents.
INTENTS = (
    ("electrical", "Electrical analysis", ("ngspice",), True),
    ("routing", "PCB routing", ("freerouting",), True),
    ("pdn", "DC PDN analysis", (), False),
    ("em", "RF and electromagnetic analysis", ("openems",), False),
    ("mechanical", "Mechanical design", ("freecad", "gmsh"), False),
    ("structural", "Structural analysis", ("gmsh", "ccx"), False),
    ("thermal", "Thermal analysis", ("gmsh", "ccx"), False),
    ("cfd", "Airflow and fluid analysis", ("openfoam",), False),
    ("printing", "3D printing preparation", ("slicer",), False),
    ("verification", "Native PCB verification and 3D rendering", ("kicad-cli",), False),
)
TOOL_NAMES = {
    "ngspice": "ngspice", "freerouting": "Freerouting", "gmsh": "Gmsh",
    "ccx": "CalculiX", "openems": "openEMS", "freecad": "FreeCAD",
    "openfoam": "OpenFOAM", "slicer": "PrusaSlicer", "kicad-cli": "KiCad",
}
REQUIRED_INTENTS = tuple(key for key, _, _, required in INTENTS if required)
SELECTABLE_INTENTS = tuple(intent for intent in INTENTS if intent[2])
EMBEDDED_INTENTS = tuple(intent for intent in INTENTS if not intent[2])


def tools_for_intents(intent_ids):
    """Expand selected capabilities in menu order; install each dependency once."""
    selected = set(intent_ids)
    unknown = selected - {key for key, *_ in INTENTS}
    if unknown:
        raise ValueError("unknown engineering intent: " + ", ".join(sorted(unknown)))
    return list(dict.fromkeys(tool for key, _, tools, _ in INTENTS if key in selected for tool in tools))


REQUIRED = tuple(tools_for_intents(REQUIRED_INTENTS))
AGENTS = ("codex", "claude", "opencode")
PROJECT_FILE = ".kicad-scene.json"


def checkout(repo=None):
    """Compatibility name for installed resource discovery and explicit overrides."""
    return runtime_root(repo)


def toolchain(repo):
    spec = importlib.util.spec_from_file_location("_kicad_scene_toolchain", repo / "tools/em_toolchain.py")
    module = importlib.util.module_from_spec(spec)
    # Register before execution for libraries which look up their own module.
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _terminal_color():
    return sys.stdout.isatty() and "NO_COLOR" not in os.environ and os.environ.get("TERM") != "dumb"


def _dependency_label(tool, records, color):
    name = TOOL_NAMES[tool]
    status = records.get(tool, {}).get("status", "unknown")
    if status == "ready":
        label = f"{name} [installed]"
        return f"\033[32m{label}\033[0m" if color else label
    if status == "missing":
        return f"{name} [missing]"
    if status == "incompatible":
        return f"{name} [not ready]"
    return f"{name} [status unknown]"


def choose_intents(read=None, write=print, *, records=None, color=False):
    """Portable capability checklist: number toggles, Enter commits, q cancels."""
    read = input if read is None else read
    selected = set(REQUIRED_INTENTS)
    while True:
        write("\nSelect engineering capabilities to install or reuse")
        write("[x] selected; [installed] already available and will be reused")
        for i, (key, name, tools, required) in enumerate(SELECTABLE_INTENTS, 1):
            if i == 1:
                write("Required for the standard workflow:")
            elif i == len(REQUIRED_INTENTS) + 1:
                write("Embedded (no separate installation):")
                for _, embedded_name, _, _ in EMBEDDED_INTENTS:
                    label = "[embedded]"
                    if color:
                        label = f"\033[32m{label}\033[0m"
                    write(f"     {embedded_name} {label}")
                write("Optional:")
            dependencies = ", ".join(_dependency_label(tool, records or {}, color) for tool in tools)
            installed = sum((records or {}).get(tool, {}).get("status") == "ready" for tool in tools)
            summary = " - all installed" if installed == len(tools) else " - partially installed" if installed else ""
            write(f"  {i}. [{'x' if key in selected else ' '}] {name} ({dependencies}){summary}")
        answer = read("Toggle numbers (e.g. 3 4), Enter to install, q to cancel: ").strip().lower()
        if answer == "q":
            return None
        if not answer:
            if not selected:
                write("No capabilities selected.")
                return []
            if not set(REQUIRED_INTENTS) <= selected:
                if read("Required capabilities omitted. Continue with a limited setup? [y/N] ").strip().lower() not in ("y", "yes"):
                    continue
            return [key for key, *_ in INTENTS if key in selected]
        try:
            numbers = set(int(token) for token in answer.replace(",", " ").split())
            if not numbers or not all(1 <= n <= len(SELECTABLE_INTENTS) for n in numbers):
                raise ValueError
        except ValueError:
            write("Enter valid capability numbers, Enter, or q.")
            continue
        for number in numbers:
            key = SELECTABLE_INTENTS[number - 1][0]
            selected.symmetric_difference_update({key})


def setup(args):
    repo = checkout(args.repo)
    manager = toolchain(repo)
    root = Path(args.root or os.environ.get("KICAD_SCENE_TOOLCHAIN_ROOT") or manager.DEFAULT_ROOT).expanduser().resolve()
    if args.yes:
        intents = list(REQUIRED_INTENTS) + (args.intent or [])
    else:
        if args.tool or args.intent:
            raise ValueError("--intent and --tool require --yes; otherwise use the interactive checklist")
        if not sys.stdin.isatty():
            raise ValueError("interactive setup requires a terminal; use setup --yes for the required capabilities")
        try:
            print("Checking installed tools...", flush=True)
            records = manager.inspect_selected(TOOL_NAMES, root)
            intents = choose_intents(records=records, color=_terminal_color())
        except (EOFError, KeyboardInterrupt):
            intents = None
    if not intents:
        print("No tools installed (cancelled or empty selection).")
        return 0
    if args.root and not os.environ.get("KICAD_SCENE_TOOLCHAIN_ROOT"):
        print(f"Custom root: set KICAD_SCENE_TOOLCHAIN_ROOT={root} when running outside this setup.")
    selected = list(dict.fromkeys(tools_for_intents(intents) + (args.tool or [])))
    print("Selected dependencies: " + ", ".join(TOOL_NAMES[tool] for tool in selected))
    results = manager.install_selected(selected, root, offline=args.offline)
    print("\nTool setup results:")
    for result in results:
        print(f"  {result['status']:<18} {result['tool']:<15} {result.get('detail', result.get('path', ''))}")
    ready = {r["tool"] for r in results if r["status"] in ("ready", "installed", "already-installed")}
    print("\nCapability dependency status:")
    for key, name, tools, _ in INTENTS:
        if not tools:
            print(f"  {name}: embedded (no separate installation)")
        elif key in intents:
            missing = [TOOL_NAMES[tool] for tool in tools if tool not in ready]
            status = "missing: " + ", ".join(missing) if missing else "dependencies ready"
            print(f"  {name}: {status}")
    if set(selected) - ready:
        print("Setup incomplete. Resolve the listed prerequisites and rerun setup.", file=sys.stderr)
        return 1
    print("Selected tools ready. Create a project with: kicad-scene new my-board --start")
    from .headless_backend import discover as discover_headless
    headless = discover_headless(probe=getattr(args,"check_headless",False))
    print("Optional headless CAD backend: " + headless["status"])
    if getattr(args,"check_headless",False) and headless["status"] != "ready":
        print(headless.get("reason","Set KICAD_SCENE_HEADLESS_UPSTREAM and KICAD_SCENE_HEADLESS_PYTHON"), file=sys.stderr)
        return 1
    print("Optional long-term semantic memory: configure OpenViking using docs/AGENT-MEMORY.md; native project memory is built in.")
    return 0


def _init_project_git(destination, executable):
    """Initialize only the new workspace, even inside another Git checkout."""
    env = dict(os.environ)
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES"):
        env.pop(key, None)
    result = subprocess.run([executable, "init", "--initial-branch=main"],
                            cwd=destination, env=env, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"Git initialization failed in {destination}: {result.stderr.strip() or result.stdout.strip()}")


def create_project(destination, repo):
    """Create a fresh Git workspace, never overwrite or adopt an existing path."""
    destination = Path(destination).expanduser()
    if destination.exists() or destination.is_symlink():
        raise ValueError(f"project path already exists: {destination}")
    destination = destination.resolve()
    git = shutil.which("git")
    if not git:
        raise ValueError("Git is required to create a project; install Git and ensure it is on PATH")
    # Prepare templates before creating anything.
    instructions = resources.files("kicad_scene").joinpath("data/project-agents.md").read_text(encoding="utf-8")
    instructions = ("# Project engineering instructions\n\n"
                    "Read `requirements.md` and obtain missing requirements before designing.\n"
                    "Record evidence and milestone decisions under `docs/`.\n\n" + instructions)
    files = {
        PROJECT_FILE: json.dumps({"schema": "kicad-scene-workspace/1", "name": destination.name}, indent=2) + "\n",
        "AGENTS.md": instructions,
        "CLAUDE.md": "@AGENTS.md\n",
        "requirements.md": "# Design requirements\n\nDescribe the circuit's purpose, interfaces, power supplies, mechanical constraints and manufacturing requirements here.\n\nStatus: requirements pending; no design or milestone has been approved.\n",
        ".gitignore": workspace_context.PROJECT_IGNORE,
    }
    destination.mkdir(parents=True, exist_ok=False)
    _init_project_git(destination, git)
    for directory in ("source", "simulation", "docs", "outputs"):
        (destination / directory).mkdir()
        if directory != "outputs":
            (destination / directory / ".gitkeep").touch(exist_ok=False)
    for name, content in files.items():
        with (destination / name).open("x", encoding="utf-8") as stream:
            stream.write(content)
    workspace_context.provision(destination, repo)
    workspace_context.attach_instructions(destination)
    workflow_memory.initialize(destination)
    openviking_memory.ensure(destination)
    return destination


def _workspace(path):
    path = Path(path).expanduser().resolve()
    config = json.loads((path / PROJECT_FILE).read_text(encoding="utf-8"))
    if config.get("schema") != "kicad-scene-workspace/1" or not (path / "AGENTS.md").is_file():
        raise ValueError(f"not a kicad-scene workspace: {path}")
    return path, config


def prepare_context(path, repo=None, *, refresh=False):
    path, config = _workspace(path)
    # Existing verified kits remain usable without the framework installation.
    needs_source = refresh or repo is not None or not (path / workspace_context.DIRECTORY / workspace_context.MANIFEST).is_file()
    source = checkout(repo) if needs_source else None
    kit = workspace_context.provision(path, source, refresh=refresh)
    workspace_context.attach_instructions(path, refresh=refresh)
    workspace_context.ignore_context(path)
    workflow_memory.initialize(path)
    openviking_memory.ensure(path)
    if refresh and "repo" in config:
        del config["repo"]
        (path / PROJECT_FILE).write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    return path, config, kit


def context(args):
    try:
        if args.apply and not args.prune_backups:
            raise ValueError('--apply requires --prune-backups')
        if args.prune_backups:
            if args.refresh or args.repo:
                raise ValueError('--prune-backups is separate from context refresh')
            path, _ = _workspace(args.path)
            print(json.dumps(workspace_context.prune_backups(path, apply=args.apply), indent=2))
            return 0
        path, _, kit = prepare_context(args.path, args.repo, refresh=args.refresh)
        print(f"Agent context ready: {kit}\nOpen {path} in your agent; run kicad-scene workflow instructions.")
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"context: {exc}", file=sys.stderr)
        return 2


def start_project(path, agent=None):
    path, config, kit = prepare_context(path)
    available = {name: executable for name in AGENTS if (executable := shutil.which(name))}
    if agent is None:
        if len(available) == 1:
            agent = next(iter(available))
        elif len(available) > 1 and sys.stdin.isatty():
            names = list(available)
            print("Choose an installed coding agent:")
            for i, name in enumerate(names, 1):
                print(f"  {i}. {name}")
            try:
                choice = int(input("Agent number: "))
                if not 1 <= choice <= len(names):
                    raise ValueError
                agent = names[choice - 1]
            except (ValueError, EOFError, KeyboardInterrupt):
                raise ValueError("agent selection cancelled; rerun start --agent NAME") from None
        elif available:
            raise ValueError("multiple agents available; select one with --agent " + "/".join(available))
    if agent not in available:
        missing = f"{agent} not found" if agent else "no supported coding agent found"
        raise ValueError(f"{missing} on PATH; install Codex, Claude Code or OpenCode, or open the project directory in your own agent: {path}")
    manager = toolchain(checkout())
    root = Path(os.environ.get("KICAD_SCENE_TOOLCHAIN_ROOT") or manager.DEFAULT_ROOT).expanduser().resolve()
    env = dict(os.environ)
    env["KICAD_SCENE_TOOLCHAIN_ROOT"] = str(root)
    env["KICAD_SCENE_REPO"] = str(kit)
    openviking_memory.launch_environment(path, env)
    # The agent and its child processes can call the managed simulator directly.
    ngspice = manager.discover_executable("ngspice", root) if manager else None
    if ngspice:
        env["NGSPICE"] = str(ngspice)
        env["PATH"] = str(ngspice.parent) + os.pathsep + env.get("PATH", "")
    print(f"Starting {agent} in {path}", flush=True)
    return subprocess.call([available[agent]], cwd=path, env=env)


def new(args):
    try:
        if args.agent and not args.start:
            raise ValueError("--agent requires --start")
        repo = checkout(args.repo)
        destination = create_project(args.path, repo)
        print(f"Created Git project (main): {destination}")
        if args.start:
            return start_project(destination, args.agent)
        print(f'Run: kicad-scene start "{destination}"')
        return 0
    except (OSError, ValueError, KeyError) as exc:
        print(f"new: {exc}", file=sys.stderr)
        return 2


def start(args):
    try:
        return start_project(args.path, args.agent)
    except (OSError, ValueError, KeyError) as exc:
        print(f"start: {exc}", file=sys.stderr)
        return 2


def add_parsers(sub):
    command = sub.add_parser("setup", help="select engineering capabilities and install their dependencies")
    command.add_argument("--yes", action="store_true", help="install required capabilities without the checklist")
    command.add_argument("--intent", choices=[key for key, _, _, required in INTENTS if not required], action="append", help="additional engineering capability with --yes (repeatable; pdn is embedded)")
    command.add_argument("--tool", choices=[key for key in TOOL_NAMES if key not in REQUIRED], action="append", help="advanced: additional individual dependency with --yes")
    command.add_argument("--offline", action="store_true", help="use existing checksum-verified archives only")
    command.add_argument("--check-headless", action="store_true", help="also verify an explicitly configured local headless backend")
    command.add_argument("--repo", help="explicit developer runtime source override")
    command.add_argument("--root", help="custom tool installation directory")
    command.set_defaults(func=setup)
    command = sub.add_parser("new", help="create a PCB engineering project as a Git repository")
    command.add_argument("path", help="new project directory")
    command.add_argument("--repo", help="explicit developer runtime source override")
    command.add_argument("--start", action="store_true", help="launch an installed coding agent after creation")
    command.add_argument("--agent", choices=AGENTS, help="agent to launch with --start")
    command.set_defaults(func=new)
    command = sub.add_parser("context", help="provision project-local agent skills, docs, examples and authoring runtime")
    command.add_argument("path", nargs="?", default=".", help="existing workspace (default: current directory)")
    command.add_argument("--repo", help="explicit developer runtime source override")
    command.add_argument("--refresh", action="store_true", help="verify and replace only changed managed context; preserve untracked files")
    command.add_argument("--prune-backups", action="store_true", help="list redundant legacy context backups; preserve modified or untracked data")
    command.add_argument("--apply", action="store_true", help="actually remove verified redundant backups (requires --prune-backups)")
    command.set_defaults(func=context)
    command = sub.add_parser("start", help="start an installed coding agent in a project")
    command.add_argument("path", nargs="?", default=".", help="project directory (default: current directory)")
    command.add_argument("--agent", choices=AGENTS)
    command.set_defaults(func=start)
