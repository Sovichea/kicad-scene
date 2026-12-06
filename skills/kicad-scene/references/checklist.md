# Engineering execution checklist

Use this checklist with the [design guide](design.md), the applicable
engineering specialists and the actual installed capabilities. This is a
stage-transition protocol, not a replacement for their technical guidance.
It applies equally to every agent and model.

## Operating rules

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
  while any mandatory item is FAIL or PENDING. Diagnostic work does not
  promote a candidate.
- For visual checks, open the actual render at sheet/board scale and at
  each relevant block/cluster scale. Record specific observations and
  corrections. Creating an image, reading a file name or counting
  warnings is not viewing it. If image inspection is unavailable, the
  visual gate remains PENDING.
- Automated results and engineering/visual judgment are separate checks.
  Never infer readability from ERC, quality from DRC, or hardware
  qualification from either. Do not lower engineering requirements just
  to pass a checker. If a bounded repair fails, report the exact blocker.
- Human milestone approval is mandatory for new designs and substantial
  redesigns, not just the demo trial. The agent may accept individual
  functional blocks and bounded route transactions after checks, but may
  never approve its own milestone. General authorization to do the design,
  "continue", silence, a clean report or an agent's recommendation is not
  approval of an identified milestone revision.
- At a milestone, stop after preparing the review package, set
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
specific failed checks, attempted corrections and evidence. Request human
input only for a genuine decision, missing requirement, approval or blocker;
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
| M4 Completed critical-path routing | G4b | General/noncritical routing |
| M5 Completed PCB routing | G4c | Final native delivery |
| M6 Final delivery | G5 | Publication or acceptance as complete |

Before G3, obtain explicit human approval of mechanical anchors, or preserve
a reference whose applicable geometry has already been explicitly approved.
For a small board on which all routes are critical, M4 and M5 may be
presented together only after both gates are satisfied; the human must
explicitly approve both. A design with no special critical structures must
still present its critical-path classification and reference/return plan
at M4, with justified N/A items, before general routing. Major milestones
are not optional based on board size. The human can review a milestone
without authorizing hardware manufacture.

### Milestone review package

Present the stage name, candidate revision/digest, completed checklist with
actual evidence, unresolved limitations, concise engineering rationale,
actual native/scene renders at a useful scale, and the next action that
approval authorizes. Include relevant detailed close-ups and report links.
For M4 present each declared critical path/group, its geometry and local
return/reference structure, measurements and applicable group checks,
remaining opens and protected copper. Give a precise decision request:
approve milestone and revision, request changes, or reject.
Do not ask the human to perform the agent's routine checks in lieu of
completing them.

## G0. Preparation

- [ ] Scope, baseline, requested deliverables and allowed changes recorded.
- [ ] Read applicable skills/references; identify relevant checks for this design.
- [ ] Exercise actual tool and catalog access; confirm version, renderer,
  authoring API and verification capabilities. Distinguish detection from
  execution. Identify any mandatory unavailable capability.

Exit evidence: scope, baseline and capability record.

## G1. Electrical intent

- [ ] Requirements, interfaces, supply ranges, operating modes and limits
  stated; open assumptions do not invalidate the proposed circuit.
- [ ] Exact parts, datasheet pin functions, footprints and pin/pad mapping
  verified; intentional no-connects justified.
- [ ] Power tree, signal direction and critical functional circuits defined.
- [ ] Critical component values and operating margins calculated or justified
  against relevant sources; required protection, decoupling, clock and
  interface provisions checked.
- [ ] Explicit net/pin intent and unresolved qualification requirements recorded.

Exit evidence: circuit intent, power/interface summary, calculations and
source references. M1 requires human approval of design intent, not a hardware
qualification claim.

## G2. Schematic composition

Use the [readability reference](../../kicad-schematic/references/schematic/readability.md)
before drawing each circuit. Compose one functional block, review it,
correct it, then draw the next. Do not generate all blocks and only inspect
at the end.

### G2a. Repeat for each functional block

- [ ] Circuit topology is immediately recognizable; pins and symbol
  orientations support conventional signal and power flow.
- [ ] Custom multiplexed-pin symbols show both canonical pin identity and
  selected, verified peripheral function for every assigned functional pin;
  physical numbers remain visible. Check against device pin-mux sources and
  design intent; inspect each actual rendered unit for legible pin names,
  adequate body width and absence of collisions. Generic GPIO/NC pins may
  retain canonical names. Do not substitute external net labels for names.
- [ ] Local connections use short orthogonal wires and aligned endpoints;
  parallel branches share rails and junctions. Labels are meaningful
  interfaces, not substitutes for local wiring.
- [ ] Start passive-to-passive free wire spans around one to two 50 mil
  intervals where practical; justify longer runs by actual geometry.
- [ ] Appropriate power/ground symbols and intentional label scopes used.
  Oscillators, reset, feedback, bypass and other local networks are visibly
  associated with the circuitry they serve.
- [ ] Actual transformed bodies, pins, labels, reference/value fields and
  wires have been visually inspected. Fields are adjacent to their own
  bodies, upright, compact and readable; no collisions, misleading
  association, unrelated body crossings or ambiguous junctions.
- [ ] Rendered this exact block; opened and inspected it at readable scale;
  fixed visible defects and re-rendered any changed block.

Exit evidence per block: render path, concrete observations, corrections
or justified exceptions and PASS/FAIL/PENDING decision.

### G2b. Complete schematic gate

- [ ] Appropriate paper size/hierarchy; coherent block arrangement, compact
  circuitry and intentional inter-block whitespace; all sheet interfaces
  and instance paths correct. No oversized sheet used to hide poor layout.
- [ ] Opened each actual complete sheet and reviewed at page and block scale.
  No clipped/overlapping fields, wires, labels, titles or sheet boundaries;
  actual native plots when available show every intended wire and symbol.
- [ ] Independent serialized netlist agrees with G1 pin/net intent including
  intentional no-connects and hierarchy. Strict standalone ERC passed.
- [ ] Native load/ERC/netlist verification passed when required; report
  unavailable checks explicitly. For the demo trial native checks are required.
- [ ] Present actual schematic render(s) and concrete review findings,
  not a schematic illustration, metric-only summary or link-only substitute.

Exit evidence: reviewed sheets and close-ups, ERC and parity/netlist reports,
block review record and explicit human M2 approval of the reviewed schematic.
No PCB placement or routing before G2/M2 acceptance.

## G3. PCB placement

- [ ] Board outline, connector/mounting poses, access/mating datums and
  keepouts explicitly approved or preserved from the approved reference;
  anchor manifest recorded and fixed. A fixed flag is not approval.
- [ ] Exact physical footprints, orientation, pin mapping and intended
  fabrication profile/stackup verified; constraint fingerprint recorded.
- [ ] Critical component clusters placed using actual pin locations,
  decoupling loops, power/feedback paths, RF/clock/pair geometry,
  signal/return paths, thermal and assembly needs.
- [ ] Per-net width, layers, via policy, reference planes and relevant
  impedance/length/group constraints justified; plane roles protected.
- [ ] Exact manufacturer/package layout consulted for critical power blocks;
  relative placement, return and thermal topology recorded. Power source/load
  scenarios and PDN budgets defined; deliberate shaped power routes planned
  instead of relying on incidental fill. Reserve useful current-sized trunks,
  pad access and signal/return corridors before routing.
- [ ] Actual unrouted top/bottom renders and critical cluster close-ups
  viewed; no arbitrary packing, avoidable escapes/crossings, unacceptable
  clearances, courtyard/keepout collisions or inaccessible connectors.
- [ ] Placement audit, mechanical-anchor comparison and schematic-to-board
  parity passed; remaining ratsnest reviewed before choosing first route.

Exit evidence: approved anchor manifest, placement and cluster views,
constraint bundle, net policy, audit and parity report. List all critical
paths/groups and their acceptance constraints before the M3 review, so the
scope of M4 cannot be selected after routing. No routing before human M3
approval.

## G4. PCB routing

### G4a. Repeat for each branch or atomic group

- [ ] From the accepted parent, inspect actual ratsnest and select one
  connection/group with engineering rationale, real terminal IDs and
  explicit bounded constraints/protected copper.
- [ ] Run one checkpoint, retain immutable parent, candidate and report.
  Explicitly authored critical power geometry needs equivalent scoped
  independent verification. Replay is reproduction, not interactive design.
- [ ] Verify actual checkpoint acceptance, no unrelated copper changes,
  no new non-open findings, no lost connectivity and intended new links.
- [ ] Open actual new-copper/layer SVG and inspect local escape, widths,
  lengths, vias, return paths, preserved plane roles and remaining ratsnest.
  Legal geometry alone is insufficient. Apply the [power-polygon policy](../../kicad-layout/references/routing/power-polygons.md): inspect authored and filled necks, expansions, branches and via transitions. Reject avoidable pinches, width oscillations and unnecessary boundary vertices even if electrically legal. Record the engineering rationale and applicable performance evidence or pending analysis for retained significant constrictions.
- [ ] Accept or reject explicitly; correct a rejected candidate from its
  parent. Record concrete observations and reason for promotion before
  selecting another branch. Do not precompute an unattended full-board
  route sequence or invent review evidence.

Exit evidence per checkpoint: parent/candidate digest, selected branch/group,
report/review path, observed copper delta, observations, decision. Rejected
or blocked candidates remain separate.

### G4b. Critical-path routing milestone

Route the critical set declared at G3 using G4a. Prioritize actual electrical
topology: power and switching loops, supply/return connections, RF matching
and feeds, clocks, differential groups, sensitive analog and any other
design-specific constrained connections. Only directly necessary supporting
escapes, vias and return copper belong in this phase; document them. Do not
route ordinary nets to fill time while the critical milestone is unapproved.

- [ ] Every declared critical path/group is closed and checked against
  its electrical/geometry constraints; no unreviewed omissions.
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
- [ ] Preserve accepted critical geometry and reference/return regions in
  subsequent routing policy; changes that affect them reopen this milestone.
- [ ] Present critical path inventory, measurements, actual renders,
  checkpoint reports, remaining ratsnest and limitations to the human.

Exit evidence: M4 review package and explicit human approval of the exact
critical-path revision. No general routing before approval. Recheck the
approved critical paths after final fill and ordinary routing.

### G4c. Complete routing gate

- [ ] All required physical links closed; final audit, parity and strict
  standalone DRC passed with authoritative coverage.
- [ ] Actual final zone fill is current; final filled copper/reference
  continuity, critical groups, return paths and mechanical anchors rechecked.
  Inspect local ground connections against the actual return loops: prefer nearby
  plane access over unnecessary daisy-chaining, retaining local copper and
  distributed vias where they improve the loop. Reinspect filled power polygons
  and any changed constrictions or via paths; remove newly introduced avoidable
  necks and requalify affected power paths before accepting the stage.
- [ ] Opened final board, both sides, all copper layers and critical
  close-ups. Check electrical routing geometry, reference continuity,
  assembly readability and unjustified detours/vias.
- [ ] Connector pin legends align with actual terminals and are individually
  readable outside installed bodies. Port ratings/descriptions occupy separate
  free board space; verify polarity, label association and readability at
  connector scale. No ambiguous juxtaposition with references or other labels.
- [ ] No unapproved placement/requirement changes or bypassed route checks.

Exit evidence: final board digest, checkpoint records, fill evidence,
audit/DRC/parity/group reports and final layer renders. Human M5 approval
required before final delivery.

## G5. Reproducible native delivery

- [ ] Regeneration from source reproduces the accepted geometry and netlist,
  rather than silently selecting new routes. Confirm exact reviewed inputs.
- [ ] Native project, root/child sheets, complete local symbol/footprint
  libraries, tables, rules and selected stackup are coherent.
- [ ] Run final standalone and required independent native KiCad checks
  on the exact serialized deliverable; native ERC/DRC/parity mandatory
  for demos. All required coverage and current fills verified.
- [ ] Inspect actual native schematic, PCB layers and assembly renders
  (3D when required); distinguish absent models from design defects.
- [ ] Required manufacturing files and complete export manifest match
  the verified native project; no stale or mixed files, placeholders or
  manually assembled partial package. Use shared publication gate.
- [ ] Record remaining electrical, thermal, SI/PI, RF, EMC and physical
  qualification items separately; do not claim production readiness
  from geometric verification. Obtain explicit human M6 approval before
  publication or marking delivery complete.

Exit evidence: coherent package, source and artifact identities, native
reports, viewed renders, manufacturing inventory and acceptance decision.
Do not publish an incomplete candidate as a completed demo.

## Working record (copy per gate, block or checkpoint)

```md
Project:
Stage / block / branch:
Source revision and parent digest:
Candidate artifact paths and digest:
Applicable skills:

| Item | PASS / FAIL / PENDING / N/A | Evidence or reason |
| --- | --- | --- |
| G2a.1 (example; copy actual checks) | PENDING | Not reviewed |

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
This checklist is procedural until a deterministic stage gate is implemented;
it does not itself prevent direct invocation of lower-level commands.
