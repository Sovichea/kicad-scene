# Read-only placement screening

For an actual placed `pcb-geometry/1` snapshot with approved class nominal
geometry, run:

```sh
python -m kicad_scene.routing.planning placed.json \\
  --output placement-screen.json --svg placement-screen.svg
```

The report records the exact input digest, every footprint envelope's area,
outline violations and envelope overlap flags, and candidate bundles of
two-terminal nets connecting the same physical parts. It compares physical
pad orders along the transverse axis, identifies reversals and permutations,
and reports the lower bound on a shared corridor's width using nominal
track widths and effective clearance. Missing nominal widths produce unknown
corridor estimates, not invented fabrication targets. Multi-row/tied
projections are explicitly ambiguous. The SVG shows the outline, component
envelopes, pads, keepouts and dashed bundle axes; the axes are not routed copper.

This is a pre-routing screening tool. The agent must still choose the
physical topology, establish authorized pin swaps and rotations, plan fanout,
via sites, layer transitions and obstacle-aware corridors, and obtain M3
approval. It does not establish side-aware courtyard legality or full
routability and does not automatically alter a schematic or placement.
Candidate bundles can contain electrically different nets: inspect their
requirements before submitting an atomic route group. Groups larger than
the supported 2–8-net atomic request need coordinated subgroups.

## Required tuning space

For actual timing-critical interfaces, put the net/layer-owned `tuning_windows`
in the geometry **before** candidate placement. The screen reports each
window's extra-length template capacity and overlays it in SVG. Reserve
straight access and the full tuning/guard area, not just the nominal pair
pitch. The engine preserves the reservations across automatic placement and
routing trials. See [tuning space reservations](ROUTING.md#tuning-space-reservations).
Use `critical_group_trials` (a list of explicit `pcb-route-group/1` group
objects) for critical coupled paths, with actual pad IDs, electrical gap/skew
budgets and `tuning.reservation_ids` if needed. These groups run before
ordinary trials; a missing reference plane yields `reference_pending` and
the preflight remains marginal. For same-layer interfaces with multiple
pairs, supply `critical_timing_trials` with the hierarchical `timing`
objects described in [timing groups](ROUTING.md#hierarchical-differential-timing-groups).
Reserve both single-member skew windows and shared two-conductor windows
(`partner_net`, `pair_gap_mm`) before M3. The entire interface trial is
atomic; successful tuned copper competes for space with the remaining
critical and ordinary trials. The windows alone do not establish routed
length or electrical acceptance.

## Automatic candidate generation

For explicitly unplaced inventories, use the bounded [automatic placement engine](AUTOPLACE.md) to propose candidates before preflight. It preserves mechanical anchors and consumes engineering placement intent; it does not approve M3.

## Bounded placement preflight

After M2, run the diagnostic preflight against a placed snapshot with approved
nominal geometry (`kicad-scene route --prepare` for native PCB input). The
preflight executes the existing branch, group and fanout transactions on a **private
copy**. It does not accept or write a production PCB. Successful trials reserve
real copper and via sites for subsequent trials; failed required transactions
roll back. The report includes draft group intents, actual trial results and
remaining open nets. Review the layer-separated diagnostic SVG alongside the
placement SVG. No human approval is inferred from a clean result.

```sh
python -m kicad_scene.routing.planning placed.json \
  --policy preflight-policy.json --output placement-screen.json \
  --svg placement-screen.svg --trial-svg trial-copper.svg --compare-outlines
```

Example policy (illustrative values only; replace with approved values and
actual net names, pad IDs and digest):

```json
{
  "schema": "pcb-placement-preflight/1",
  "baseline_digest": "exact placed snapshot digest",
  "allowed_layers": ["F.Cu", "B.Cu"],
  "protected_layers": ["In1.Cu", "In2.Cu"],
  "protected_nets": ["GND", "USB_DP", "USB_DM"],
  "ordinary_nets": ["P0", "P1", "P2"],
  "minimum_group_gap_mm": 0.2,
  "max_group_length_mm": 100,
  "max_trials": 32,
  "grid_mm": 0.1,
  "max_cells": 150000,
  "outline": {"mode": "unconstrained", "margin_mm": 2, "growth_mm": 4},
  "fanout": [{"pads": ["U1:1:actual-id"], "layer": "F.Cu", "target_layer": "B.Cu",
              "directions": {"U1:1:actual-id": "right"}}]
}
```

Use fixed mode for a fixed board; adjustable mode additionally requires
`maximum_bounds_mm` (xmin, ymin, xmax, ymax). Existing geometry is never shrunk.
For rectangular adjustable/unconstrained boards, the optional comparison
retests the same physical floorplan on at most two enlarged outlines. It does
not move anchors, pack an unplaced inventory, or optimize the smallest board.
A proposed expansion requires explicit mechanical approval. Custom contours
are not replaced by rectangles. A reviewed, bounded `anchor_overhangs` map
under `outline` can name specific mechanical courtyard overhang regions;
this does not exempt pads or drills from edge clearance or relax other rules. Review any remaining placement/routing
conflicts and propose authorized alternative poses or manufacturing choices;
failed bounded trials are not proofs of infeasibility.

Only fully authorized ordinary two-terminal, same-component-pair bundles with
matching unambiguous pad order, 2–8 members and compatible nominal widths are
synthesized. Preserve an aligned physical lane pitch where practical; try a
bounded compact corridor with entry anchors when necessary. The group skew
bound is the explicitly supplied geometric length budget, not an electrical
length-matching requirement. Mixed widths, reordered or multirow pads,
complex multilayer bundles and special nets require a separate engineering
plan. For ordinary mixed-width/multilayer bundles, explicitly supply
`explicit_bundles` with the nested `bundle` objects from the
[coordinated bundle schema](ROUTING.md#coordinated-mixed-dimension-ordinary-bundles).
Preflight tries each after shared fanout and before automatic planar groups,
retains complete copper only, and emits the exact draft checkpoint intent.
No fallback is inferred for special nets or ambiguous routing requirements. Fanout uses approved per-net track/via dimensions, and explicit allowed
layer/pad selections. Report unknown dimensions, do not substitute fab minima.
Each selected fanout request is one atomic allocation across its physical pads,
including mixed class dimensions. A bounded deterministic search can revisit
previously allocated launches rather than leave later pads blocked by greedy via
placement. `max_candidates` limits candidates per pad; `max_search_states`
limits the total candidate evaluations (default 1024, maximum 4096). If any
selected pad lacks nominal geometry, the entire request is untested. If no
complete allocation is found, all trial launches in that request roll back.
The direct fanout API opts into this behavior with `pad_dimensions`, a map of
exact pad IDs to `width_mm`, `diameter_mm`, and `drill_mm`; do not combine it
with scalar geometry fields. Legacy uniform requests retain their original
behavior. Shared launches currently use one source/target layer pair and
full-stack vias; they do not prove complete mixed-width bundle connectivity
or return-path integrity.
For explicitly selected critical/special branch probes, supply a `branch_trials`
list with unique `id`, exact `net` and two `terminals` pad IDs, `active_layers`,
`grid_mm`, `margin_mm`, `max_length_mm`, `max_vias` and `max_cells`. The probe
uses the actual class nominal `width_mm`, `via_diameter_mm`, `via_drill_mm`
(or explicit approved overrides). Its local search region follows the real
endpoint locations. Probe nets must not overlap ordinary groups or protected
nets. They run before fanout and ordinary group trials and consume the same
bounded trial budget. Missing dimensions or blocked probes are reported,
not silently replaced with ordinary per-net routing. See
[local placement refinement](PLACEMENT-REFINEMENT.md) for comparing candidates.
Each draft group or branch intent is bound to its private trial parent; regenerate or
revalidate against the real approved checkpoint before production routing.

`candidate_connected` means the trial has connected its actual terminals with
no baseline geometry flags; `marginal_or_untested` includes open nets, failed
trials or untested groups/branches; `geometry_conflict` indicates a baseline conflict.
None establishes native DRC, electrical or fabrication acceptance. The
original lower-bound screening report remains available without `--policy`.

### Compact-radio bundle diagnostic

On the previously generated compact-radio floorplan with three allocated MCU
fanout vias, the explicit ordinary-signal bundle connected MOSI, MISO and
SCLK to the flash using the original 0.15 mm width, 0.50 mm via diameter and
0.20 mm drill. Three branch trials added three vias and 40.74 mm of track;
the independent geometry audit reported zero findings. This is a private
geometry-only diagnostic on the existing floorplan, not native DRC or SI
qualification. A subsequent atomic bundle with an explicit CS auxiliary
branch (pull-up resistor) connected all four SPI nets, five terminal pairs,
with 64.60 mm of added track, three additional vias and zero independent
geometry findings. KiCad 10.0.8 native DRC on the exported diagnostic board
reported 217 violations (69 errors and 148 warnings) and 144 unconnected
items. No electrical violations or opens in that report mention SPI nets;
one silkscreen warning involves the CS pull-up pad. Native routing reimport
is blocked by J3's invalid or missing courtyard. These findings prevent
board-level acceptance; the rest of the board remains unrouted.

### Native placement parity

Back-side native export mirrors the front-library instance in local Y before
applying its board pose. The original packaged library is not modified. For
native-derived routing snapshots with complete footprint definitions, the
exporter compares native pad positions, copper and drill geometry, net/layer
identity and courtyards against the exact snapshot before publishing a board.
This gate does not qualify approximate authoring inventories or prove native
DRC, silkscreen, or electrical acceptance. Unsupported asymmetric back-side
primitives fail closed. On the radio SPI benchmark, the corrected export
removed all 69 native DRC errors (including 24 shorting-item findings); 100
silkscreen warnings and 144 unrelated unconnected items remain. All 214 pads
and 56 courtyards match the native-derived placement geometry. Native reimport
has no standalone geometry findings and retains all four SPI connections.
