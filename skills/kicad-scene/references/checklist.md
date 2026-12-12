# Engineering execution checklist

Use this checklist with the [design guide](design.md), the applicable
engineering specialists and the actual installed capabilities. This is a
stage-transition protocol, not a replacement for their technical guidance.
It applies equally to every agent and model.

## Operating rules

- At each stage/task, use actual host subagents whenever useful independent work is available: research, parts/catalogs, sheets/blocks, PCB placement and routing, simulation, manufacturing and verification. Dispatch concurrently, isolate writes, verify integration and record actual results or fallback reasons. Follow [parallel engineering execution](../../../docs/AGENT-PARALLEL.md). Host limitations do not waive checks or block engineering by themselves.
- Start each stage with a fresh, unchecked copy of its checklist in the
  working review record. Record the exact source revision, artifact paths
  and input/candidate digests. Do not edit this master to mark task progress.
- Each item must have an explicit result: PASS, FAIL, PENDING or N/A.
  PASS requires an observation, calculation, test report, viewed render
  or approval tied to that revision. A bare assertion is not evidence.
  N/A requires a reason why the item does not apply; never use it for an
  unavailable tool, omitted check or unresolved requirement.
- Perform the work, inspect the actual artifacts, repair defects, rerun
  affected checks, then make a gate decision. Do not run the next stage
  while any mandatory item due at that gate is FAIL or PENDING. Diagnostic
  work does not promote a candidate. Track later-stage qualification
  separately, with its due stage (including post-M6 hardware qualification),
  rationale, acceptance method and owner; do not mark it PASS or N/A merely
  because it is not due yet.
- For visual checks, open the actual render at sheet/board scale and at
  each relevant block/cluster scale. Record specific observations and
  corrections. Creating an image, reading a file name or counting
  warnings is not viewing it. If image inspection is unavailable, the
  visual gate remains PENDING.
- Automated results and engineering/visual judgment are separate checks.
  Never infer readability from ERC, quality from DRC, or hardware
  qualification from either. Do not lower engineering requirements just
  to pass a checker. If a bounded repair fails, report the exact blocker.
- Human approval at the designated gates is mandatory for new designs and
  substantial redesigns. M4 and M5 are internal agent acceptance gates.
  After M3 approval, complete the entire routing workflow and prepare the
  final delivery package without intermediate human approval or routine
  stage announcements. Retain all checks, corrections and required commits.
  General authorization to do the design,
  "continue", silence, a clean report or an agent's recommendation is not
  approval of an identified milestone revision.
- At a human approval gate, stop after preparing the review package, set
  AWAITING_HUMAN_APPROVAL and request an explicit decision on that milestone
  and candidate revision/digest. Do not initiate the next stage in the same
  run before a human responds. A human may approve, request changes or reject.
  Record the actual human response and its source/reference; never synthesize
  an approval, substitute another AI reviewer or treat a provisional artifact
  as approved. Human approval does not waive failed or pending mandatory
  engineering checks. A rejected/revised artifact must be checked again.
- Preserve accepted inputs and separate candidates. A material change
  invalidates the affected gate and dependent gates; re-review them
  against the new revision. Never relabel an old report or preview as
  evidence for a new artifact.

## Mandatory agent review and correction loop

For every functional block, routing checkpoint and major stage:

1. Author a candidate within the accepted scope.
2. Render and inspect the actual candidate; run the applicable checks.
3. Evaluate every checklist item independently against current evidence.
   Actively look for defects, including defects not covered by automated
   checks. A successful command or plausible metric is not a review.
4. If any item fails, diagnose the cause, correct the candidate and repeat
   steps 2–3. Recheck affected items and inspect the revised artifact.
   Keep concise evidence of defects, changes and outcomes. Do not defer
   routine corrections to the human reviewer.
5. When every mandatory applicable item passes, perform a final integrated
   review of the whole stage, not merely the last modified block.
6. Only then mark the stage READY_FOR_REVIEW, freeze its candidate revision
   and prepare the milestone package. The agent's checklist decision is
   separate from human approval.

A blocked or exhausted correction loop is reported as BLOCKED, with the
specific failed checks, attempted corrections and evidence. After a targeted
investigation and two correction attempts on the same obstacle without new
evidence, stop and present the partial review, exact decision needed and
evaluated alternatives, tradeoffs and a recommended next action; do not
restart the same search indefinitely. Correct routine defects autonomously.
If a constraint must change, give the human a concrete choice, not merely
a problem statement. State what evidence supports each option and any
remaining checks; if no compliant option is known, propose the smallest
requirement change or targeted investigation that might resolve it.
When an actual package, pad pitch, via diameter/drill, hole spacing, trace
width, clearance, reference-plane or placement requirement conflicts with a
proposed escape, escalate the conflict at the first supported decision point,
not after repeated blind routing attempts. Provide a revision-bound JSON/SVG
review naming the affected component/pads, actual available dimensions,
required dimensions and limiting rules with sources. Distinguish a proven
local geometric exclusion from a bounded search failure; compare permitted
joint reallocations and clearly labeled counterfactual dimensions if useful.
Give the human a recommendation and alternatives (retain rules and change
topology/placement, approve a specific process/requirement change, or follow
an experienced engineer's supplied route). The human chooses; record the
exact decision and scope before adopting it, reopen affected approvals and
revalidate. Do not silently relax requirements, grant via-in-pad permission,
or promote a counterfactual as an accepted design.
A blocked review is not READY_FOR_REVIEW and cannot authorize advancement.
Request human input only for a genuine decision or approval;
do not present a known-defective candidate as a completed milestone.
If human feedback requests changes, repeat the same internal review and
correction loop before resubmitting. Do not make the human conduct
incremental routine quality control.

## Human milestone schedule

| Milestone | Gate | Required human approval before |
| --- | --- | --- |
| M1 Electrical design | G1 | Schematic composition |
| M2 Completed schematic | G2b | PCB placement |
| M3 Completed component placement | G3 | Any PCB routing |
| M4 Completed critical-path routing | G4b | Internal agent acceptance before general routing |
| M5 Completed PCB routing | G4c | Internal agent acceptance before delivery preparation |
| M6 Final delivery | G5 | Publication or acceptance as complete |

Before G3, obtain explicit human approval of mechanical anchors, or preserve
a reference whose applicable geometry has already been explicitly approved.
M4 and M5 remain mandatory internal technical gates, not human approval
stops. A design with no special critical structures must still document
critical-path classification and reference/return planning with justified
N/A items at M4. Include both internal gate results in the consolidated
final review. Human review does not authorize hardware manufacture.

### Milestone review package

Present the stage name, candidate revision/digest, completed checklist with
actual evidence, unresolved limitations, concise engineering rationale,
actual native/scene renders at a useful scale, and the next action that
approval authorizes. Include relevant detailed close-ups and report links.
For internal M4 record each declared critical path/group, its geometry and
local return/reference structure, measurements and applicable group checks,
remaining opens and protected copper. Include the record at final review.
At human approval gates give a precise decision request:
approve milestone and revision, request changes, or reject.
Do not ask the human to perform the agent's routine checks in lieu of
completing them.

## G0. Preparation

- [ ] Scope, baseline, requested deliverables and allowed changes recorded.
- [ ] Read applicable skills/references; identify relevant checks for this design.
- [ ] Exercise actual tool and catalog access; confirm version, renderer,
  authoring API and verification capabilities. Distinguish detection from
  execution. Identify any mandatory unavailable capability. Probe the reference
  catalog first for new boards; defer component searches until after research.

- [ ] Before exact component selection or the first design proposal, complete
  [reference-first research](../../kicad-schematic/references/architecture/reference-designs.md).
  Search similar complete boards in the reference catalog; assess shape, anchors,
  functional layout and compatibility. If no suitable whole-board match is found
  or retrieval fails, search the internet for comparable real designs. Record
  queries, evidence, applicability, rejected matches and any access limitations
  in `docs/reference-research.md`. Include a reference-informed provisional form
  factor/layout concept in the G0/M1 proposal. If all research is unavailable,
  disclose the limitation and keep unsupported assumptions provisional; no
  fabricated reference or unapproved mechanical constraints.
- [ ] Present and obtain explicit approval of the consolidated [PCB technology
  and assembly baseline](pcb-baseline.md), or cite an existing applicable
  approved revision. Record package limits/preferences, assembly, board
  constraint, track/clearance and via policy, layer count/roles, physical
  stackup and fabrication assumptions. Identify any provisional values and
  their due gates; no committed selection against unapproved assumptions.

Exit evidence: scope, reference-research record, provisional form factor/layout concept, approved technology baseline revision and capability record.

## G1. Electrical intent

Objective: a reviewable, technically justified circuit suitable for
schematic capture. Do not perform product qualification in this gate.

Before investigation, classify required evidence as current-gate or
later qualification. Prefer exact datasheet requirements, manufacturer
reference designs, hand calculations and documented margins. Reuse qualified
topologies where their operating assumptions hold. A simulation is due now
only if explicitly required at M1 or needed to resolve a material uncertainty
in topology, sizing, stability, protection or safe operation that cannot be
adequately justified by simpler evidence. An unavailable model or simulator
is not independently a blocker; the unresolved design-critical question,
if any, is the blocker. Do not add optional studies to the exit criteria.


- [ ] Requirements, interfaces, supply ranges, operating modes and limits
  stated; open assumptions do not invalidate the proposed circuit.
- [ ] Exact parts, datasheet pin functions, footprints and pin/pad mapping
  verified; intentional no-connects justified.
- [ ] Exact package selections comply with the approved passive size and
  assembly policy; any exception is separately justified and approved.
- [ ] Interface pin maps identify fixed versus explicitly flexible assignments,
  mating constraints and MCU peripheral/firmware restrictions; propose
  routing-friendly assignments for free headers and obtain M1 policy approval.
- [ ] Proposed Default and special net-class property table, including
  nominal dimensions, applicable hard rules, intended members and sources,
  agrees with approved baseline and electrical intent. Defer only
  genuinely later stackup-dependent details with due stage.
- [ ] Power tree, signal direction and critical functional circuits defined.
- [ ] Critical component values and operating margins calculated or justified
  against relevant sources; required protection, decoupling, clock and
  interface provisions checked.
- [ ] Explicit net/pin intent and unresolved qualification requirements recorded.
  Each remaining qualification item has a reason for deferral, due stage,
  acceptance method and owner. Any known design-critical defect or
  unresolved material design assumption remains FAIL or PENDING at G1.
- [ ] Present a concise M1 package: circuit/block topology, power tree,
  interface and pin/net intent, component rationale and key calculations,
  reference-led architecture/form-factor rationale and remaining mechanical
  uncertainties, current-gate blockers (if any), and separate later qualification list.
  Do not postpone presentation for optional investigation.

Exit evidence: circuit intent, power/interface summary, calculations and
source references. M1 requires human approval of design intent, not a hardware
qualification claim.

## G2. Schematic composition

Use the [readability reference](../../kicad-schematic/references/schematic/readability.md)
before drawing each circuit. Use `SchematicPlan` with actual catalog symbols; open and refine each block SVG, inspect geometry, persist resolved block snapshots and assemble the sheet before native serialization. Dispatch independent child sheets or isolated blocks concurrently when supported. Materialize the reviewed plan without translating coordinates; review root geometry using `planHierarchy`. Serialize the refined candidate for native render review and independent G2 qualification, rather than running project-wide audits for each intermediate edit.

### G2a. Repeat for each functional block

- [ ] Applicable exact manufacturer reference schematic and layout inspected;
  preserve functional pin groups/order, component arrangement and direct local
  wiring. Record sources, applicability and necessary deviations in
  `docs/schematic-references.json`. A graphical netlist is not acceptable.
  See [manufacturer-led schematic composition](../../../docs/SCHEMATIC-REFERENCES.md).

- [ ] Circuit topology is immediately recognizable; pins and symbol
  orientations support conventional signal and power flow.
- [ ] Custom multiplexed-pin symbols show both canonical pin identity and
  selected, verified peripheral function for every assigned functional pin;
  physical numbers remain visible. Check against device pin-mux sources and
  design intent; inspect each actual rendered unit for legible pin names,
  adequate body width and absence of collisions. Generic GPIO/NC pins may
  retain canonical names. Do not substitute external net labels for names.
- [ ] Local connections use short direct wires and aligned endpoints;
  parallel branches share rails. Apply the [preferred wiring conventions](../../kicad-schematic/references/schematic/readability.md#preferred-wire-topology-and-junction-style):
  distinct orthogonal T-junctions for connected opposing branches. No diagonal wiring except a short symmetric unjoined TX/RX crossover; inspect junction-dot separation and verify actual net identities. Horizontal rectangular resistor Values may be centered inside their own body when readable, with minor outline overlap permitted (0.15 mm fit tolerance); Reference and vertical resistor fields stay outside. Labels are meaningful interfaces,
  not substitutes for local wiring. Reposition parts before accepting detours;
  prefer one straight segment for aligned endpoints.
- [ ] Start passive-to-passive free wire spans around one to two 50 mil
  intervals where practical. Inspect the longest simple local paths and
  multi-bend wires. For simple adjacent two-terminal free spans exceeding
  four intervals (5.08 mm), attempt closer placement or record a specific
  geometry/readability reason. Do not split long paths to game metrics.
  Build from actual transformed pin endpoints
  outward. Reject avoidable long wires and empty rectangles inside a local
  circuit. Try moving/rotating/aligning symbols and fields before extending
  wires. For visibly long spans, record the required reason (pin geometry,
  branch junction, readable field or intentional topology); inspect a
  compact alternative if the current arrangement has avoidable whitespace.
  Compare the candidate and refinement at the same scale without changing
  symbol/text sizes. Do not replace local wiring with labels to game length.
- [ ] Each functional block has a descriptive title and at least one concise,
  useful engineering note in the final native schematic. Distinct groups
  each have a separate fitted unfilled dashed rectangle on multi-block sheets, with title and note inside. Notes explain behavior, assumptions,
  implementation constraints or verification, not just repeat values;
  qualifiers and pending checks are preserved. Inspect notes for legibility
  and association with the correct block.
- [ ] Appropriate power/ground symbols and intentional label scopes used.
  Oscillators, reset, feedback, bypass and other local networks are visibly
  associated with the circuitry they serve.
- [ ] Actual transformed bodies, pins, labels, reference/value fields and
  wires have been visually inspected. Fields are adjacent to their own
  bodies, upright, compact and readable; no collisions, misleading
  association, unrelated body crossings or ambiguous junctions.
- [ ] Opened and refined the `SchematicPlan` SVG made with actual catalog symbols, checked preflight and recorded the resolved geometry under `source/`, SVG under `outputs/` and concrete visual observations.
- [ ] Implemented the inspected plan in the shared authoring model; opened the authored SVG at readable scale, checked it against the plan, and corrected discrepancies. Final native render review and independent audit remain required.

When using the native authoring API, use `connectPins()` for aligned matching pin endpoints and `note()` for engineering annotations. Run `compositionReport()` on the completed sheet and reconcile its long simple paths and missing block notes with G2a evidence. Review branched and labelled paths visually; the report does not establish acceptance.

Exit evidence per block: exact final render path, concrete observations,
longest simple local paths or detours reviewed (net/component references,
correction or retained reason), title and note content/location, any
label-based local exceptions, corrections and PASS/FAIL/PENDING decision.
Record before/after comparison where compaction was needed. Missing notes,
avoidable long wiring and unjustified local label substitution fail G2a
regardless of ERC. Do not rely on segment counts or metrics alone.

### G2b. Complete schematic gate

- [ ] Run `kicad-scene schematic-audit source/board.kicad_pro --references
  docs/schematic-references.json -o docs/schematic-audit.json` against the
  authoritative native root. Resolve all blockers before requesting approval;
  explain only narrowly scoped legitimate exceptions. Audit passing does not
  establish reference fidelity or replace visual review and intended netlist
  comparison. Complete M2 with `--schematic` so the workflow rechecks the
  saved report and binds actual source hashes.

- [ ] Multi-function designs have a root with functional child sheets and explicit interface mapping; a single sheet is justified by a small coherent circuit. Deterministic composition reports and independent native-file lint reviewed.
- [ ] Independent native root quality checks pass in `schematic-audit`; fill `root_overview` in `docs/schematic-references.json` with the exact native description and specification lines and any larger-paper comparison evidence. Fix blocking findings rather than editing a report. Root overview starts at A4 landscape; any larger page has a specific justification (especially A2). Actual root SVG/native render shows aligned functional groups and facing port rows, short orderly direct signal wires, no avoidable crossings or sprawling detours, and a prominent native project title, concise description and verified key specifications in reserved whitespace. Standard title block is completed with known metadata; no custom worksheet required.
- [ ] Appropriate paper size/hierarchy; coherent block arrangement, compact
  circuitry and intentional inter-block whitespace; all block titles and
  notes, sheet interfaces and instance paths correct. No oversized sheet
  or stretched circuitry used to fill page space or hide poor layout.
- [ ] After SVG composition, rendered all actual native root/child sheets using
  `schematic-render`. Opened every plot at page and block scale. Corrected
  residual discrepancies directly in the KiCad sheets, not by redoing SVG
  composition. Replotted and reinspected after adjustments. No clipped or
  overlapping fields, wires, labels, titles or sheet boundaries.
- [ ] Reconciled finalized native adjustments into persistent compose sources
  or exact native correction replay; independently regenerated in a separate
  directory. `schematic-reproduction` confirms exact native sheet bytes.
  Current plots, per-sheet observations and reproduction evidence are required
  for M2; no SVG-only fallback.
- [ ] Independent serialized netlist agrees with G1 pin/net intent including
  intentional no-connects and hierarchy. Strict standalone ERC passed.
- [ ] Native load/ERC/netlist verification passed when required; report
  unavailable checks explicitly. For the demo trial native checks are required.
- [ ] Native `.kicad_pro` class definitions and priorities agree with M1.
  Use actual schematic rule areas with attached net class directives for
  coherent groups where appropriate; use supported native alternatives
  with recorded rationale. Inspect rendered areas and fields, verify
  intended vs actual canonical membership/effective properties (including
  unintended intersecting nets, hierarchy and overlapping classes), and
  unchanged electrical connectivity. Document any tool support limitations.
- [ ] Actual connector pin/net maps agree with approved interface policy;
  flexible assignments and fixed external contracts are recorded.
- [ ] Complete footprint inventory reconciled against the approved package
  and assembly baseline; exceptions approved and recorded.
- [ ] Present actual schematic render(s) and concrete review findings,
  not a schematic illustration, metric-only summary or link-only substitute.

Exit evidence: reviewed sheets and close-ups, ERC and parity/netlist reports,
block review record and explicit human M2 approval of the reviewed schematic.
No PCB placement or routing before G2/M2 acceptance.

## G3. PCB placement

Follow the [SVG-first routing-aware placement procedure](../../kicad-layout/references/placement/functional-clusters.md).
Use an iterative physical plan before freezing the unrouted board, not
a conceptual block sketch or a post-hoc screenshot of packed components.
Where supported, generate bounded candidates with `python -m
kicad_scene.routing.autoplace` using explicit anchor, cluster, rotation and
critical pad-pair intent. Inspect the full physical candidate and actual
preflight evidence; a candidate or a blocked search is not M3 approval.
For a legal unapproved floorplan, use bounded `python -m
kicad_scene.routing.refine` with inherited placement permissions and actual
critical-branch, fanout or group trial policy. Compare against the unchanged
control and preserve prior verified terminal connections. A local improvement
is diagnostic evidence, not production copper or electrical approval.

Immediately after M2 approval, before freezing the outline or anchors:

- [ ] Record whether the outline is fixed by human requirements/drawing,
  an adjustable envelope, or unconstrained. Do not infer a minimum-area
  objective. Record any actual size, enclosure and fabrication constraints.
- [ ] Assess feasibility using the approved M2 footprint inventory, real
  courtyard geometry per assembly side, usable outline/keepouts, critical
  cluster envelopes, pad escape/via sites and layer-aware corridor demand.
  Area alone is only a screening estimate. Use a dimensioned preliminary
  SVG to examine local fit and congestion. Record estimated feasibility,
  assumptions, margins and uncertainties before seeking mechanical approval.
- [ ] For an unconstrained outline, propose a comfortably routable board
  using the simplest suitable assembly and fabrication process. For a
  constrained outline that fails screening, compare applicable alternatives
  with indicative geometry, layer/via and assembly assumptions, electrical,
  manufacturing, cost and reliability tradeoffs, and recommendation.
  Respect fixed geometry; obtain human approval before changing requirements
  or selecting unapproved manufacturing compromises. If no credible
  solution exists yet, present the closest alternatives and the next
  decision/investigation rather than only a blocker.

- [ ] Board outline, connector/mounting poses, access/mating datums and
  keepouts explicitly approved or preserved from the approved reference;
  anchor manifest recorded and fixed. A fixed flag is not approval.
- [ ] Exact physical footprints, orientation, pin mapping and intended
  fabrication profile/stackup verified against the approved technology
  baseline; actual layers/roles, widths, clearances, via geometry/types and
  assembly sides match it. Resolve relevant provisional assumptions; record
  baseline revision and constraint fingerprint. Do not silently change them.
- [ ] Critical component clusters placed using actual pin locations,
  decoupling loops, power/feedback paths, RF/clock/pair geometry,
  signal/return paths, thermal and assembly needs.
- [ ] Per-net width, layers, via policy, reference planes and relevant
  impedance/length/group constraints justified; plane roles protected.
- [ ] Apply the [mandatory physical layout policy](../../kicad-layout/references/routing/physical-acceptance.md).
  Co-design complete simultaneous fanout with critical topology and placement.
  Inventory every physical pad, including NC, ground, power and exposed pads.
  Verify explicit breakout and onward corridors with combined pad, track,
  via, keepout, actual fill and fabrication geometry.
  Evaluate inward, outward, mixed and tangential paths, staggered transitions,
  direct pad, intentional shaped power polygon and plane connections. Courtyards are placement constraints,
  not copper obstacles. Representative trials and via-only proof are insufficient.
  For constrained critical launches use explicit `pad_requirements` naming
  external physical destinations, allowed layers, length/via budgets and
  rationale. Use whole-net via/layer policies where applicable. Prioritize
  these during allocation; generic corridors cannot satisfy the contracts.
  Save a passing revision-bound fanout-audit JSON and SVG before requesting
  M3 approval: all pads and required escapes resolved; zero conflicts,
  unresolved destinations, unauthorized via-in-pad or stale evidence.
- [ ] Before routing any controlled-impedance group, record interface target
  impedance/tolerance, actual physical stackup and copper/mask parameters,
  chosen transmission-line type, solver/calculator inputs and results for
  layer-specific width/gap and nearby ground geometry. Use coupled-line
  synthesis for differential interfaces, not two independent 50-ohm traces.
  Reserve short, direct RF feed/matching geometry and feasible pair corridors.
  Missing required inputs block the affected group; do not guess or defer
  impedance synthesis to final qualification.
- [ ] Identify actual timing-critical nets and pairs from interface/package
  requirements, accounting for layer delay, package and via contributions.
  Distinguish intra-pair skew correction from pair-to-pair or bus delay
  matching. Define pair identities, relative timing relationships and separate
  intra-/inter-pair limits. For supported same-layer timing groups, reserve
  shared two-conductor windows in addition to single-member skew windows and
  run an atomic `critical_timing_trials` preflight. For required tuning, reserve layer-specific straight access and
  additional consecutive rounded accordion tuning space (no extra inter-cell
  leads) with quantified extra-length
  capacity, bend radius, amplitude, leg spacing and guard; show the reserved
  lanes in the M3 SVG and freeze
  them in the board geometry. Run explicit coupled critical-group trials.
  Do not approve a floorplan based only on straight-line clearance. If space
  or reference continuity is inadequate, propose authorized placement,
  corridor, outline or stackup alternatives before M3.
- [ ] Exact manufacturer/package layout consulted for critical power blocks;
  relative placement, return and thermal topology recorded. Power source/load
  scenarios and PDN budgets defined; deliberate power paths planned using
  shaped polygons as the first choice, with wide tracks for genuinely uniform
  corridors and hybrid geometry as useful. Treat minimum calculated width as
  a lower bound. Inspect free copper space and expand beneficial current paths
  without compromising reserved signal/return corridors, clearances or
  switching-node requirements. Reserve useful current-sized trunks,
  pad access and signal/return corridors before routing.
- [ ] Before combined fanout trials, record each power path's chosen polygon,
  track or hybrid representation and exact source/load/decoupling pad IDs.
  Uniform tracks require measured sufficient corridor width and rationale.
  Trial authored polygon copper with actual disposable fill for irregular or
  congested power paths; reserve it jointly with neighboring escapes. A
  nominal-width track corridor is not mandatory for a power pad. Failed
  track-only searches cannot justify rule reductions or material placement
  changes. Missing polygon verification capability blocks the affected gate.
- [ ] Discover physical routing bundles from serialized netlist endpoints and
  transformed pad geometry, including unrelated signals sharing an MCU/header
  corridor. Review actual pad order, crossings, permissible orientations and
  pin reassignment alternatives in SVG. Correct avoidable conflicts via
  approved schematic changes or poses before freezing placement; preserve
  fixed contracts/anchors and reapprove affected milestones. Retain ordered
  terminal map and corridor/escape budgets. Follow the
  [connectivity groups policy](../../kicad-layout/references/routing/connectivity-groups.md).
- [ ] Full-board SVG placement plan(s) viewed with every physical component
  shown at actual relative size and pose, real pad geometry, courtyards,
  board outline, anchors and keepouts. Reconcile reference inventory against
  schematic/board intent; show both sides if populated.
- [ ] Layer-aware routing overlays reviewed at board and cluster scale:
  connected pad escapes, planned ground/return and signal via drops,
  critical routes/loops, power trunks and general corridors. Verify actual
  available space against effective trace widths, clearances, via envelopes
  and assembly constraints. Record demand/capacity at bottlenecks and
  correct avoidable blocked escapes or oversubscribed channels. Where useful,
  declare critical-loop pad-center limits and explicitly movable groups for
  coordinated refinement. Inspect proxy metrics and the selected poses; do
  not use pad-center loop envelopes as evidence of actual copper return paths.
- [ ] Actual unrouted top/bottom renders and critical cluster close-ups
  viewed; no arbitrary packing, avoidable escapes/crossings, unacceptable
  clearances, courtyard/keepout collisions or inaccessible connectors.
  Final poses match the accepted plan; regenerate overlays after pose or
  constraint changes. Plan overlays are not production copper.
- [ ] Placement audit, mechanical-anchor comparison and schematic-to-board
  parity passed; remaining ratsnest reviewed before choosing first route.

Exit evidence: post-M2 board feasibility assessment and approved outline/
manufacturing decisions, approved anchor manifest, full-component SVG plan and
layer/cluster overlays, compact escape and corridor capacity record,
placement and cluster views, constraint bundle, net policy, audit and
parity report. List all critical
paths/groups and their acceptance constraints before the M3 review, so the
scope of M4 cannot be selected after routing. No routing before human M3
approval.

## G4. PCB routing

### G4a. Critical or scoped routing transactions (authored or experimental bounded)

- [ ] Implement necessary verified local ordinary breakout before or alongside critical copper. Protect reserved escapes and onward corridors. Re-run fanout-audit after every critical group and zone creation/modification against actual filled copper; do not accept obstructed reservations. Supply the current plan/report to checkpoint verification.

- [ ] From the accepted parent, inspect actual ratsnest and select one
  connection/group with engineering rationale, real terminal IDs and
  explicit bounded constraints/protected copper.
- [ ] Prefer atomic group checkpoints for compatible discovered bundles.
  For unsupported group geometry use coordinated subgroups or scoped
  authored geometry/checkpoints with reserved lanes and combined review.
  Do not greedily route individual group members or add unjustified skew tuning.
- [ ] For experimental bounded routing, run `route --backend bounded --checkpoint`, retain immutable parent, candidate and report.
  Explicitly authored critical power geometry needs equivalent scoped
  independent verification. Replay is reproduction, not interactive design.
- [ ] Verify actual checkpoint acceptance, no unrelated copper changes,
  no new non-open findings, no lost connectivity and intended new links.
- [ ] Open actual new-copper/layer SVG and inspect local escape, widths,
  lengths, vias, return paths, preserved plane roles and remaining ratsnest.
  Legal geometry alone is insufficient. Apply the [power-polygon policy](../../kicad-layout/references/routing/power-polygons.md): inspect native wide tracks, authored and filled polygons, necks, expansions, branches and via transitions. Prefer polygon or hybrid copper in irregular or congested space; accept uniform tracks only for sufficiently wide, reasonably uniform corridors with recorded rationale. Trial directly authored polygon copper before escalating a power-track failure. Reject avoidable pinches, width oscillations and unnecessary boundary vertices even if electrically legal. Record the engineering rationale and applicable performance evidence or pending analysis for retained significant constrictions.
- [ ] Accept or reject explicitly; correct a rejected candidate from its
  parent. For a repeated failure at the same bottleneck, measure the
  obstruction and compare with the M3 escape/corridor plan. If the available
  geometry cannot accommodate the required routes under approved constraints,
  correct minor placement refinements within delegated constraints and recheck
  affected geometry. For material placement changes, stop that branch and
  propose a revised M3 placement for human approval. Never weaken rules.
  Record concrete observations and reason for promotion before
  selecting another branch. Do not precompute an unattended full-board
  route sequence or invent review evidence.

For coordinated bundles requiring multiple supported checkpoints, retain
the bundle parent, reserved corridor and ordered terminal list; review
combined geometry and coverage before declaring the bundle complete.

Exit evidence per checkpoint: parent/candidate digest, selected branch/group,
report/review path, observed copper delta, observations, decision. Rejected
or blocked candidates remain separate.

### G4b. Critical-path routing milestone

- [ ] Fresh combined fanout-audit JSON and SVG on the exact candidate are mandatory at M4. Verify preserved deferred escape capacity and actual filled plane destinations; critical connectivity and clean DRC alone do not pass.

Route the critical set declared at G3 using G4a. Prioritize actual electrical
topology: power and switching loops, supply/return connections, RF matching
and feeds, clocks, differential groups, sensitive analog and any other
design-specific constrained connections. Only directly necessary supporting
escapes, vias and return copper belong in this phase; document them. Do not
route general ordinary nets before the critical set has passed the internal M4 gate; verified local breakout is required earlier.

- [ ] Every declared critical path/group is closed and checked against
  its electrical/geometry constraints; no unreviewed omissions.
- [ ] Check actual routed critical transmission-line geometry against the
  pre-routing synthesis, including layer reference, widths, pair gaps,
  transitions, local neckdowns, ground clearances and shortest practicable RF
  feed/matching path. Reject avoidable detours or uncontrolled geometry.
- [ ] Actual critical copper, vias, escape transitions, lengths/spacing,
  loop geometry and reference/return structures inspected in close-ups
  and layer views. Check group measurements and plane continuity as
  applicable; distinguish provisional reference copper from final fill.
- [ ] Critical power copper follows the exact manufacturer/package topology
  where applicable, or deviations are justified. Review actual source-to-load
  geometry, actual free space, retained justified constrictions, and relevant
  PDN/thermal analysis. Correct avoidable constrictions and irregular
  boundaries before promotion; missing required electrical evidence remains
  PENDING, not a geometric PASS.
- [ ] Intermediate audit and checkpoint DRC have no non-open findings or
  unsupported coverage; remaining opens belong only to explicitly deferred
  connections. Verify any provisional copper with the available checks.
- [ ] Materialize the M3 co-designed source-to-load power polygons during
  critical routing, before general GPIO. Verify selected representation,
  actual source/load/decoupling connectivity, current-sized cross-section,
  local necks and reserved neighboring escapes. Inspect true filled shapes;
  remove fully redundant same-net track skeletons and verify connection
  after refill. Record accepted native copper and clearances.
- [ ] Preserve accepted critical geometry and reference/return regions in
  subsequent routing policy, including the power polygon plus clearance
  against unrelated signal copper and vias across their layer spans.
  Use actual supported router constraints and independent filled-geometry
  comparison, not only fixed outlines. Route general signals around the
  reservation. If congestion persists, compare alternate escapes/corridors
  and explicitly negotiate a local polygon change; recheck the affected
  M4 current path before accepting it. Changes that affect accepted critical
  geometry reopen this internal milestone.
- [ ] Record critical path inventory, measurements, actual renders,
  checkpoint reports, remaining ratsnest and limitations for internal review
  and inclusion in the final package.

Exit evidence: M4 review package and recorded internal agent acceptance of
the exact critical-path revision. Proceed directly to general routing when
mandatory checks pass. Recheck the accepted critical paths after final fill
and ordinary routing.

### G4c. Complete routing gate

- [ ] If Freerouting repeatedly fails near one component, inspect actual occupied copper and compare the verified fanout plan. Correct physical obstructions by reopening affected internal stages (and M3 human approval for material placement or constraint changes). Revalidate affected critical copper and fanout before retrying. Use alternative engines only for demonstrated algorithmic limitations.

After internal M4 acceptance, use default Freerouting with explicit board intent and
protected critical nets. Retain the parent and candidate report, inspect and
correct actual routed copper, and do not silently fall back to bounded routing.
Record batch evidence instead of inventing per-branch checkpoint records.

- [ ] All required physical links closed; final audit, parity and strict
  standalone DRC passed with authoritative coverage.
- [ ] Compare final actual power fill against accepted M4 fill by net/layer.
  Inspect all new via antipads, notches, necks and removed copper; require
  evidence of the rationale and reacceptance for every negotiated change.
  Review an isolated true-scale filled-copper drawing for each power net,
  including pad/via contacts, before inspecting PDN overlays. No redundant
  track shading or unrelated net colors obscuring power shape.
- [ ] Actual final zone fill is current; final filled copper/reference
  continuity, critical groups, return paths and mechanical anchors rechecked.
  Inspect local ground connections against the actual return loops: prefer nearby
  plane access over unnecessary daisy-chaining, retaining local copper and
  distributed vias where they improve the loop. Reinspect wide power tracks and filled power polygons
  and any changed constrictions or via paths; remove newly introduced avoidable
  necks and requalify affected power paths before accepting the stage.
- [ ] Audit every via against actual solderable pad geometry, including
  footprint-integrated drills. No ordinary-pin via-in-pad; intentional IC exposed thermal-pad vias are exempt. Inspect IC exposed thermal
  pads and filled copper: solid connections, no thermal-relief spokes.
  Verify a distinct dedicated off-pad via for each ordinary physical SMD GND
  pad, with pad-to-via UUID allocation, direct copper evidence and no shared
  assignments. Check centered thermal-pad arrays, simple pad-normal escapes,
  aligned fanout and 0/45/90-degree straight geometry (or a documented
  intentional approved exception). Verify sufficient
  distributed vias for actual current/return needs. Inspect physical pad
  instances, not merely one logical pin or the connected GND net.
- [ ] Inspect and resolve every clipped or overlapping silkscreen warning
  individually; review actual top/bottom legend and pad/mask clearance.
  Move or reorient references and modify permitted legend geometry without
  losing identification. Rerun native checks; do not blanket-ignore warnings.
- [ ] Opened final board, both sides, all copper layers and critical
  close-ups. Check electrical routing geometry, reference continuity,
  assembly readability and unjustified detours/vias.
- [ ] Connector pin legends align with actual terminals and are individually
  readable outside installed bodies. Port ratings/descriptions occupy separate
  free board space; verify polarity, label association and readability at
  connector scale. No ambiguous juxtaposition with references or other labels.
- [ ] No unapproved placement/requirement changes or bypassed route checks.
  Actual route widths, clearance, via geometry/types, layer usage and
  assembly sides conform to the approved technology baseline, including
  documented exceptions.

Exit evidence: final board digest, checkpoint records, fill evidence,
audit/DRC/parity/group reports and final layer renders. Internal M5 acceptance
is required before preparing the final delivery; present the completed routed
board and M6 package together.

## G5. Reproducible native delivery

- [ ] Regeneration from source reproduces the accepted geometry and netlist,
  rather than silently selecting new routes. Confirm exact reviewed inputs.
- [ ] Native project, root/child sheets, complete local symbol/footprint
  libraries, tables, rules and selected stackup are coherent and match the
  approved technology baseline, including serialized net classes, via and
  layer rules. Record the baseline revision in the delivery record.
- [ ] Run final standalone and required independent native KiCad checks
  on the exact serialized deliverable; native ERC/DRC/parity mandatory
  for demos. All required coverage and current fills verified.
- [ ] After routing and current fill, solve the authored DC PDN intent on
  the exact final native board. Check all scenario budgets, convergence and
  fingerprints; inspect voltage drop and current-density hotspots. Revise
  copper and reverify if needed. Missing intent, failed or stale results block
  complete delivery; never invent a load or claim an unqualified pass.
- [ ] Generate and inspect actual native schematic, all PCB layers, top/bottom
  assembly and 3D renders; distinguish absent models from design defects.
- [ ] Generate the final self-contained `<stem>.review.html` after PDN and
  renders. Verify that it includes current PDN heatmaps and both 3D views,
  and review every stage. Use `kicad-scene generate delivery --force` from the
  project with its reviewed native source manifest. Missing artifacts block
  M6 readiness. See [delivery](delivery.md).
- [ ] Required manufacturing files and complete export manifest match
  the verified native project; no stale or mixed files, placeholders or
  manually assembled partial package. Use shared publication gate.
- [ ] Record remaining electrical, thermal, SI/PI, RF, EMC and physical
  qualification items separately; do not claim production readiness
  from geometric verification. Obtain explicit human M6 approval before
  publication or marking delivery complete.

Exit evidence: coherent editable native project, source and artifact identities,
strict verification reports, qualified current PDN results, viewed top/bottom
3D and layer renders, complete review HTML, applicable manufacturing inventory
and acceptance decision.
Do not publish an incomplete candidate as a completed demo.

## Working record (copy per gate, block or checkpoint)

```md
Project:
Stage / block / branch:
Source revision and parent digest:
Candidate artifact paths and digest:
Applicable skills:
Approved PCB technology baseline revision / constraint digest:

| Item | PASS / FAIL / PENDING / N/A | Evidence or reason |
| --- | --- | --- |
| G2a.1 (example; copy actual checks) | PENDING | Not reviewed |

Parallel work scopes / actual worker identifiers and results (or serial dependency/capability reason):
Integration and merged-candidate checks:
Actual viewed render paths / zoom regions:
Concrete defects observed:
Corrections and recheck results:
Unresolved items / blockers:
Agent checklist decision: PASS / FAIL / BLOCKED
Milestone state: NOT_READY / READY_FOR_REVIEW / AWAITING_HUMAN_APPROVAL / APPROVED / CHANGES_REQUESTED / REJECTED
Human decision (quote/reference to actual response):
Approved milestone and revision/digest:
Approver identity / response source:
Next allowed action:
```

Keep the record concise. No need to duplicate raw reports. Do not mark
every item PASS by default, invent findings or infer acceptance from silence.
Use the [revision-bound milestone record](../../../docs/MILESTONE-RECORD.md)
for deterministic verification of check families, artifact hashes and recorded
human decisions. The existing optional milestone-ledger implementation is a
legacy human-only gate and has not yet been migrated to internal M4/M5
acceptance or delegated placement refinements. Never fabricate a human
approval or bypass a required guard. For the isolated external-autorouter
experiment retain revision-bound native checkpoint evidence and apply this
updated review policy. Migrate the production ledger explicitly before using
it with internal M4/M5 acceptance. Preserve approved anchor, constraint and
critical-copper identities.
