# Bounded production routing

Use a pcb-geometry/1 board, an explicit pcb-route-board/1 or pcb-route-branch/1
intent, and effective manufacturing/project constraints. See the checkout's
docs/ROUTING.md for complete schemas, API and examples. Do not route raw
native board files by assuming an unsupported native-to-authoring conversion.

Example for a verified four-layer FR4 profile (select the actual profile):
```sh
kicad-scene manufacturer
kicad-scene constraints board.json --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed -o constraints.json
kicad-scene constraints board.json --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --check constraints.json
kicad-scene route board.json --intent routing-intent.json --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --fill -o routed.json --report route-report.json --format json
```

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
The router is bounded, not general-purpose. Declare critical differential
pairs and ordered buses using the board intent's groups list; avoid routing
P/N independently. Groups reserve copper before ordinary nets. Supply
stackup-derived track width/gap and allowed skew. Automatic shared-corridor
search is planar; explicitly supplied multilayer centerline sections support
symmetric outer-layer paired through-vias, GSSG ground returns, and
reference-plane checks. Ground-to-power transitions are not synthesized.
Use an explicit tuning region to enable bounded length detours; select
dense package pads with fanout requests for staggered via escapes.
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
