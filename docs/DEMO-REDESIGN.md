# Demo redesign and acceptance workflow

This is the implementation brief for redesigning the retained sensor-filter,
buck-converter, compact-radio and uno-compatible demos using the production
authoring and incremental checkpoint workflow. A demo is an example of good
engineering and reproducible native delivery, not an autorouter stress test.
The previous exported board is comparison evidence, not a routing or
placement solution to preserve automatically. Do not change the intended
function, interface, approved mechanical requirements or manufacturing
selection merely to clear a checker.

## Starting point

Work on a dedicated demo branch based on the validated demo infrastructure
and the consolidated incremental routing implementation (PR #10, including
PR #9). Integrate the relevant branch revisions with their owners before
editing; do not overwrite concurrent work. Use a compatible source checkout,
Python CLI, Node authoring APIs, pinned component catalog and actual native
KiCad and render tooling for final delivery. Discover capabilities and read
AGENTS.md, the design and routing guides and the relevant engineering
specialists. Record baseline revision, tool versions, catalog identity and
selected manufacturing profile/physical stackup.

Complete one demo at a time in the order sensor-filter, buck-converter,
compact-radio, uno-compatible, unless the maintainer specifies otherwise.
Start with the smallest demo to demonstrate the entire workflow. Do not
advance to the next demo merely because the first one exports; review its
electrical design, schematic, placement, routing and native package first.

## Required work for each demo

Follow the mandatory [engineering execution checklist](../skills/kicad-scene/references/checklist.md).
Stop for explicit human approval of electrical intent, complete schematic,
complete placement and final delivery. After placement approval, execute
critical and general routing autonomously, accepting M4 and M5 internally
with recorded evidence. Do not pause for routine routing-stage approvals.
Escalate major placement/requirement changes or genuine blockers. Present
the complete routed board and final delivery together. Prior technical
passes are not retroactive human acceptance. Do not publish before final
approval.

### 1. Circuit and schematic

Read the existing demo's README, circuit intent, generator, exact component
definitions and authoritative device/design documentation. Identify what
the circuit is supposed to do and calculate/verify the critical values,
pin maps, operating limits and protection. Record the requirements and
open assumptions. Do not blindly reuse the existing circuit when it is
incorrect, but preserve its intended function and approved interfaces.

Recompose any unacceptable schematic using the existing authoring API.
Draw each functional circuit as a readable circuit, not individual
symbols surrounded by net labels. Use meaningful local wires and power
symbols; labels/hierarchical ports are appropriate at functional boundaries.
Render every sheet and inspect at useful zoom. Fix overlap, orientation,
spacing, wire/field collisions, ambiguous junctions and poor hierarchy.
Run strict ERC and compare serialized netlist against approved intent
before starting layout.

### 2. Mechanical and engineering placement

Retain existing explicitly approved connector and mounting-hole poses,
board outline, alignment datums and keepouts. If the old demo has only
agent-proposed poses, present a dimensioned proposal and obtain approval
before promoting placement; do not treat a fixed flag or historic board as
approval. Request missing mechanical decisions together rather than making
unauthorized changes.

Use actual pin locations, not footprint centers, to place and orient
functional groups. Plan stackup, dedicated reference planes and critical
nets first. Record electrical width/via/layer/length and return-path
requirements with sources or calculations; manufacturer minima are not
electrical targets. Inspect unrouted views and local placement close-ups.
Reject arbitrary grid packing. Use the applicable specialists:

- Sensor: connector interface, filter topology, analog return and input/output
  separation, component placement following the actual signal path.
- Buck: input bypass, switching hot loop, switch node, inductor/output
  filtering, feedback/Kelvin routing, ground/reference and thermal copper.
  Start from the exact manufacturer/package reference layout; show the
  comparison and justify deviations.
- Radio: MCU power/decoupling, crystals, RF matching/balun/antenna launch,
  stackup-derived RF geometry, return paths and ground continuity.
- Uno: use official Arduino UNO through-hole Rev3e (A000066) board outline,
  mounting holes, connector positions/pin order and functional component
  layout as the approved mechanical baseline. The extracted reference in
  `demo/uno-compatible/source/reference/` supersedes the oversized historical
  proposal. Account for footprint and circuit differences; create all
  copper independently. Review power, protection, MCU decoupling, clock,
  USB differential pair and return paths.

These are review prompts, not blanket claims about the existing circuits.
Verify applicability from each demo's actual design.

### 3. Incremental routing using PR #10

Use an immutable placement baseline, resolved constraints and a persistent
per-net policy. Run an initial audit/review:

```sh
kicad-scene route current.json --audit --audit-review -o current-audit.json
kicad-scene route current.json --backend bounded --checkpoint --intent next-branch.json \
  --manufacturer jlcpcb --profile <actual-profile> --stackup <actual-stackup> \
  -o candidate-001.json --report candidate-001-report.json --format json
```

The angle-bracket values are placeholders; substitute the actual selected
profile and stackup, and use the exact current input digest and real
terminal IDs in the intent. Follow ROUTING.md for the supported
branch, two-terminal rebuild and group schemas.

Choose one branch or atomic group at a time. Route critical structures
first; explicitly inspect the actual layer-separated review SVG and
report, new copper, vias, remaining ratsnest, local escapes and reference
paths. Explain why the candidate is electrically and geometrically
reasonable, then promote it or revise from the same parent. Only after
promotion choose the next branch. If a route is bad or blocked, try a
bounded number of justified alternatives; revisit authorized local
placement instead of relaxing rules. Do not automate decision-making into
a loop over all nets. Do not route paired signals independently, use
`--no-verify`, `--allow-partial` or `--fill` during checkpoints, or use
external autorouting as a substitute. PR #9 lookahead remains opt-in for
authorized batch experiments; it is not a checkpoint scheduler.

An intentionally authored critical power polygon or other direct geometry
must be independently audited as a scoped change with electrical rationale;
it is not a bypass for the checkpoint workflow. Prefer intentionally shaped,
nonuniform power polygons with explicit necks and expansions; inspect actual
current paths, including pad escapes and via banks, and record required
PDN/thermal qualification. Do not replace this review with a broad supply
pour. Final plane fill is after routing closure. Retain accepted parent/candidate
geometry and review evidence, and record rejected alternatives and why. Never fabricate a
checkpoint history from an already batch-routed board.

### 4. Reproducible implementation

Update the demo's existing compose/generate source, not only native export
files. Preserve a reproducible reviewed placement and route implementation.
If the existing shared builder automatically invokes a whole-board planner,
adapt that shared builder to consume the exact reviewed final geometry or
replay a fixed, previously reviewed sequence with digest/constraint checks.
Replay is reproduction, not unattended design; do not select new routes
during replay. Use the existing exporter and current actual interfaces;
do not assume new command flags exist. Keep reviewed working evidence
outside the published package unless deliberately included as verification
evidence. A fresh regeneration must reproduce the accepted design geometry
and pass verification; if serialization is nondeterministic, compare
canonical geometry/netlist and bind generated reports to the exact native
files instead of claiming byte-identical regeneration.

### 5. Native export and independent acceptance

Use the shared demo builder/exporter from the demo infrastructure, not
manual file copying. In a checkout that provides its publish interface,
the intended final command is:

```sh
python tools/build_demo.py <demo> --output outputs/<demo>-reviewed --publish
```

The native KiCad project stays under the build output. Commit the demo source
and publish the verified PNG previews and reports. Generate manufacturing
files locally with native KiCad.

Substitute the actual demo name and a new output path. Discover the current
interface; first ensure the builder reproduces the reviewed candidate and
does not silently reroute it. Use the same manufacturer, profile and
stackup throughout. Require final strict standalone ERC, connectivity,
parity, DRC, current serialized zone fills and relevant group/reference
and mechanical-anchor checks, then independent native KiCad ERC/DRC/parity
and manufacturing export. Inspect the final actual renders, not just
file names. If a gate fails, preserve the candidate and diagnostic evidence
in working outputs, do not publish it as a complete demo, and report the
actual blocker.

All complete local exports use the same contract:

- project/: matching editable .kicad_pro, .kicad_sch (all child sheets),
  .kicad_pcb, actual project-local symbol and footprint libraries/tables
  and fill evidence.
- render/: PNG plots of the root and every schematic sheet; top/bottom and individual
  copper layer PNG views in a common top-view orientation; all-copper overlay
  and physical top/bottom 3D views;
  manifest identifying the exact source revision/files.
- manufacturing/: native Gerbers, plated and non-plated Excellon drills
  including slots where used, manufacturing ZIP, BOM, assembly positions,
  fabrication selection and manifest.
- verification/: final acceptance, ERC, DRC, parity, fill, constraints,
  geometry and mechanical evidence, and native reports. Checkpoint
  files stay in the local output directory.

The demo directory holds final source and published artifacts. Keep the
editable project and working milestone records under the build output.
Preserve reusable findings in the engineering knowledge collection.

Use the existing publication verification. Check manifests against the
committed bytes, exact native project, and actual inventory; check library
and hierarchy paths resolve and gallery links work. Reject stale or mixed
exports, manually assembled partial packages masquerading as complete,
placeholder footprints, missing child sheets and fabricated reports.
Keep incomplete candidates outside published complete exports; document
their status explicitly. Clean verification is not electrical, thermal, RF,
EMC or manufacturing release approval.

## Completion report and stopping criterion

For each demo provide: source revision, design and mechanical constraints,
schematic/placement/routing review decisions, actual render paths, routing
checkpoint summary (accepted/rejected counts, track length, via count,
remaining open links, protected layer continuity observations), final native
and standalone findings, export path, and unresolved checks. Quantities
describe geometry, not SI/PI or electrical performance. No new feature
development or cosmetic export workaround is required to finish a demo;
if an existing capability blocks engineering completion, stop at the
bounded blocker and describe the smallest needed improvement separately.

The first demo is complete only when every required stage has been reviewed
and the exact complete package passes final verification. The four-demo
task is complete only when all four satisfy the same contract. Do not
claim success based on a CI run, a PNG, a clean ERC/DRC alone, or a
partially exported project.
