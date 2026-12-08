# Engineering-intent-driven automatic placement

The first placement candidate generator accepts an unrouted `pcb-geometry/1`
physical inventory with exact pad/courtyard geometry and a digest-bound policy.
Explicitly movable source poses are footprint templates only; they are not
obstacles or preferred placement coordinates. Anchors are preserved verbatim.
This is a bounded diagnostic design aid, not M3 acceptance or a universal placer.

```sh
python -m kicad_scene.routing.autoplace inventory.json \
  --policy placement-policy.json --candidate candidate.json \
  --report placement-report.json --svg placement.svg --trial-svg trial.svg
```

Omit `--trial-svg` if the policy does not contain `preflight`. The command
never modifies its inputs or writes an approved native board. Outputs must
not exist. A blocked search writes the report and returns exit status 2.

## Intent

Example structure (illustrative numbers and identifiers, not defaults or
approved values for any particular PCB):

```json
{
  "schema": "pcb-autoplace/1",
  "baseline_digest": "exact inventory digest",
  "anchors": ["J1"],
  "movable": {"U1": {"angles": [0, 90, 180, 270]}, "C1": {"angles": [0, 90]}},
  "clusters": [{"root": "U1", "members": ["U1", "C1"], "bounds_mm": [5, 5, 25, 20]}],
  "cluster_nets": ["CLK", "VDD_LOCAL"],
  "net_weights": {"GND": 0.1, "CLK": 4},
  "critical_links": [{"pads": ["U1:1:actual-id", "C1:1:actual-id"], "max_distance_mm": 3, "weight": 2}],
  "placement_keepouts": [{"sides": ["F.Cu"], "shape": {"kind": "rect", "bounds": [25, 2, 30, 10]}}],
  "grid_mm": 1,
  "courtyard_gap_mm": 0.5,
  "outline_margin_mm": 0.5,
  "beam_width": 4,
  "max_pose_evaluations": 50000,
  "max_grid_poses_per_part": 4096,
  "routing_candidates": 3
}
```

Classify every component exactly once. Locked footprints must be anchors.
An unlocked component with drilled pads requires `allow_drilled: true` in
its individual movable specification, including thermal-via footprints.
Allowed angles are absolute and differ from the template by cardinal
rotations. No layer swaps, pin reassignment, outline changes or fabrication
changes occur. Optional per-component `region_mm` restricts the origin
search, while cluster `bounds_mm` contains the entire courtyard. Provide
body keepouts independently of copper keepouts. An approved mechanical
anchor with an intentional courtyard overhang can be declared using a named,
bounded region, for example `"anchor_overhangs": {"J1": {"kind": "rect",
"bounds": [10, 30, 15, 31]}}`. The excess courtyard must fit in that exact
region; arbitrary/movable-component exceptions are rejected. This does not
waive pad or drill edge rules, courtyard collisions, or mechanical approval.
The preflight receives the same explicit allowance and reports the actual
permitted overhang area.

Explicit `cluster_nets` yield candidate connected component clusters; choose
which nets matter rather than treating every ground rail as a functional
cluster. Author engineering clusters and roots separately. Critical pad
links have mandatory center-distance limits (not a trace-length or loop-area
proof), and weights are engineering intent, not inferred from names.

Optional `critical_loops` declare ordered actual pad IDs (3–32 distinct IDs
per loop, up to 32 loops), a unique `id`, `max_perimeter_mm`, `max_area_mm2`,
and optional nonnegative `weight`. The agent explicitly identifies the
forward and return terminals, including relevant component internal legs.
The engine checks the closed pad-center chord length and the convex hull
area of those centers when every terminal has been placed. These geometric
proxies are not actual copper loop length, physical return-current area,
loop inductance or electrical verification. The SVG labels dashed proxies;
reports retain the measured values and declared ceilings. For critical loops
that require actual routes and reference continuity, perform independent
engineering verification on the final copper.

## Search and evidence

The engine starts from anchors, orders movable components using cluster
roots and critical connectivity, and enumerates bounded legal poses using
existing rigid transformations. It applies real courtyard, pad clearance,
board-edge, hole spacing, placement keepout and critical-pair checks. A
bounded beam retains alternatives using explicit critical-loop proxy scores, critical pad distances, simple
bundle-order inversion counts and weighted net bounding-box spans. Board
area is not an objective. The independent strict geometry audit filters
complete candidates. Through-hole slot and native angle metadata follow
rotations. Candidate JSON preserves the input inventory and net assignments.

An optional `preflight` object contains the policy from
[PLACEMENT-SCREEN.md](PLACEMENT-SCREEN.md), without a baseline digest (the
engine binds that field to each exact candidate). Evaluate a bounded number
of complete candidates using private group/fanout trials; select by actual
connectivity, trial geometry status and via count before surrogate score.
Review candidate placement SVG, optional private copper SVG, report and
unresolved paths. Output candidate geometry is unrouted, including when
private trial copper connects all supported groups. Regenerate production
routing intents against the actual M3-approved snapshot.

## Initial acceptance and limits

Regression tests cover overlapped placeholder inventories, fixed anchors,
permitted reversal of pad order, independent strict audit, explicit drilled
rotation, cluster regions, keepouts, critical distances, search budgets,
explicit anchor courtyard overhangs with strict copper edge checks, and
private group routing. The first synthetic three-net bundle is completely
connected in the diagnostic route without committing trial copper.

The four-demo diagnostic benchmark obtained complete physical placement
candidates for all four supplied demo inventories (using explicitly movable
source geometry as templates). Every recorded fixed anchor was preserved.
The sensor filter also passed a private full-board routing trial using its
existing demo intent. These are search results, not M3 approval.

| Demo | Footprints | Placement grid | Pose evaluations | Routing evidence |
| --- | ---: | ---: | ---: | --- |
| Sensor filter | 5 | 2 mm | 1,610 | 7/7 links joined; zero geometry findings |
| Buck converter | 14 | 3 mm | 4,262 | Not yet qualified |
| UNO-compatible | 54 | 6 mm | 63,161 | Not yet qualified |
| Compact radio | 56 | 3 mm | 41,608 | Not yet qualified |

The UNO trial took 39.52 seconds; the radio trial took 51.2 seconds on the
local test environment. These are coarse placement grids for the benchmark,
not universal placement rules. Earlier UNO and radio searches timed out. The
radio policy used a hypothetical, explicitly bounded J2 courtyard overhang
allowance (11.28 mm² actual excess), for diagnostic purposes only. Mechanical
approval is still required on a production design. Demo generation used the
provided snapshot and catalog, not a complete fresh checkout of current
remote main. Buck, radio and UNO full-board routing, native DRC and electrical
qualification (including loop geometry, thermal, SI and RF) remain open.
Some legacy demo geometries lack approved nominal class bundles; do not
invent routing values to fill gaps.

The [local placement refinement stage](PLACEMENT-REFINEMENT.md) now provides
bounded coarse-to-fine candidate improvement driven by actual private route
trials. Next acceptance work includes actual routed current-loop/return
geometry, non-rigid coordinated refinement, complete per-board engineering
policies and full routing evidence. The initial placement engine is a diagnostic
capability; passing all four placement searches does not close the milestone.
A blocked search is not proof of infeasibility; present alternative regions,
orientations, grids or approved larger outlines. Do not publish a placement
as M3-approved without independent engineering checks and human approval.
