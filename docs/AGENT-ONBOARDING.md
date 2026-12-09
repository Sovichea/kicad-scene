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

Copy into your own project's AGENTS.md (adapt requirements to that project):

```md
Use kicad-scene for supported standalone design and verification.
Run kicad-scene capabilities --format json and kicad-scene guide start.
Load only the applicable workflow and engineering specialist.
The agent is the responsible engineer; the human is the project manager.
The manager provides general specifications, constraints and priorities.
At the start, consolidate questions about material missing or contradictory
requirements. Once clarified, work independently within scope. Choose and
replace components, select circuits and values, establish reasonable
engineering assumptions, and document significant decisions. Do not ask the
manager to supervise routine design, verification or correction work.
Only reopen clarification for genuine material requirement conflicts,
out-of-scope decisions, unresolved safety-critical unknowns or unavoidable
external blockers. Preserve required mechanical-anchor and milestone approvals.
Prefer applicable manufacturer reference circuits, recommended values and
established best practices. Use proportional engineering verification:
calculate critical values and margins when not adequately justified by
references; simulate only to resolve meaningful uncertainty or meet an explicit
requirement. Avoid overengineering, needless component changes and redundant
validation. Distinguish design verification from later hardware qualification.
Follow project-specific constraints and the mandatory checklist; do not add
unnecessary acceptance gates or waive actual mandatory checks.
Use exact catalog parts, recorded engineering requirements and selected
manufacturing constraints. During G0, follow references/pcb-baseline.md:
propose and obtain consolidated approval of minimum/preferred passive
packages, assembly sides, signal widths/clearances, via geometry/types,
layer count/roles, physical stackup and fabrication assumptions before
committing packages or layout constraints. Reuse applicable approved records;
never treat tool defaults or manufacturer minima as approved design targets.
Obtain explicit approval of material changes with recommended alternatives. Preserve original files and review candidates
before accepting. Check ERC, physical connectivity, parity, DRC and current
zone fills as appropriate. Never weaken rules or hide incomplete checks.
Use optional native KiCad only as a separate interoperability gate.
For PCB routing, inspect the initial board using `route --audit --audit-review`.
Use `route --checkpoint` for one branch or atomic group; inspect the actual
copper delta, remaining ratsnest and review SVG before revising or selecting
the next connection. Use a bounded invocation timeout where supported and
retain every accepted checkpoint. Whole-board runs are explicit batch tasks.
Use the installed kicad-scene references/checklist.md as the mandatory
stage-transition protocol. Own the internal design, review and correction loop.
Complete each authorized milestone independently, then present the integrated
checked candidate and stop for explicit human approval of the exact electrical
design, completed schematic, placement and final delivery revisions.
After explicit placement approval, complete critical and general routing,
internal M4/M5 checks and native delivery preparation autonomously. Do not
pause for routine routing-stage reports or human approval; preserve internal
checkpoint evidence and commit/push where required. Present the complete
routed board and final review package together. Escalate material placement
or requirement changes and unresolved blockers. The agent accepts checked
blocks/branches and M4/M5 internal gates, not human approval gates. Do not proceed with failed or pending checks due
at the current gate; later qualification is recorded separately. M1 is
electrical-intent review, not product qualification. Use datasheets,
reference designs and calculations first; simulation blocks M1 only when
needed to resolve a material design uncertainty or explicitly required
at M1. Present blocked reviews promptly after bounded correction attempts;
general permission to continue is not milestone approval.
Compose compact schematic blocks from real pin geometry: align pins,
prefer direct local wiring and move parts instead of adding avoidable long
wires. Use descriptive block titles and useful native engineering notes;
follow the schematic readability reference and Custom OBD2 dongle examples. Render,
inspect and correct each block using G2a before advancing. Before routing,
produce and inspect an SVG placement plan containing every exact physical
footprint, pad geometry and courtyard, with layer-specific escape, via-drop
and routing corridor overlays and bottleneck capacity checks. Revise
placement before M3; a clean collision audit alone is insufficient.
After M2 approval and before committing mechanical geometry, assess board
feasibility using exact courtyards, usable outline and routing demand.
If the outline is unconstrained, propose adequate routing headroom, not
minimum board area. If constrained, respect the supplied outline and
compare credible solutions (e.g. two-sided assembly, more layers or
fabricator-supported blind vias) with geometry, tradeoffs and a recommended
option for approval. Do not present a naked blocker or ask the human to
design the solution; do not silently change requirements or processes.
If routing exposes a placement bottleneck, correct minor refinements within
delegated constraints and recheck affected geometry. For a material change,
propose a revised plan and reopen affected approvals rather than retrying
unchanged geometry. Follow the design guide's stage gates
and record concrete review observations and decisions. Do not substitute
per-pin labels, grid packing or batch routing for engineering design.
Consult the engineering knowledge index at kicad-engineering/references/knowledge/index.md before design investigations. Reuse only applicable evidence, recalculate where needed, and record new reusable findings, sources, calculations, failures and limitations even if blocked. Keep the knowledge index current.
Report artifacts, actual verification results and remaining engineering checks.
```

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
