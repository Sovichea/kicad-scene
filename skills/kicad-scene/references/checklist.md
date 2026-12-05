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
- For the retained demo redesign trial, stop at each major gate and present
  the actual evidence for maintainer acceptance before advancing. This
  includes the circuit, schematic, placement, completed routing and
  delivery gates. The maintainer may explicitly delegate a named gate
  for a named scope; general permission to continue the task is not
  blanket acceptance. Individual block/branch reviews remain agent-owned.
  For other projects use the declared acceptance policy, always preserving
  explicit mechanical/requirements approvals.
- Preserve accepted inputs and separate candidates. A material change
  invalidates the affected gate and dependent gates; re-review them
  against the new revision. Never relabel an old report or preview as
  evidence for a new artifact.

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
source references. Accept design intent, not a hardware qualification claim.

## G2. Schematic composition

Use the [readability reference](../../kicad-schematic/references/schematic/readability.md)
before drawing each circuit. Compose one functional block, review it,
correct it, then draw the next. Do not generate all blocks and only inspect
at the end.

### G2a. Repeat for each functional block

- [ ] Circuit topology is immediately recognizable; pins and symbol
  orientations support conventional signal and power flow.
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
block review record, maintainer decision for demo trial. No PCB placement or
routing before G2 acceptance.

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
- [ ] Actual unrouted top/bottom renders and critical cluster close-ups
  viewed; no arbitrary packing, avoidable escapes/crossings, unacceptable
  clearances, courtyard/keepout collisions or inaccessible connectors.
- [ ] Placement audit, mechanical-anchor comparison and schematic-to-board
  parity passed; remaining ratsnest reviewed before choosing first route.

Exit evidence: approved anchor manifest, placement and cluster views,
constraint bundle, net policy, audit and parity report. No routing before G3.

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
  Legal geometry alone is insufficient.
- [ ] Accept or reject explicitly; correct a rejected candidate from its
  parent. Record concrete observations and reason for promotion before
  selecting another branch. Do not precompute an unattended full-board
  route sequence or invent review evidence.

Exit evidence per checkpoint: parent/candidate digest, selected branch/group,
report/review path, observed copper delta, observations, decision. Rejected
or blocked candidates remain separate.

### G4b. Complete routing gate

- [ ] All required physical links closed; final audit, parity and strict
  standalone DRC passed with authoritative coverage.
- [ ] Actual final zone fill is current; final filled copper/reference
  continuity, critical groups, return paths and mechanical anchors rechecked.
- [ ] Opened final board, both sides, all copper layers and critical
  close-ups. Check electrical routing geometry, reference continuity,
  assembly readability and unjustified detours/vias.
- [ ] No unapproved placement/requirement changes or bypassed route checks.

Exit evidence: final board digest, checkpoint records, fill evidence,
audit/DRC/parity/group reports and final layer renders.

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
  from geometric verification. Obtain required publication approval.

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
Decision: ACCEPTED / REJECTED / BLOCKED / AWAITING_APPROVAL
Acceptance authority and exact revision (if required):
Next allowed action:
```

Keep the record concise. No need to duplicate raw reports. Do not mark
every item PASS by default, invent findings or infer acceptance from silence.
This checklist is procedural until a deterministic stage gate is implemented;
it does not itself prevent direct invocation of lower-level commands.
