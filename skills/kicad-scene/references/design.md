# New schematic and PCB design

Prerequisites: documented engineering requirements, verified component
datasheets and package drawings, project-local authoring runtime with Node, trusted
catalog, Python tool and intended fabrication profile. Discover with
`kicad-scene capabilities --format json`. In a managed workspace, see
`.kicad-scene/AUTHORING.md`; its runtime and examples are provisioned by `new` or `context`.

Before the first G0/M1 design proposal, and before selecting exact components,
complete the [reference-first research workflow](../../kicad-schematic/references/architecture/reference-designs.md).
Search comparable complete boards in the reference catalog, inspect shape and
layout evidence, and search the internet if no suitable whole-board match is
found or catalog retrieval fails. Record source evidence, transferable features,
rejected alternatives and provisional form factor in `docs/reference-research.md`.
Use these findings in the initial proposal; do not treat them as approved
mechanical geometry. This is part of G0, not a new human approval gate.

0. During G0, propose and confirm the [PCB technology and assembly baseline](pcb-baseline.md)
   before committing component packages or physical design constraints.
   Reuse applicable approved records; present one consolidated recommendation
   for missing decisions and record explicit approval.
1. Establish electrical intent: power tree, interfaces, exact MPNs, pin map,
   required connections and no-connects. Load schematic and relevant specialists.
   Use datasheets/reference circuits and calculations first; separate G1
   design-critical evidence from later qualification. Present the M1 review
   as soon as the current-gate evidence is complete or genuinely blocked.
2. Search and retrieve actual symbols and footprints with `catalog library`
   (see [components](components.md) and `.kicad-scene/CATALOGS.md`).
   Use the local kit's `AUTHORING.md` and `packages/authoring/README.md`.
   Use `SchematicPlan` to visually refine actual catalog symbols, recognizable blocks and short local wires using the preferred
   [wiring conventions](../../kicad-schematic/references/schematic/readability.md#preferred-wire-topology-and-junction-style), inspect
   each rendered block, persist the resolved plan and check preflight. Materialize via `toSheet()` without translating geometry, then serialize the visually satisfactory candidate. Inspect native plots, correct residual differences directly in native sheets, replot, reconcile compose inputs, verify exact reproduction and validate serialized connectivity. Follow the
   [compact composition rules](../../kicad-schematic/references/schematic/readability.md): orient and align parts before wiring; compact each circuit and add a descriptive title and engineering notes in the native sheet. Do not substitute
   a similarly named footprint without verifying the pin map and land pattern.
   Follow the [native net-class policy](../../kicad-schematic/references/schematic/net-classes.md):
   design class properties during M1, assign with native rule areas/directives
   or suitable native alternatives during M2, and verify membership and
   effective properties before physical design. Retain the exact class map.
3. Run `kicad-scene erc project.kicad_sch --strict` and
   `kicad-scene netlist project.kicad_sch --strict -o netlist.json`.
   Resolve findings before layout.
4. After M2 approval, screen board feasibility from the exact footprint
   inventory and routing demand before committing the outline. Follow the
   [board sizing and feasibility policy](../../kicad-layout/references/placement/functional-clusters.md#board-sizing-and-feasibility).
   Prefer adequate routing space and conventional fabrication over minimum
   area when size is not constrained. For fixed or inadequate outlines,
   compare dimensioned alternatives and recommend a solution for approval.
   Reassess the approved technology baseline against actual footprint and
   routing demand. Finalize the applicable manufacturing profile and stackup;
   obtain approval of any material changes before committing layout. Complete the
   [manual mechanical placement gate](../../kicad-layout/references/placement/mechanical.md).
   Obtain manually specified, approved connector and mounting-hole poses,
   physical mating/access datums and mounting pattern. Present a dimensioned
   proposal if approval is needed. Freeze approved anchors, record
   mechanical keepouts and do not invent missing positions.
5. Revisit the initial reference research for nontrivial functional blocks;
   query `catalog reference search` and relevant patterns as needed before
   fixing placement and critical routing. Record source revision, applicability
   and mapping to target-specific pad geometry, or explain why no suitable
   reference exists. Never copy absolute geometry.
   Plan the complete board in SVG using the actual footprints, pads and
   courtyards at physical scale. Follow the
   [routing-aware placement procedure](../../kicad-layout/references/placement/functional-clusters.md).
   Place engineering-critical clusters around the anchors and authorize
   only bounded flexible-part optimization. Reserve and measure escape,
   via-drop, signal/return corridors and power trunks before finalizing
   flexible poses. Inspect and revise the SVG plan before freezing placement.
   Plan loops, decoupling, reference planes and protected regions. Use the local kit's documented
   `Board` API to compose a pcb-geometry/1 board.
   Retain complete selected native footprint definitions and hashes.
   Discover physical routing groups and optimize actual endpoint order
   before M3: compare legal orientations, and revise explicitly flexible
   schematic pin assignments where advantageous. Follow the
   [connectivity groups policy](../../kicad-layout/references/routing/connectivity-groups.md).
   Reopen affected approvals, regenerate schematic/netlist/ERC and check
   parity for changes; retain group corridors and ordered terminal maps.
6. Resolve effective constraints, verify schematic-to-PCB parity and
   mechanical anchor poses, then route with explicit intent (see
   [routing](routing.md)). Preserve the anchors in every candidate and
   use the same profile for final DRC.
7. Follow [delivery](delivery.md), including final serialized-board checks.

## Design-stage acceptance gates

Use the [engineering execution checklist](checklist.md) for the mandatory
stage-transition protocol and designated human approval gates. After
explicit M3 placement approval, complete the entire routing workflow
without intermediate human pauses. Complete and internally accept critical
routing before general routing; internally accept complete routing before
preparing final delivery. Preserve all checks and checkpoint records. Escalate
material placement or requirement changes and genuine blockers; present the
complete routed board and final review package together.

Complete one functional circuit or coherent block at a time. Do not proceed
to PCB placement until the schematic has been both electrically and visually
reviewed; do not start routing an unreviewed placement. The following gates
are required for new design and substantial redesign.

1. **Requirements and circuit intent:** record input/output ranges, required
   function, interface and power budgets, exact parts and pin mapping, and
   sources for numerical requirements. Check the circuit and calculate
   critical values before composing it. Preserve existing approved
   requirements on redesign; disclose any unresolved assumption.
2. **Schematic:** use recognizable circuit topology, short local wires
   following the preferred junction and crossover conventions,
   aligned pins, readable references/values, power symbols and
   functional child sheets for multi-function boards (single-sheet only for a small coherent circuit). Use deterministic local pin/field/frame helpers and `composeHierarchy` (wired root subsystem interconnects, directional ports and optional implicit verified global power); review `readabilityReport()` and native-file `lint` on all sheets. Labels are for meaningful interfaces, not a
   substitute for drawing each local circuit. Use placement-first compaction,
   block titles and local engineering notes. Render the actual sheet after
   each block; inspect the whole sheet and readable close-ups. Reject
   avoidable long runs, unnecessary bends, oversized local circuits,
   missing notes, overlaps, ambiguous crossings, disconnected-looking local
   topology, clipped fields and unintelligible signal flow. Compare serialized
   netlist and no-connects against intent and pass strict ERC.
3. **Placement:** assess board feasibility immediately after M2 approval,
   propose a routable outline or evaluate fixed-outline alternatives,
   then obtain and freeze the required mechanical anchor approval. Choose layer/plane roles and per-net electrical constraints
   first. Place functional clusters by real pin relationships, critical
   current-loop geometry, decoupling, signal/return paths, thermal and
   assembly needs. Inspect unrouted top/bottom views and targeted close-ups
   before routing. Reject arbitrary area-based grid packing, inaccessible
   escapes, unnecessary separation and orientation that forces avoidable
   crossings. Compare alternatives when a critical cluster is poor.
4. **Routing:** use the [routing workflow](routing.md).
   After internal M4 acceptance, use default Freerouting with explicit board intent
   and protected critical copper. For scoped work, author independently verified
   critical geometry or use experimental `route --backend bounded --checkpoint`.
   Never silently fall back to bounded routing.
   Start with an audited unrouted baseline. Choose critical branches or
   atomic groups based on actual circuit intent and remaining ratsnest;
   specify justified per-net widths, allowed layers, via limits, protected
   copper and bounded search regions. Inspect each candidate's actual
   report and SVG before promoting it. Reject poor legal routes and
   reconsider local placement where authorized. Directly authored
   power polygons/critical geometry are allowed when independently checked
   for scope, connectivity and applicable electrical/physical constraints.
   Apply the [power copper policy](../../kicad-layout/references/routing/power-polygons.md):
   co-design shaped power polygons before M3 as the first choice, accept
   uniform wide tracks only for measured adequate reasonably uniform corridors,
   and combine them where appropriate. Trial independently checked authored
   polygon copper before escalating a power-track bottleneck;
   reject avoidable necks and irregular boundaries even when electrically legal;
   do not use them to bypass verification or substitute an unattended
   whole-board routing script. Preserve the reviewed parent and record the
   decision and why the next connection was selected. A checkpoint pass
   is not a final pass.
5. **Delivery:** after routing closure, fill actual planes and verify the
   final serialized native board and schematic with the same rules,
   connectivity, parity, current-zone and applicable group/reference
   checks. Inspect every sheet, individual copper layers, top/bottom
   assembly views and actual top/bottom 3D renders. Complete the authored DC PDN
   solve on final filled copper, check budgets and freshness, and generate the
   self-contained review HTML with current PDN and 3D evidence. Use
   `kicad-scene generate delivery --force` and the [delivery guide](delivery.md).
   Missing required artifacts block complete delivery. For a requested
   native demo export, native KiCad checks, actual Gerbers/drills and
   assembly exports are mandatory; if unavailable, keep it incomplete.
   Recheck all affected gates after any material design change.

Keep a compact design review record with stage, input revision/digest,
artifact paths, concrete observations (not just "looks good"), rejected
alternatives and rationale, acceptance or blocked status, and unresolved
checks. For routing, record each accepted checkpoint's parent/candidate
digests, selected net/group and terminals, report/review paths, delta
summary, and decision. Do not reconstruct a fictional review log after
batch routing. If a needed capability is unavailable or a bounded search
is exhausted, retain evidence and report the blocker with evaluated
alternatives, tradeoffs, a recommendation and the decision required instead
of claiming success or delegating solution design to the human. An agent cannot self-approve mechanical anchors or manufacture
readiness.

For a reproducible example, run from the local kit root (or a compatible checkout):
```sh
node demo/buck-converter/source/generate-project.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/buck
kicad-scene erc outputs/buck/buck.kicad_sch --strict
kicad-scene parity outputs/buck/buck.kicad_sch --board outputs/buck/board.json --strict
```
The demo is a reference for the API and workflow, not a substitute for the
user's circuit design. The example explicitly authors geometry; it does not
prove arbitrary automatic placement or routing.
