# Agent onboarding

Install from a compatible checkout with `python -m pip install .` or use a
wheel built from that revision. Run:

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
`--repo PATH` checks the compatible JavaScript authoring checkout and Node
path. The Python wheel does not ship the JavaScript authoring runtime;
use the same source revision for that API. `--probe-routing` explicitly
permits native kernel loading or local compilation. Ordinary discovery
does not run KiCad, retrieve a catalog or compile anything. Detected executable
paths are not successful execution checks. Catalog access and client activation
remain untested until exercised.

## Project-level instruction template

`kicad-scene new` generates AGENTS.md from the packaged
[project instruction template](../src/kicad_scene/data/project-agents.md),
including the compatible checkout and project requirements path. It also
creates a CLAUDE.md import for Claude Code. To use your own agent, open the
project directory and follow those instructions.


## Fresh-agent evaluation protocol

A deterministic CI smoke test exercises discovery, guide retrieval, skill
export and installed-wheel operation. This tests availability and consistency,
not model effectiveness. For a held-out evaluation, start a fresh agent with
terminal/file access, the installed wheel, compatible source checkout, pinned
catalog and the project instruction above. Do not supply manual command hints.
Give a small real task, e.g. review and fix a schematic defect or compose
and route a specified low-complexity design. Pin model and settings, inputs
and constraints. Independently verify final artifacts and record completion,
actual model tokens (if exposed), estimated tool-output tokens separately,
tool calls, wall time, manual interventions, unsupported results and native
acceptance. Repeat with a task not copied from the examples. Record failures
without changing acceptance criteria. No live-agent benchmark is claimed
until it has been run; real hardware function and fabrication are separate.
