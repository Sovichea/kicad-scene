# Installation and first project

[Documentation index](README.md)

For native generation and existing source projects, see the [KiCad Scene project lifecycle](SCENE-PROJECTS.md)
(`kicad-scene init` and `kicad-scene generate`).

## 1. Install

Install Git, Python 3.10–3.13 and Node.js 22. Install the published Python
package; no framework checkout is needed. A virtual environment is recommended (`python -m venv .venv`,
then `source .venv/bin/activate` on Linux/macOS or `.\.venv\Scripts\Activate.ps1`
in PowerShell).

```sh
python -m pip install kicad-scene
kicad-scene setup
```

The terminal checkbox menu lists engineering capabilities, not individual tools.
Electrical analysis and PCB routing are selected initially. Enter a capability
number (or several separated by spaces) to toggle it, Enter to install, or `q`
to cancel. Optional capabilities are unchecked. Deselecting a required capability
requires confirmation and gives a limited setup. Shared dependencies are installed
only once and existing working tools are highlighted as `[installed]` and
reused. DC PDN analysis is marked `[embedded]` and needs no separate installation.
Tools which require vendor
installation report that explicitly. For the capability-to-tool mapping,
automated or offline setup and supported platforms, see [toolchain](TOOLCHAIN.md).

## Create and start a project

Install and authenticate an agent client separately (Codex, Claude Code or
OpenCode), then:

```sh
kicad-scene new my-board --start
```

This creates a fresh Git repository on `main` and starts an installed coding agent
there. Git 2.28 or newer must be on PATH. No initial commit, remote or push is
created automatically. If multiple supported agents are present, select one, or use
`--agent codex`, `--agent claude` or `--agent opencode` explicitly. The command
does not install agents or send a design prompt automatically. Enter your
requirements in the agent; its first task is to establish and review the
engineering requirements, not to generate an unapproved PCB.

The workspace contains `AGENTS.md` (engineering and milestone instructions),
`CLAUDE.md` (imports those instructions), `requirements.md`, `.kicad-scene.json`
(portable workspace identity/configuration), `.gitignore`, and `source/`, `simulation/`, `docs/` and
`outputs/` directories, plus the managed `.kicad-scene/` reference kit
(skills, docs, demos and local JavaScript authoring runtime). No circuit,
fabricated design or approval is invented.
The generated `.gitignore` excludes the managed reference kit, reproducible
`outputs/`, build artifacts, KiCad session state and backups, local dependencies
and secrets. Native `.kicad_pro`, `.kicad_sch`, `.kicad_pcb`, `.kicad_dru`,
local libraries, authoring scripts, simulation intents and reviewed evidence in
`docs/` remain trackable. Copy milestone evidence that must survive a clone into
`docs/` rather than relying on ignored output files. Empty source, simulation
and documentation directories contain `.gitkeep` placeholders.

For a workspace created by an older version, `kicad-scene context --refresh`
adds the managed ignore rules while preserving existing custom rules. It does
not initialize or change an existing repository. If the workspace is not yet a
Git repository, run `git init -b main` in its root after checking that it is
not already part of another repository.

The target path must not already exist. To create without starting, omit
`--start`. To resume:

```sh
kicad-scene start my-board
# or from inside the project directory
kicad-scene start
```

For another agent, open the directory manually and follow `AGENTS.md`.
It instructs the agent to run `kicad-scene workflow instructions` and retrieve
only the current stage and relevant decisions. The full guide remains in the
kit; no external checkout permission is needed for ordinary design. See
[engineering memory and optional OpenViking](AGENT-MEMORY.md). Existing workspaces can
run `kicad-scene context` (or `start`, which provisions missing context).
After updating the installation, use `kicad-scene context --refresh` to refresh
an existing verified reference kit without modifying design files.
The project-local [catalog guide](agent-context/CATALOGS.md) explains component
and real-board lookup, pinned public defaults, cached data and offline sources.
The installed distribution supplies all public runtime resources, including the installer,
so neither setup nor kit provisioning needs a checkout. `--repo PATH` remains an
explicit developer override. Refresh removes obsolete checkout references from
existing workspace metadata without changing design files. A custom tool installation root is
selected via `KICAD_SCENE_TOOLCHAIN_ROOT`. The kit is excluded from new
project Git history; reprovision it from the matching tool revision when
restoring a project.

## Existing designs and advanced commands

See the [user guide](USER-GUIDE.md) for native project review, demo builds,
verification, PDN, routing and viewer commands. See [agent onboarding](AGENT-ONBOARDING.md)
for portable skills and other clients.

For a worked example, copy the complete `.kicad-scene/` kit to a separate writable directory (the demos use relative imports into its `packages/` directory). From that copy, run `kicad-scene generate all demo/sensor-filter` with an accessible catalog and fabrication dataset. Do not change the managed kit itself. See [the project lifecycle](SCENE-PROJECTS.md) for `init`, `generate`, native builders and optional `--full` / `--pdn` stages.
