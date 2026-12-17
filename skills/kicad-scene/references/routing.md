# PCB routing

Use a pcb-geometry/1 board, an explicit pcb-route-board/1 or pcb-route-branch/1
intent, and effective manufacturing/project constraints. See the local kit's
docs/ROUTING.md for complete schemas, API and examples. Do not route raw
native board files by assuming an unsupported native-to-authoring conversion.

Freerouting is the default for general routing after internal M4 acceptance. Install with
`kicad-scene setup`, and use `pcb-route-board/1` intent.
There is no automatic fallback. Resolve manufacturing constraints before routing.
Prepare and audit without either router. Author and verify critical copper first;
experimental bounded checkpoints require explicit `--backend bounded`.

```sh
kicad-scene route board.json --intent general-routing.json -o routed.json --report routing-report.json
```

Protect approved critical nets and copper, inspect the routed candidate and
run separate zone fill and final verification. Unsupported groups, RF and
fanout intent must not be silently discarded.

### Geometry and routing-stage evidence on the actual board

Use the supplied PCB's pads, keepouts, layers and assigned net constraints.
Before selecting any escape dimensions, record the allowed fabricated via
types: span, drill, land dimensions on the applicable layers and minimum
clearances. Dimensions that fit a different fab profile or a different IC
are not evidence for the current board. Do not treat a permitted drill as
a permitted land or a through-via as interchangeable with a microvia.

Evaluate the declared escape or bottleneck before asking the router to use
it. When a requested width or via does not fit, report the IC reference,
limiting pads or obstacle, copper layer/span, requested dimension,
geometrically available dimension and clearance shortfall when calculable.
Distinguish an impossible *tested local channel* from a search that merely
did not find a route. Call `kicad-scene escape-fit board.kicad_pcb --spec escape-fit.json` for a declared local
trace or via check. The result is diagnostic; it does not commit a routing
transaction. See [BGA escape fit](../../../docs/BGA-ESCAPE-FIT.md) for the
scenario fields and report statuses. Try another legal corridor or declared
via type if one is available; do not silently reduce a width, clearance or land, change
the manufactured via stack, or add a DRC exclusion to make routing pass.

For an explicitly reviewed cardinal front-pad row and a declared adjacent-layer
microvia, `kicad-scene escape-launch board.kicad_pcb --spec launch.json` can propose
an atomic local bank without point-by-point coordinates. It checks only four
bounded patterns. A rejected bank produces no copper; a positive proposal covers
the pad-to-handoff chain only, not destinations or return-path verification.
See [grouped BGA launch](../../../docs/BGA-ESCAPE-LAUNCH.md) for scratch output
and native acceptance requirements.

Keep the following separate in the routing evidence:

1. **Critical routes and fanout.** Check the actual pad escapes, allowed
   layer changes and pair/group dimensions. Keep the verified critical
   copper and its reference region intact while routing neighboring signals.
2. **Power polygons.** Author deliberate source-to-load shapes where
   useful, reserve the needed corridor, refill and verify connected copper
   and the narrowest part of the actual path. A broad pour is not evidence
   of delivery through a neck or a void.
3. **Power traces.** Use traces where the corridor and specified current
   and width support them, including short decoupling branches. Recheck
   power track width, transitions and connections after general routing.
4. **Ordinary signals.** Route around the verified reserves and compare
   actual connectivity, clearance, vias and unnecessary narrow jogs. Do not
   accept partial groups simply to obtain a shorter-looking route.
5. **Native review.** Verify the final candidate with original project
   rules, native refill, schematic parity and DRC. Record which stages
   actually ran, which geometries were authored versus generated, and
   whether current capacity, return paths and constrained timing were
   separately reviewed. Native connectivity or a local fit alone is not a
   board-level pass.

### Unknown RF assembly and local return reference

Before routing across an RF launch or antenna area, identify the selected
module and exact antenna/connector assembly, reference or matching-network
intent, and applicable vendor keepouts. If the supplied schematic,
footprint, BOM or assembly records leave this ambiguous, flag the missing
item and keep the RF release gate open. Do not infer an antenna footprint,
keepout or tuning from incomplete materials. Independently scoped ordinary
routing may continue without changing the unknown RF assembly or its
protected copper.

After native refill, a connected zone does not establish a local return
beneath any selected signal span. Declare the actual reference zones and
adjacent layers for critical spans, and use `kicad-scene return-path-review`
with the exact refilled board, explicit span UUIDs and refill provenance.
Review uncovered centerline intervals, plane changes and nearby return
transitions; distinguish an intent-approved discontinuity from an
unresolved one. This stored-copper witness does not establish AC return
impedance, signal integrity or RF qualification. Preserve the report and
the native DRC/parity results together. If a relevant reference or assembly
constraint cannot be verified, do not substitute whole-board connectivity
or a generic spanning copper pour for that evidence.

### End-of-route style review

After electrical closure, inspect actual native copper at true scale and run
the optional [alternating-jog review](../../../experiments/external-autorouter/ALTERNATING-JOG-AUDIT.md)
on reviewed ordinary signal nets. Exclude timing-tuned, RF, power, paired,
and protected routes. Keep a short turn if no length-neutral replacement
can be shown to fit. Route style cannot override electrical rules or
mechanical placement. Preserve the accepted route/benchmark and apply any
candidate only to a separate copy; compare fresh native DRC, schematic
parity, track delta and protected fills before accepting the change.

Experimental bounded checkpoint example for a verified manufacturing profile.
Set the variables to the actual supported manufacturer/profile for the board;
do not pick a profile simply because it was used in another example.
```sh
kicad-scene manufacturer
kicad-scene constraints board.json --manufacturer "$MANUFACTURER" --profile "$PROFILE" -o constraints.json
kicad-scene constraints board.json --manufacturer "$MANUFACTURER" --profile "$PROFILE" --check constraints.json
kicad-scene route board.json --audit --audit-review -o baseline-audit.json
# Author one explicit branch intent using the actual baseline digest and terminal IDs.
kicad-scene route board.json --backend bounded --checkpoint --intent next-branch.json --manufacturer "$MANUFACTURER" --profile "$PROFILE" -o candidate-001.json --report candidate-001-report.json --format json
```

For new designs and substantial redesigns, the [execution checklist](checklist.md)
requires human approval of placement before routing, then a separate
critical-path routing milestone before any general routing. Declare the
critical set and its constraints at placement review. The agent accepts
individual scoped transactions and the internal M4/M5 technical gates. Preserve
accepted critical copper and reference/return geometry; material changes reopen
the affected acceptance gate. Present final routing evidence with the M6 human
delivery review.

Before new routing or placement optimization, verify the approved
[mechanical anchors](../../kicad-layout/references/placement/mechanical.md).
Connectors and mounting holes are manually placed, not routing variables.
Exclude them from movable/search/trial lists, preserve their poses,
footprints and keepouts, and compare every accepted candidate to the
approved manifest. A routing deadlock does not authorize anchor movement.
For scoped existing-board repairs, preserve the source anchor geometry
and report unverified mechanical approval separately.

Read the small report before any board geometry. Specify allowed layers,
protected nets, terminal IDs, per-net widths, via budgets, search budgets and
plane intent. Resolve stale fingerprints by regenerating constraints and
intent against the actual current board, not deleting evidence. A route that
exhausts the search budget is blocked, not proven impossible.

Status: 0 accepted, 1 verification findings, 2 invalid configuration/capability,
3 partial/blocked/incomplete. Keep candidates separate. Inspect incomplete
artifacts only with explicit --allow-partial; never treat them as accepted.
Do not use --no-verify for engineering acceptance. Provisional plane geometry
is not a manufactured zone until filled and verified.

The native kernel is loaded or built on first use when possible; a slower
Python fallback is available. Discovery without --probe-routing does not build.
The experimental bounded router is not general-purpose. Declare critical differential
pairs and ordered buses using the board intent's groups list; avoid routing
P/N independently. Groups reserve copper before ordinary nets. Supply
stackup-derived track width/gap and allowed skew. Automatic shared-corridor
search is planar; explicitly supplied multilayer centerline sections support
symmetric outer-layer paired through-vias, GSSG ground returns, and
reference-plane checks. Ground-to-power transitions are not synthesized.
Before M3, reserve dimensioned, net-owned `tuning_windows` for required
length corrections. Use explicit critical-group preflight and bind production
skew tuning to approved `reservation_ids`; the legacy rectangular region is
for unguarded diagnostic use. Use native rounded accordion tuning with tangent transitions,
respecting the authorized radius, amplitude, spacing and tuning region.
Each group uses consecutive cells with uniform leg pitch, not arbitrary
straight gaps between cells. Retain electrical self-spacing and end leads.
For multiple differential pairs on a common signal layer, use the atomic
`pcb-route-timing/1` intent and `critical_timing_trials` preflight. Use
separate single-member skew and shared pair windows, match the approved
mean-length target/offset relationships, and independently remeasure both
intra-pair skew and inter-pair mismatch. Do not equate length with delay.
Preserve unused tuning lanes during general routing, and verify actual
delays, pair gap and reference coverage after fill.
Before selecting a power-routing tool or issuing a fanout request, load the
[polygon-first power copper policy](../../kicad-layout/references/routing/power-polygons.md).
Co-design shaped source/load/decoupling copper with critical escapes at M3.
Choose uniform tracks only for sufficiently wide, reasonably uniform corridors.
On a power-track failure, trial authored polygon copper with actual disposable
fill and independent connectivity/clearance checks before changing rules or
placement. Do not assume the automatic planner supports polygon generation
or arbitrary polygon path contracts. Report unsupported coverage and keep
the gate incomplete, not track-only by default.

Select dense package pads with fanout requests for staggered via escapes.
Use group-audit after final fill to recheck measured paths, paired via
symmetry and reference copper. A geometry pass is not impedance or field
simulation. Use the layout/optimizer specialists only for relevant tasks.

If an inflated group corridor is blocked at a dense pad row, choose two
clear trunk centerline access_points outside the row; the generated real
pad-to-trunk escapes must still pass the group and copper audits. Do not
relax pair spacing or silently route group members independently.

Use member escapes for explicit pad-to-trunk waypoints; escape_width_mm
may specify a justified manufacturing-compliant local neckdown without
changing trunk width. For duplicated connector pins, ESD and termination
pads use explicit same-net auxiliary pad-to-pad branches with stub length
limits, and require_all_terminals when the group must close every pad.
Branch failure rolls back the group; do not count branches as part of
the main-path skew. Check the final filled reference and native DRC.

For differential pairs, minimum gap and skew do not prove consistent
pair spacing. Optionally specify pair_spacing.max_gap_mm and
pair_spacing.max_separated_mm as engineering-derived limits; the router
and independent auditor measure main-path same-layer geometric proximity,
including escapes. Do not infer impedance or true coupling from this check.

Use placement-optimize for local pre-fill routing-aware placement.
Authorize movable SMD references and permitted grid poses or coordinated
trials; compare the unchanged control and actual routed results, not just
estimated wirelength. Preserve existing connections and protected critical
groups. Optional planar trunk_search generates endpoint/auxiliary escapes
from candidate corridors using the same kernel and full group acceptance.
Keep resolved_intent and measured reports for final group verification.
Use connected_access for branch repair through physically attached copper;
do not invent virtual pads. Final native DRC and actual filled reference
checks remain mandatory.

## Discover and route physical bundles

Follow the [connectivity groups policy](../../kicad-layout/references/routing/connectivity-groups.md).
Use the M3 inventory of ordered terminal IDs and shared corridors, including
independent signals between the same MCU and header. Route compatible
bundles atomically using the existing group checkpoint schema, or coordinate
supported subgroups/explicit geometry where the kernel cannot handle a whole
bundle. Reserve lanes for remaining members and review combined geometry.
Do not introduce artificial timing or skew targets. If arbitrary pin order
or a frozen pose obstructs routing, return to the approved change process
rather than silently swapping nets, moving anchors or routing greedily.

## Required checkpoint workflow

Set routing intent to the approved project general signal trace width,
clearance, permitted local neckdowns, standard via diameter/drill/types and
layer permissions from the [PCB technology baseline](pcb-baseline.md).
A tool default or manufacturer floor is not a design target. For
impedance-controlled traces, use the width and spacing determined for
the actual approved stackup and routing geometry. Carry explicit electrical,
fabrication and project constraints into the checkpoint. Verify actual
candidate geometry against the baseline; do not silently reduce dimensions
or change process to recover routing.

Give each GND pin its own nearby via to the ground plane or reference
layer. Use a short, direct connection from the pad to its via, and
reserve that space during placement. Add vias for an individual pin
when its return path requires higher transient current. A plated
through-hole GND pin with a verified direct plane connection provides
its own interlayer return. In review, verify the per-pin attachments
and actual contact with the filled ground copper.

For critical-path work or scoped repairs, explicitly select the experimental
bounded backend if its constraints fit, or author the critical geometry directly
and verify it independently. Use the following review loop for bounded
transactions; Freerouting is the default for general routing after internal M4 acceptance.

1. Audit the current board with `--audit --audit-review`; inspect its initial layer/ratsnest SVG and record the digest and approved mechanical anchors.
2. Select the next branch or atomic group. Specify real pad IDs, justified
   widths, layer/via budgets, bounded search region and protected copper.
3. Run `route --backend bounded --checkpoint` into a new immutable candidate path. Do not
   request `--fill`, `--allow-partial` or `--no-verify` in checkpoint mode.
4. Read the returned report **and inspect the review SVG** (each physical
   layer is shown, new copper highlighted, unassigned ratsnest dashed).
   Review added/removed segments, lengths, via access, possible future
   crossings, power/return paths and electrical/assembly constraints.
   A potential crossing is advisory, not a hard routing obstacle.
   For all power paths apply the [power copper policy](../../kicad-layout/references/routing/power-polygons.md). Prefer shaped polygons first; accept uniform tracks only where measured free space is sufficient for the required width, recording the reason. Use hybrid geometry where useful. Trial a polygon before treating a failed uniform-track search as a physical bottleneck. Inspect actual free space, native tracks and authored/filled boundaries; reject avoidable necks and width oscillations, not only DRC violations. Retain necessary constrictions with documented engineering rationale and applicable qualification.
5. Accept only a good engineering result, not merely a legal route. If the
   route is poor, keep the same parent checkpoint, revise region, permitted
   layers, launch/escape, priorities, justified costs or explicitly
   authorized flexible component positions and try again. Do not relax
   requirements or move mechanical anchors. Bound alternatives (for example
   three per local problem); use a bounded tool-invocation timeout where available. Diagnose a blocked or timed-out search rather than launching an unattended long run.
6. Promote only the reviewed candidate to the next baseline; retain the
   parent and report for rollback. Recalculate the remaining ratsnest and
   decide the next connection **after** review, not in advance for the
   entire board. Never invoke checkpoint routing in an unattended loop.
7. At completion create/fill actual planes; independently recheck all
   groups and final reference copper, strict full DRC, physical connectivity,
   schematic parity, native project/export and applicable electrical gates.

Example using the existing branch schema, an explicit baseline_digest
from `route --audit`, and the actual profile and stackup:

```sh
kicad-scene route current.json --audit --audit-review -o current-audit.json
kicad-scene route current.json --backend bounded --checkpoint --intent next-branch.json \
  --manufacturer jlcpcb --profile <actual-profile> --stackup <actual-stackup> \
  -o candidate-001.json --report candidate-001-report.json --format json
```

On success: `checkpoint-accepted`, exit 0, candidate JSON and
`candidate-001.review.svg`. The report includes exact delta, before/after
length and vias, actual remaining connected groups, MST-style ratsnest
vectors, sheet instances where present and possible crossings of new
copper. This is **not** final routing acceptance. Only DRC-OPEN findings
are deferred; shorts, non-open DRC findings, lost connections, changed
unrelated copper and incomplete coverage still reject the checkpoint.
Failure does not publish a candidate. Each output/report/review path
must be new. A rebuild uses the existing `pcb-route-intent/1` schema
and exactly two pads on that net; otherwise retry from a retained parent
or use a scoped, independently audited repair. Do not route paired nets
independently.

For one atomic ordered group, use `pcb-route-group/1` with the exact
input baseline_digest, optional constraints_fingerprint, explicit
protected_nets/protected_layers and a `group` object with the existing
ordered group specification (members, width, gap, skew, layers, escapes,
optional sections and reference). The independent group geometry audit
runs before checkpoint verification. Unresolved reference coverage is
reported as pending intermediate evidence; final reference recheck
after real fill is mandatory. Keep the original group spec and report.
Pre-fill only: do not use stale filled copper as final reference evidence.

Checkpoint routing does not implement autonomous scheduling, global
congestion optimization, general push-and-shove or a wall-clock guarantee.
The agent owns review, alternative selection, rollback and promotion.

### Fanout gates and physical obstruction recovery

Use `fanout-audit` on the exact candidate before M3 and after every M4 critical group or filled-zone edit. Ordinary local breakout may precede critical routing; protect deferred signal corridors. M4 requires fresh passing evidence. Repeated concentrated M5 failures call for physical inspection and reopening affected stages, not repeated router changes. Freerouting remains the default.
