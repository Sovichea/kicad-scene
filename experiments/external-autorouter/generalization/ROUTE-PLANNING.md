# Reference-informed agent-guided routing

Status: agreed workflow direction after F1; F2 execution and acceptance are
pending. This guidance supersedes F1's proposed exchange-only follow-up. It
does not claim a new routed result.

## Objective

Test whether an engineering agent can plan a target-specific route from
observed professional layout practices and delegate geometric pathfinding to
existing routing tools. Do not build a new router or an electrical solver.
The agent owns engineering decisions; catalog evidence informs those
decisions rather than dictating the target.

## Before routing a functional group

1. Inspect target schematic topology, actual footprints/pin functions,
   unrouted connections, existing copper/fills, mechanical constraints,
   manufacturing rules and allowed layers. Identify immutable requirements,
   critical routes and negotiable copper.
2. Pin the current reference catalog revision, catalog ID and package ID.
   Use the existing lazy Catalog reader and upstream
   [retrieval workflow](https://github.com/Sovichea/kicad-scene-reference/blob/main/docs/AGENT-RETRIEVAL.md).
   Search by function/topology first, then package, layer count, via
   technology and relevant mechanical constraints. Compare multiple
   applicable references when available. An exact MCU match is useful, not
   mandatory for a transferable functional routing practice.
3. Inspect actual selected reference placement and routing artifacts:
   pads, tracks, branches, widths, vias and layer spans, power/ground
   polygons and their fills, and stackup where available. Render and review
   local geometry and relevant wider corridors. Distinguish observations
   from inferences and manufacturer-validated guidance. Metrics such as
   route stretch, via counts and adjacent-plane coverage are descriptive,
   not proof of electrical quality.
4. Assess compatibility. Record accepted and rejected practices and target
   adaptations, including restrictions on redistribution. If no compatible
   example is found, document queries, rejection reasons and applicable
   manufacturer or engineering guidance. Do not force a pattern into every net.
5. Make a concrete target plan: ordered functional groups, escape direction
   and layer allocation, reserved corridors, critical branches, via sites
   and spacing, return connectivity, protected regions and negotiable
   blockers. Record an annotated target geometry view and actionable input
   to the chosen execution tool. General router settings alone are not
   agent-guided routing.

## Execution and review

Use existing kicad-scene routing and geometry helpers and external
Freerouting/FastRoute executables as appropriate. Author necessary critical
segments, escape stubs, vias or geometric guidance. Delegate bounded tasks
with explicit scope and allowed layers. Where a backend cannot represent a
constraint, declare the limitation and use an independent gate or a
different execution path. Never assume unsupported waypoints, keepouts or
custom-rule translation work. A group may contain several ordinary nets
when the agent has planned their shared routing resource.
After the critical paths, establish power polygons and review their actual
filled shapes before delegating GPIO. Encode accepted polygon plus clearance
reservations, including via spans/antipads, in the bounded router task.
Check post-refill copper against the accepted geometry and reject unplanned
intrusions. Try alternate ordinary signal escapes first; negotiate local
polygon changes only for a demonstrated bottleneck and reaccept the affected
power path. Delete tracks fully replaced by the polygon after verifying
connectivity. Show separate actual power-fill views for visual bottleneck
review. See the [power copper policy](../../../../skills/kicad-layout/references/routing/power-polygons.md).

Inspect actual output, refill copper zones, check full-board connectivity,
schematic parity, native rules, target via spacing and protected intent.
Check that power/ground connectivity and required corridors survive refill,
not just outlines or track identity. If unsuccessful, identify the physical
blocker and revise the plan, including rip-up of negotiable copper where
justified, from an immutable parent. Do not repeat unattended batch runs or
silently relax requirements. Compare relevant group quality metrics only
among acceptable candidates. Commit and push each completed checkpoint,
including rejected ones. Preserve restricted source geometry locally.

## F2 scope and acceptance

Start from F1's original compact-radio baseline, not either rejected
candidate. Use its source routing policy and existing manufacturer-based
layout as target context. Inspect the current catalog for applicable
four-layer QFN/RF and comparable MCU-to-connector escape, power-plane and
signal-corridor arrangements, not just exact EFR32 part matches. Do not
conflate unrelated RF topologies. First choose a small coherent GPIO group
after inspecting target geometry. Preserve RF, oscillator, SPI and other
critical routing and existing mechanical/assembly constraints. Use an
agent-authored corridor/escape plan and bounded geometric routing task.
Review before expanding scope. No new opens or rule violations, no new
via-spacing failures, no loss of protected connectivity; disclose inherited
findings. Report inability to retrieve current catalog data if encountered.

For this historical F2 trial, stop after a bounded accepted group or an explained rejected checkpoint. For a new board with approved placement, internal groups are not human stopping points: continue through the complete routing workflow, committing and pushing each checkpoint. Escalate material placement/requirement changes or genuine blockers, then deliver one consolidated completed-board review.
Electrical simulation is not an acceptance prerequisite; targeted
post-layout analysis belongs after routing when justified. Keep production
code and main isolated pending explicit promotion.

## Evidence to record

- Target revision, board hash, actual group and parent checkpoint.
- Catalog revision/ID/package ID, search terms, selected and rejected board
  and pattern IDs, artifact digests and inspected geometry.
- Observed practices and target-specific adaptations, review image and
  rationale. Include fallback if no suitable reference exists.
- Plan, authored geometry, router scope/settings, immutable versus
  negotiable geometry, candidate results, acceptance gate and decision.
- Reproduction commands, source/output checksums, tests, limitations,
  commit and verified remote branch head.

Reference catalog methods:
[Agent retrieval](https://github.com/Sovichea/kicad-scene-reference/blob/main/docs/AGENT-RETRIEVAL.md),
[routing and metrics](https://github.com/Sovichea/kicad-scene-reference/blob/main/docs/ROUTING-AND-METRICS.md),
[optimizer findings](https://github.com/Sovichea/kicad-scene-reference/blob/main/docs/OPTIMIZER-FINDINGS.md).
Guidance inspected at reference commit
`2d8bf94ee2e8ce9b8dffe72c4ff7414b171726e2`; use the current pinned catalog
for each actual experiment.
