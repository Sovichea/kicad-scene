---
name: kicad-scene
description: Use kicad-scene for agent-native electronic design, catalog discovery, schematic composition, PCB placement, Freerouting and experimental bounded routing, manufacturer-aware verification, zone filling and native export. Start here for a new or existing PCB project.
---

# kicad-scene

**Delegate by default:** use actual host subagents whenever possible for
independent research, parts/catalog searches, sheets/blocks, PCB layout,
verification and other tasks. Dispatch concurrently, isolate writes and verify
integration. Report capability/dependency fallback honestly. See
[parallel engineering execution](../../docs/AGENT-PARALLEL.md).

Start with `kicad-scene capabilities --format json` and the applicable
`kicad-scene guide <topic>`. Discover actual installed commands with
`<command> --help`. If using an older release without discovery, read its
README and command help instead. In a workspace created by `kicad-scene new`, read `.kicad-scene/START-HERE.md`
and `.kicad-scene/AUTHORING.md`. The project-local kit contains the public
authoring runtime, guides and demos. Prefer the installed Python catalog,
schematic and PCB planning APIs for supported operations. Use the legacy Node
API only for existing projects or unported features; see the migration contract
in AUTHORING.md. There is no need to inspect the framework checkout. Outside such a workspace,
use a compatible checkout or run `kicad-scene context` in an existing workspace.
Native KiCad is optional for supported standalone computation.
Read `.kicad-scene/CATALOGS.md`. For new PCB designs and substantial redesigns,
run `kicad-scene catalog reference search` before component selection or the
first design proposal. Inspect similar boards' outlines, anchors and placement;
if no suitable whole-board reference exists or retrieval fails, research real
comparable boards on the internet. Follow the
[reference-first workflow](../kicad-schematic/references/architecture/reference-designs.md).
Record the evidence in `docs/reference-research.md` and use it in G0/M1. Then
run `kicad-scene catalog library search` for exact components; revisit selected
references before physical layout.

The skills collect documented best practices, not universal standards. Human
project instructions and the engineer's preferred practice take precedence
where they differ. Design quality also depends on model reasoning and on human
guidance; review generated schematic and PCB work before production use.

Ask the human to clarify incomplete requirements before selecting a topology,
part, value or geometry. Do not invent input ranges, load limits,
environmental conditions, mechanical constraints or acceptance criteria. For a
power converter, confirm the input range, output current, switching frequency
or controller preference, efficiency, ripple, transient, thermal, protection,
manufacturing and cost constraints.

For a project review, use `kicad-scene viewer <project> --export` to write a
self-contained `<stem>.review.html` beside the native project. It embeds the
available board, component, schematic, routing, PDN, 3D and verification
artifacts; missing stages remain pending. Use `--force` to replace an existing
review and `--no-open --format json` for headless agents. Without `--export`,
the viewer opens an existing review. A missing review artifact means it must be
generated, not that the design has passed review.

For DC power distribution, define `simulation/pdn/intent.json` with physical
source and load terminals, run `kicad-scene pdn solve <project>`, check
`kicad-scene pdn status <project>`, and open the viewer PDN stage. The solver
uses actual filled copper, not nominal widths. Keep provisional currents
provisional, review convergence and freshness, and do not treat a completed
solve as electrical or manufacturing qualification. See [PDN analysis](../../docs/PDN.md).

## Choose the task

| Task | Guide | Specialist |
| --- | --- | --- |
| New design, placement | [design](references/design.md) | [schematic](../kicad-schematic/SKILL.md), [layout](../kicad-layout/SKILL.md) |
| Existing design or scoped review | [modify](references/modify.md) | [engineering](../kicad-engineering/SKILL.md) |
| Component selection | [components](references/components.md) | [library](../kicad-library/SKILL.md) |
| Routing and repair | [routing](references/routing.md) | [layout](../kicad-layout/SKILL.md), [optimizer](../kicad-optimizer/SKILL.md) |
| ERC, DRC, parity, constraints | [verification](references/verification.md) | [manufacturing](../kicad-manufacturing/SKILL.md) |
| DC PDN analysis | [PDN](../../docs/PDN.md) | [PI](../kicad-pi/SKILL.md), [power](../kicad-power/SKILL.md) |
| Zone filling and native delivery | [delivery](references/delivery.md) | [manufacturing](../kicad-manufacturing/SKILL.md) |

Load relevant electrical specialists only when the task needs them: [power](../kicad-power/SKILL.md),
[analog](../kicad-analog/SKILL.md), [RF](../kicad-rf/SKILL.md),
[SI](../kicad-si/SKILL.md), [PI](../kicad-pi/SKILL.md),
[EMC](../kicad-emc/SKILL.md), [thermal](../kicad-thermal/SKILL.md),
[simulation](../kicad-simulation/SKILL.md). The engineering coordinator links
mechanical specialties. Do not load every reference or all catalog geometry.

For new design or substantial redesign, use the [engineering execution checklist](references/checklist.md) as the mandatory stage-transition protocol, together with the [design-stage acceptance gates](references/design.md). Record evidence and stop for explicit human approval of the exact electrical design, schematic, placement and final delivery revisions. After placement approval, the agent owns the entire routing execution and internal M4/M5 acceptance, with no intermediate human pauses. Escalate material placement or requirement changes and genuine blockers with measured dimensional evidence and a concrete human decision; present the completed board and final delivery together. Do not proceed with failed or pending mandatory checks due at the current gate.
M1 approves electrical intent; do not make optional simulations or
later qualification prerequisites. M2 requires compact block-by-block
schematic composition: use `SchematicPlan` with actual catalog symbols, inspect
SVGs and materialize the same reviewed geometry, then native review. Record
executable electrical assertions for new M1 intent where applicable; verify
with `electrical-assertions`. Use `pcb-diagnose --net` for focused copper summaries. M3 requires a full-component,
routing-aware SVG placement plan with actual escape/via/corridor capacity
checks, as specified by the checklist. After M2 approval, estimate board
feasibility before committing mechanical geometry. Without an explicit
size constraint/objective, prioritize routing headroom and ordinary
fabrication over compactness. For fixed-outline conflicts, evaluate and
recommend solutions with tradeoffs rather than waiting for the human to
solve the constraint problem. A clean ERC or DRC does not substitute for visual or engineering review.

For new boards, identify physical routing bundles and fixed/flexible
pin assignments before freezing placement. Follow the
[connectivity groups policy](../kicad-layout/references/routing/connectivity-groups.md)
for schematic pin-order optimization, approved mechanical changes and
coordinated group routing.

Define native project net classes from the approved technology baseline and
electrical requirements; use native schematic rule areas/directives for
coherent signal groups when appropriate. Follow the
[native net class policy](../kicad-schematic/references/schematic/net-classes.md)
and propagate verified class membership and effective values to layout.
Physical routing groups are independent of net classes.

For schematic composition, follow the [compact circuit and annotation rules](../kicad-schematic/references/schematic/readability.md) before placing symbols. Direct local wiring, placement-first compaction, descriptive block titles and engineering notes in the native schematic are mandatory G2 review criteria, independent of ERC.

## Work in a bounded feedback loop

1. Identify the project, exact component definitions, requirements, baseline
   and accepted scope. For new PCB designs and substantial redesigns follow
   the [G0 technology baseline](references/pcb-baseline.md) before committing
   packages or layout constraints; obtain consolidated human approval or
   reuse an applicable approved record. Preserve the original design; obtain user approval for
   changes to requirements, protected geometry or manufacturing options.
2. Retrieve compact findings, netlist subsets, selected objects and local
   geometry. Save full JSON on disk, not in model context. Use build/index,
   lint, zoom, nearest, distance, space and review as appropriate.
3. Complete the [manual mechanical placement gate](../kicad-layout/references/placement/mechanical.md)
   before automated PCB placement or routing. Connectors and mounting holes
   require explicitly approved manual poses and physical alignment datums.
   Freeze anchors; an agent-generated fixed flag is not approval.
   Develop dimensioned feasible mechanical proposals and recommend one
   for missing decisions rather than self-approving a layout or asking
   the human to invent poses.
4. Express intent explicitly: net/pin identities, positions, constraints,
   allowed layers, route budgets and fixed objects. Use the deterministic
   authoring and routing interfaces rather than inventing geometry from names.
   Use the approved project general signal width, local neckdown, clearance,
   via geometry and layer policy; plan a dedicated via for each ground pin.
   Do not substitute a tool default for approved project geometry. See the [routing guide](references/routing.md) for
   impedance-controlled traces and ground returns.
   For PCB design follow the [routing workflow](references/routing.md): load the [polygon-first power copper policy](../kicad-layout/references/routing/power-polygons.md) before power fanout; co-design shaped power copper at M3, use uniform tracks only for sufficiently wide corridors, and trial an authored polygon before escalating a power-track failure. Author and verify critical copper (experimental bounded checkpoints are optional), then after internal M4 acceptance use default Freerouting for general routing. Protect approved copper, inspect and correct candidates, and perform final independent verification.
5. Evaluate a candidate on a separate artifact. Compare against the immutable
   baseline and check electrical connectivity as well as visual geometry.
6. Accept only when required checks completed within declared scope. Revise
   or report blocked/incomplete; do not silently weaken a rule or use
   `--no-verify`, `--allow-partial` or placeholder footprints as production shortcuts.
7. Export complete native files. Position newly exported PCBs inside the
   KiCad worksheet using the [native delivery guide](references/delivery.md).
   Verify the final serialized artifact, solve DC PDN after routing and fill,
   generate top/bottom 3D renders and the final self-contained review HTML.
   Run `kicad-scene generate delivery --force` for a complete candidate; inspect
   its evidence and record remaining engineering checks before M6. A clean ERC/DRC is not proof of
   electrical function, SI/PI, thermal, EMC or fabrication acceptance.

Stop when the requested design task is complete or a bounded search is
exhausted. Present a blocked review promptly when a targeted investigation
and two correction attempts on the same obstacle produce no new evidence;
do not repeatedly expand the scope or withhold the partial review. Report
the actual evidence, unresolved items, artifact paths, evaluated solutions,
tradeoffs, recommendation and the precise decision required.
Do not invent a capability, numerical limit, simulation, or native test result.
