---
name: kicad-scene
description: Use kicad-scene for agent-native electronic design, catalog discovery, schematic composition, PCB placement, bounded routing, manufacturer-aware verification, zone filling and native export. Start here for a new or existing PCB project.
---

# kicad-scene

Start with `kicad-scene capabilities --format json` and the applicable
`kicad-scene guide <topic>`. Discover actual installed commands with
`<command> --help`. If using an older release without discovery, read its
README and command help instead. Do not assume the Python wheel contains
JavaScript authoring modules: use a compatible checkout and Node for authoring.
Native KiCad is optional for supported standalone computation.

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

For new design or substantial redesign, use the [engineering execution checklist](references/checklist.md) as the mandatory stage-transition protocol, together with the [design-stage acceptance gates](references/design.md). Record evidence and stop for explicit human approval of the exact milestone revision: electrical design, schematic, placement, critical-path routing, complete routing and delivery. The agent owns individual block and route reviews, not milestone approval. Do not proceed with failed or pending mandatory checks. A clean ERC or DRC does not substitute for visual or engineering review.

## Work in a bounded feedback loop

1. Identify the project, exact component definitions, requirements, baseline
   and accepted scope. Preserve the original design; obtain user approval for
   changes to requirements, protected geometry or manufacturing options.
2. Retrieve compact findings, netlist subsets, selected objects and local
   geometry. Save full JSON on disk, not in model context. Use build/index,
   lint, zoom, nearest, distance, space and review as appropriate.
3. Complete the [manual mechanical placement gate](../kicad-layout/references/placement/mechanical.md)
   before automated PCB placement or routing. Connectors and mounting holes
   require explicitly approved manual poses and physical alignment datums.
   Freeze anchors; an agent-generated fixed flag is not approval.
   Request missing mechanical decisions rather than self-approving a layout.
4. Express intent explicitly: net/pin identities, positions, constraints,
   allowed layers, route budgets and fixed objects. Use the deterministic
   authoring and routing interfaces rather than inventing geometry from names.
   Use 0.20 mm as the default trace width and plan a dedicated via for each
   ground pin. See the [routing guide](references/routing.md) for
   impedance-controlled traces and ground returns.
   For PCB design use the [incremental routing loop](references/routing.md): one branch or atomic group, inspect report and review SVG, revise or accept the candidate, update the ratsnest, then choose the next connection. Unattended whole-board routing is only for explicitly authorized batch workflows.
5. Evaluate a candidate on a separate artifact. Compare against the immutable
   baseline and check electrical connectivity as well as visual geometry.
6. Accept only when required checks completed within declared scope. Revise
   or report blocked/incomplete; do not silently weaken a rule or use
   `--no-verify`, `--allow-partial` or placeholder footprints as production shortcuts.
7. Export complete native files. Position newly exported PCBs inside the
   KiCad worksheet using the [native delivery guide](references/delivery.md).
   Verify the final serialized artifact and
   record remaining engineering checks. A clean ERC/DRC is not proof of
   electrical function, SI/PI, thermal, EMC or fabrication acceptance.

Stop when the requested design task is complete or a bounded search is
exhausted. Report the actual evidence, unresolved items and artifact paths.
Do not invent a capability, numerical limit, simulation, or native test result.
