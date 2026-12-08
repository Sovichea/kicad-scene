# Tuning

## Engineering practice
Tune electrical delay by group using layer propagation, package and via effects; avoid dense self-coupled meanders.

Identify whether the requirement is intra-pair skew, pair-to-pair delay,
clock/data group matching, or absolute flight time. Source tolerances from the
interface and actual stackup. Do not tune signals solely because they are fast
or share a net class. Preserve pair width, spacing, coupling, symmetry and
reference continuity; compensate local breakout/bend skew where appropriate.

Reserve tuning space **before M3 placement approval**, not after the ordinary
routes occupy the board. Estimate the added-length deficit and uncertainty
from the intended full path, package delays, layer velocities and transitions.
Plan accessible straight segments, rounded accordion meanders with tangent entry/exit, bend radius,
amplitude, straight lead spacing, guard to adjacent signals and the reference-plane
corridor. Use actual native arc objects rather than 45-degree detours or
faceted approximations. Generate one consecutive accordion train per tuning
group, with no additional straight spacing between cells. Maintain equal
leg pitch at upper and lower crests; intrinsic flat crests are allowed for
the rounded rectangular geometry, and merge into semicircles at maximum
radius where applicable. Reserve straight lead space only at the two ends.
Maintain engineering-derived self-spacing and guards. Measure arc length,
not the endpoint chord. Budget both
possible shorter members where the correction direction is uncertain. For
pair-to-pair/group matching, reserve space for a coupled pair or bundle path;
do not substitute separate dense uncoupled meanders. Show the dimensioned
windows and remaining routes together in the layer-specific SVG. Prefer
moderate distributed corrections when the interface benefits, rather than
unnecessary dense serpentine runs. Reopen placement or propose a larger
outline/alternative topology if needed instead of shrinking electrical gaps.

For current engine use, declare `tuning_windows` in `pcb-geometry/1`, and
reference their IDs in group tuning intent. See [routing tuning reservations](../../../../docs/ROUTING.md#tuning-space-reservations).
Use `pcb-route-timing/1` for geometric matching of several same-layer,
two-terminal pairs, with explicit intra-pair skew and inter-pair target/offset
constraints. Reserve single-member skew lanes separately from shared coupled
windows. Inspect actual selected native arc paths and remeasure the complete
timing group after final fill. See [hierarchical timing groups](../../../../docs/ROUTING.md#hierarchical-differential-timing-groups).
The current engine does not synthesize layer-dependent electrical delay,
package/via delay or electromagnetic coupling. Use an explicit engineering
plan and verified native tuning for unsupported corrections.

## Experimental autonomous timing-bundle proposal

For compatible coplanar ordered differential timing groups, prefer the
shared-bundle proposal interface documented in
[ROUTING.md](../../../../docs/ROUTING.md#experimental-ordered-timing-bundles).
Supply the unrouted geometry, engineering timing/pair constraints, and the
approved routing region. Let the optimizer discover the shared route and
native arc locations; do not prescribe bend waypoints, cell counts,
orientations or per-pair tuning rectangles just to make a benchmark pass.
A manual reference is a feasibility witness only, not an autonomous result.

```sh
python -m kicad_scene.routing.timing_bundle baseline.json intent.json routed.json report.json
```

Review `resolved_timing`, physical copper, actual tuning windows (including
rotated windows), and region/geometry/timing audits before authorizing any
proposed reservations or committing routes through the milestone workflow.
A blocked proposal is not proof of infeasibility; report the search limits,
revisit placement or authorized space with approval, and keep the baseline
unchanged. Do not reduce radius or clearance constraints to hide a failure.
Prefer one consecutive coupled train per pair. The optimizer may reserve the
coupled train before placing its skew correction; the original skew constraint
must pass on the complete result. Distributed compensation is a bounded
fallback, not a request for the agent to manually fragment a train.
An optional `max_partition_states` policy enables deterministic ordered
sub-bundle alternate-bend search without manual waypoints. Treat a blocked
result as a bounded search failure. Inner BGA fanout, branch/rejoin topology
and coordinated multilayer routing remain unsupported. A split-decision
report is evidence of the search outcome, not proof of geometric necessity.

## Inspection and acceptance
Review the planned and actual tuning geometry: reserved versus used area,
extra length, spacing/coupling, transitions, remaining skew and reference
coverage. Do not count an empty rectangle as successful length tuning.
Check timing and native time-domain tuning with actual stackup. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Equal physical length is not equal electrical delay. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [S](https://www.ti.com/lit/an/spraar7j/spraar7j.pdf)
- [K](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [P](https://www.analog.com/en/resources/app-notes/an-136.html)
