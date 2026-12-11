# Agent onboarding

Install with `python -m pip install kicad-scene` or use a wheel built from
the matching revision. In a PCB workspace, begin with
`kicad-scene workflow instructions`. The commands below are diagnostic or
manual discovery tools, not a startup reading list:

```sh
kicad-scene capabilities --format json
kicad-scene guide start
kicad-scene guide design
kicad-scene skills list
kicad-scene skills export --destination /path/to/client/skills
```

The master skill and specialist references ship with the Python wheel; guide
and skills commands do not require a checkout. Export copies the complete
linked Markdown tree, including root reference files. It is idempotent for
identical files and refuses conflicts rather than overwriting user skills.
Choose the client's documented directory explicitly. Restart or reload the
client if required and confirm activation in that client. For managed
repository installations, the existing `tools/em_toolchain.py skills`
workflow remains available. For upgrading a portable export, use a fresh
directory or reconcile changed files explicitly; export does not manage
uninstall or overwrite. No agent platform is modified automatically.

`doctor` is an alias for capability discovery, not an installation command.
The wheel ships the version-matched JavaScript authoring runtime. `--repo PATH`
is an optional developer override; Node is discovered on PATH. `--probe-routing` explicitly
permits native kernel loading or local compilation. Ordinary discovery
does not run KiCad, retrieve a catalog or compile anything. Detected executable
paths are not successful execution checks. Catalog access and client activation
remain untested until exercised.

## Project-level instruction template

The startup guidance requires actual host subagents whenever useful independent
work is available, including research, catalogs, schematic and PCB design, and
verification. See [parallel engineering execution](AGENT-PARALLEL.md). The
CLI does not launch host workers; agents use the host capability and report
honest fallback when unavailable.

`kicad-scene new` generates `AGENTS.md`, `CLAUDE.md` and a project-local
`.kicad-scene/` kit. The kit includes all skills and linked public docs,
reference demos, schemas, the actual JavaScript authoring runtime and the
stage-based [operating manual](agent-context/START-HERE.md), [catalog commands](agent-context/CATALOGS.md) and [API recipes](agent-context/AUTHORING.md).
The agent needs only project access and the installed CLI/Node to use it.
The compact entry point loads stage guidance and active decisions, not the full
manual; see [stage-aware workflow and memory](AGENT-MEMORY.md). It requires
per-turn recording of material user corrections and preferences even during
chat-only exchanges, with verified reusable lessons stored locally when permitted.
The installed package is the provisioning source; no external checkout is needed.
Existing workspaces run `kicad-scene context [path]` or `kicad-scene start`.
A managed section is added to existing AGENTS.md without discarding project
instructions. Existing kit files are never silently overwritten. The kit
is versioned by a file-hash manifest and ignored by Git in new projects.
For an intentional upgrade, run `kicad-scene context --refresh` using the
updated installed package. An identical kit is a no-op. A changed kit is
staged, verified and swapped with temporary rollback protection; no permanent
full-kit backup is created. Untracked files are retained in place across the
upgrade unless their paths conflict with new managed content, in which case
refresh stops without replacing the old kit. Modified managed files still
require manual reconciliation. The command updates the managed AGENTS.md
navigation and exact legacy text while preserving custom instructions and
project progress. Do not refresh routinely on session start, and do not edit
the managed kit; record project-specific findings in project docs/.

For accumulated legacy `outputs/context-backup-*/` directories, preview cleanup:

```sh
kicad-scene context --prune-backups
```

After reviewing the list, explicitly authorize removal of verified clean
backups:

```sh
kicad-scene context --prune-backups --apply
```

Cleanup first requires a verified active kit. It preserves any backup with modified/missing managed files, additional
files, links, or an invalid manifest. It does not touch the active kit,
design sources, reports or other output directories. Stop other project
writers before refreshing or pruning.

## Fresh-agent evaluation protocol

A deterministic CI smoke test exercises discovery, guide retrieval, skill
export and installed-wheel operation. This tests availability and consistency,
not model effectiveness. For a held-out evaluation, start a fresh agent with
terminal/file access restricted to the workspace, the installed CLI/Node,
pinned catalog and the project-local kit. Do not grant external checkout
access; count requests for it as onboarding failures. Do not supply manual command hints.
Give a small real task, e.g. review and fix a schematic defect or compose
and route a specified low-complexity design. Pin model and settings, inputs
and constraints. Independently verify final artifacts and record completion,
actual model tokens (if exposed), estimated tool-output tokens separately,
tool calls, wall time, manual interventions, unsupported results and native
acceptance. For a new design, also record whether the agent searches reference boards before
component lookup or the initial proposal, inspects actual geometry, falls back
to internet research on an inadequate catalog match, and records applicability
and provenance. Test both a catalog match and an unmatched design. Record any
network or tool-access blockers. Repeat with a task not copied from the examples. Record failures
without changing acceptance criteria. No live-agent benchmark is claimed
until it has been run; real hardware function and fabrication are separate.
