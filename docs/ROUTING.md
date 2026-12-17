# PCB routing: Freerouting and experimental bounded routing

Freerouting is the default general-routing engine for `pcb-geometry/1` boards.
The deterministic bounded branch router is retained as an experimental opt-in.
Engineering policy stays in explicit routing intent; manufacturing limits come
from the same constraint bundle used by DRC. Neither backend replaces
engineering review or milestone approval.


## Installation

The default router is a separately installed Freerouting executable. The
optional bounded kernel and existing Python routing APIs retain their prior
behavior; `route_board()` specifically remains the bounded planner, not a
backend dispatcher.

Core review, ERC, DRC, zone filling and native export require Shapely and
NumPy. The experimental bounded router uses the same NumPy runtime plus an optional native kernel:

```bash
pip install "kicad-scene[routing]"
```

For a source checkout:

```bash
pip install -e ".[routing]"
```

The `[routing]` extra is an explicit capability marker; NumPy is already
required by Shapely 2. The native kernel is the optional build artifact. If no
compiler is available, the Python fallback is used. A broken NumPy installation
prevents core geometry operations as well as routing; `kernel_info()` reports
the capability state so the failure is explicit rather than silently accepted.

## Default Freerouting backend

Use the default for general routing after critical-path routing and internal M4 acceptance.
Review the routed candidate before accepting it; do not bypass milestones.
`--backend freerouting` is equivalent to omitting the backend. Missing binaries,
unsupported intents and failed routing do not trigger a bounded fallback.
`--prepare` and `--audit` work without either router. No KiCad installation, Java Python binding, HTTP service or
bundled router binary is required. The normal repository toolchain installer
installs the pinned Freerouting 2.6.0 release alongside other tools.

```sh
python tools/em_toolchain.py install --profile routing --yes
python tools/em_toolchain.py doctor --profile routing
kicad-scene capabilities --format json
kicad-scene route project.kicad_pro --prepare -o placement.json
kicad-scene route placement.json --intent batch-intent.json \
  --freerouting-timeout 300 \
  -o routed.json --report route-report.json
```

The installer verifies the release archive SHA-256 and keeps its managed
installation under `outputs/toolchain/freerouting/2.6.0`. Linux x86-64 uses
an AppImage; Windows x64 uses administrative MSI extraction (no global install).
Windows extraction and routing require validation on Windows. For other platforms,
provide a trusted executable launcher for Freerouting 2.6 manually.

The `routing` profile is also included through `electronics` (and `pcb`,
`all` and the default toolchain install). To install offline, place the exact
release asset under `outputs/toolchain/cache/` and run
`python tools/em_toolchain.py install --profile routing --offline --yes`.
To remove managed versions, run
`python tools/em_toolchain.py uninstall --tool freerouting`.

Discovery order is `--freerouting`, `KICAD_SCENE_FREEROUTING`, the managed
installation, then `freerouting` on PATH or supported Windows vendor locations.
For an alternate installation root, set `KICAD_SCENE_TOOLCHAIN_ROOT` for both
installer and runtime (or use installer `--root` and set the variable at runtime).
Discovery never launches or downloads the executable. AppImages run with extraction mode
so FUSE is not required. Headless execution, one optimizer thread, temporary
XDG directories, telemetry opt-out flags and a process timeout are used.
The external executable is still trusted code, not a security sandbox.
A clean router log does not authorize copper on a protected plane, different
track widths, or changes to existing copper. The import guard checks these
constraints separately and identifies the affected net and location for new
illegal tracks or vias. A routing projection made with `--prepare` normally
discards cached native fills; the batch adapter refuses to silently omit any
refillable zone declared protected by net or layer. A protected-plane run
needs actual accepted fill geometry in its input, not only zone outlines.
Use an independently verified native refill before preparing a stored-fill
snapshot. On a signal-bearing layer, route intentional source-to-load
power copper before ordinary signal routing. The active layer stays
routable outside the protected copper. The existing no-new-via behavior
remains the default for active-layer protected fills. After native
materialization, refill a copy, compare the actual protected copper,
and rerun native DRC and schematic parity.

Example batch intent (engineering values are illustrative, not manufacturing
requirements):

```json
{
  "schema": "pcb-route-board/1",
  "defaults": {
    "active_layers": ["F.Cu", "B.Cu"],
    "width_mm": 0.2,
    "via_diameter_mm": 0.5,
    "via_drill_mm": 0.25,
    "max_vias": 8,
    "max_length_mm": 200
  },
  "protected_nets": [],
  "protected_layers": [],
  "max_passes": 20
}
```

The adapter uses the canonical geometry snapshot and constraint bundle. It
exports a temporary Specctra DSN with per-class clearance and explicit
mixed-class maxima, an inset
outline, pad shapes, keepouts, per-net width and through-via sizes. Geometry
uses micrometres in DSN and 0.1 µm session resolution with inverted Y. Existing
tracks and vias are exported as protected and must be returned with matching
geometry; their original records are kept unchanged. Protected nets must already
be connected. Imported copper is checked against the per-net width, active
layers, via size, via count and added length budgets. All vias traverse the
entire stack, so no new via is accepted across a protected layer. Placement,
net assignments and other board data are never imported from SES. The candidate
then passes independent connectivity/geometry audit and authoritative standalone
DRC, including regeneration of supported refillable zones. A router success
message alone cannot accept a board.

### Opt-in local power reservations

Prepare the independently refilled native input using
`kicad-scene route board.kicad_pcb --prepare --preserve-fill -o input.json`.
In the batch intent, put the intentional rail in `protected_nets` and add
`"reserve_power_regions": ["<regions[].id from input.json>"]`. Use the exact
region IDs, including the layer suffix for a multilayer native zone.
Only named regions on protected nets with stored fill qualify. Do not select
incidental power pour as a substitute for a planned source-to-load path.

The adapter reserves local track clearance on the region's layer and a
through-via exclusion across the stack. Imports independently check the
new copper against the actual stored fill. All active-layer protected fills
must be explicitly reserved to permit new vias; a fully protected
layer still blocks new through-vias. For these layers, plan transitions
during the critical-routing phase and retain the existing ground returns.
The search projection conservatively closes zone holes; negotiate a
better signal route or deliberately reshape and reverify power when needed.

Do not treat the search reservation as final power acceptance. Refill a copy
and run native DRC, parity and any declared minimum-width check afterward.
See [power-path acceptance](../experiments/external-autorouter/ZONE-REFILL-AUDIT.md).

### Native test pads and pour-only rule areas

On a fixed native layout, first review any bodyless test pad without a
courtyard. For reviewed references only, repeat
`--native-bare-testpad TP1` with `route --prepare` (one option per reference).
The adapter uses the existing round pad copper as its routing-only envelope
and fixes the placement. It does not add a native courtyard, grant placement
approval, or relax the default rejection of unsupported footprint envelopes.

A native rule area prohibiting only copper pour is carried separately from
track/via keepouts. It remains a refill exclusion but does not become a
fictitious Freerouting track obstacle. Other unsupported partial
combinations still fail closed. Verify the unchanged native rule and any
refilled copper when reviewing the final candidate.

Current scope and fail-closed limitations:

- Two or more copper layers; all unprotected nets share the active layer set.
- Single-layer SMD and full-stack plated round-drill or enclosed plated-slot
  pads; a via-only keepout preserves the physical slot drill spacing. Netless
  copper and drills are conservative keepout obstacles. Convex pad polygons
  remain convex after micrometre quantization; exact native geometry remains
  subject to independent audit.
- Protected layers are excluded from per-net signal routing; layers with
  actual protected plane copper are exported as power layers. Router fanout and automatic neckdown are disabled; new vias across
  protected layers are rejected even if the external router ignores its setting.
  Existing materialized fanout is checked again after session import.
- No board holes or multipart inset boundaries,
  blind/buried vias, provisional/solid regions, or plane creation. Ordinary
  unfilled, unreserved zones are retained and refilled for verification.
  Actual stored/generated fills on protected nets and protected layers are
  supported as immutable plane copper with their holes, never just outlines.
  The router cannot edit these fills; exact original polygons remain
  authoritative. New through-vias near shared-layer fills require the
  explicit local reservations above.
- Group, RF and explicit fanout intents are rejected. Bounded-router priority,
  costs, grid, margins, repair and lookahead are not translated. Via/length
  budgets are checked per net for newly added copper after routing, not search
  constraints. If the result changes or coalesces existing segments it can be
  rejected even when geometrically equivalent. These restrictions are not DRC
  waivers.
- New output/report paths are required. `--checkpoint`, `--no-verify`,
  `--fill`, and bounded-kernel options are incompatible. `--allow-partial`
  explicitly permits an incomplete candidate for inspection, not acceptance.
  Run the normal `fill`, strict verification and native interoperability
  checks before final delivery.

Freerouting CLI and exchange reference: [official CLI documentation](https://github.com/freerouting/freerouting/blob/master/docs/command_line_arguments.md)
and [KiCad integration](https://freerouting.org/freerouting/using-with-kicad).
See [validation](VALIDATION.md#freerouting-batch-adapter) for reproducible tests.

For scoped restoration, protected nets use separate Freerouting classes
excluded from autorouting. Their existing copper remains in the search
and must survive the session import. An existing straight segment whose
endpoints collapse at the DSN micrometre grid remains in the source
and final verification, and is listed in the search projection report.
Existing arcs require a backend that understands curves; this adapter
does not substitute chords for approved copper.

## Experimental bounded kernel packaging

The compiled kernel is `src/kicad_scene/routing/corridor.cpp`. Loading tries,
in order:

1. an explicit `--kernel` path or `KICAD_SCENE_ROUTING_KERNEL`;
2. a packaged native library under `kicad_scene/routing/_native/`;
3. a source build in a user cache, using `c++`, `g++` or `clang++`;
4. an equivalent pure-Python search.

Windows source builds use `g++` or `clang++` with static runtime linkage.
Linux and macOS use the system C++ compiler. No native binary is downloaded at
runtime. Set `KICAD_SCENE_DISABLE_ROUTING_BUILD=1` to force the Python fallback,
or `KICAD_SCENE_ROUTING_CACHE` to change the cache directory.

The Python fallback is useful for small fixtures and machines without a
compiler. It is materially slower on large boards. `kernel_info()` reports the
selected backend, path, diagnostics and whether the fallback is active.

## Constraints

Routing never invents manufacturing limits. The CLI resolves the project,
manufacturer, profile and stackup through `constraint_bundle`, applies the
effective layer and net values, and records the bundle fingerprint on the
board. Stale board, bundle or intent fingerprints are rejected. Conditional
rules that cannot be represented by a compact search value use a conservative
effective value and remain subject to authoritative DRC acceptance.

## Prepare an existing native board

```sh
kicad-scene route project.kicad_pro --prepare -o placement.json \
  --manufacturer jlcpcb --profile YOUR_PROFILE --stackup YOUR_STACKUP
kicad-scene route placement.json --audit --audit-review -o placement-audit.json
```

Preparation is read-only and requires a new output path. It preserves board-space
pad/courtyard geometry, component poses and locks, pad mask apertures and margins,
straight and circular-arc tracks, full-stack vias, and project/manufacturer rule inputs. The
`project_context` snapshot keeps independent DRC consistent in temporary
checkpoint directories. Do not edit that context to weaken a requirement;
regenerate the snapshot after changing the native project, rules or dataset.
External manufacturer datasets must remain accessible at the recorded path.
Previously recorded fingerprints may be stale after upgrading the resolver.

Preparation is a routing adapter, not a native-project exporter. It does not
preserve silkscreen or 3D graphics in the routing representation. It rejects
unsupported native features (including offset drills, blind/buried
vias, net ties, copper graphics, footprint-local zones, partial keepouts,
invalid/multipart courtyards). Imported zones are refillable: preparation keeps
their outlines and rules, discards derived stored fills, and regenerates actual
conducting islands for the audit and each authoritative checkpoint. Search
ignores refillable outlines unless `reserve_outline: true` is explicitly set
on a region to reserve its space (for example, a protected shaped supply).
This reservation does not change electrical connectivity. Through vias may
pass through refillable reference planes; the regenerated clearance openings,
plane connectivity and all non-open DRC findings remain checkpoint gates.
Protected layers still prohibit authored signal tracks. Existing explicit
solid/provisional region records retain their previous search semantics.
Mask-specific constraints are
checked by authoritative DRC; candidate search may still propose a route that
fails those checks. Native interoperability verification remains separate.



For a fixed-placement repair, `route --prepare` can project embedded
KiCad through-10.0 rule areas that prohibit tracks, vias, pads and pours.
It preserves the original PCB, uses board-space coordinates for their
straight contours, and conservatively encloses a native full-circle
contour. Keepout ownership and any footprint restriction stay in the
snapshot; placement search refuses to move an owner or approximate
footprint placement rules. Active placement rules, other curved
contours and newer footprint-affine formats still fail closed. The
approximation is a routing search boundary, not a replacement for the
native rule or native DRC.

## Board intent

```json
{
  "schema": "pcb-route-board/1",
  "planes": {"GND": "In1.Cu"},
  "defaults": {
    "active_layers": ["F.Cu", "B.Cu"],
    "width_mm": 0.2,
    "grid_mm": 0.1,
    "max_length_mm": 100,
    "via_diameter_mm": 0.6,
    "via_drill_mm": 0.3,
    "max_vias": 4,
    "max_cells": 500000,
    "costs": {
      "layer_weights": [1, 1],
      "via": 28,
      "secondary_via_extra": 12,
      "bend": 5,
      "extra_turn": 3
    }
  },
  "nets": {
    "RF_N": {"active_layers": ["F.Cu"], "max_vias": 0},
    "PAVDD": {"width_mm": 0.5}
  },
  "priority": ["RF_P", "RF_N", "RESET"],
  "protected_nets": [],
  "protected_layers": [],
  "rf_nets": ["RF_P", "RF_N", "HF_I", "HF_O"],
  "max_passes": 4
}
```

`planes` are provisional routing obstacles and become production zone fills only
after `--fill` or a separate `fill` operation. `baseline_digest` and
`constraints_fingerprint` are optional in a hand-written intent; the CLI fills
them from the loaded board and bundle. A mismatched fingerprint is rejected.

Older research intents with only `rfNets`, `planes` and `routePriority` are
rejected. The compact-radio generator now writes a separate explicit
`routing-intent.json`. Design-specific widths, layers, via limits and costs
remain in that demo configuration, not in the routing engine.

## Experimental bounded incremental routing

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

### Coordinated mixed-dimension ordinary bundles

Use `pcb-route-bundle/1` for an explicitly authorized ordinary bundle that
cannot use the uniform-width coupled `pcb-route-group/1` corridor. It is
an add-only atomic checkpoint, with a shared rectangular search region,
per-member nominal dimensions (or explicit approved overrides), allowed
layer alternatives and aggregate via/search budgets. Search reconsiders
member order and layer alternatives on private copper; only a complete
bundle survives. This does not guarantee parallelism, matched length,
controlled impedance, return-via topology or reference continuity. Do not
use this schema for differential pairs or other coupled SI requirements.
Unsupported constraint fields are rejected, not ignored.

```json
{
  "schema": "pcb-route-bundle/1",
  "baseline_digest": "exact current board digest",
  "protected_nets": ["GND"],
  "protected_layers": ["In1.Cu"],
  "bundle": {
    "id": "header-bundle",
    "allowed_layers": ["F.Cu", "B.Cu"],
    "region_mm": [10, 10, 30, 25],
    "grid_mm": 0.1,
    "max_cells": 50000,
    "max_search_states": 16,
    "max_added_vias": 4,
    "members": [
      {"net": "P0", "terminals": ["U1:1:actual-id", "J1:1:actual-id"],
       "layer_options": [["F.Cu"], ["F.Cu", "B.Cu"]],
       "max_length_mm": 30, "max_vias": 2},
      {"net": "P1", "terminals": ["U1:2:actual-id", "J1:2:actual-id"],
       "layer_options": [["F.Cu", "B.Cu"]],
       "max_length_mm": 30, "max_vias": 2}
    ]
  }
}
```

Use real canonical net/pad IDs, exact bounds and approved budgets. A member
may name `access_vias` mapping its terminal pad ID to an existing physically
attached via ID. Up to 16 distinct nets, 32 total terminal pairs and one to
six explicit active-layer alternatives per member are supported. For a net
with a pull-up or other additional terminal, supply an optional `auxiliary`
array of real terminal pairs, e.g. `[["U1:4:actual-id", "R2:1:actual-id"]]`.
The explicit pairs must form a connected graph spanning every pad on that
net. All its branches share the member's aggregate added-length and via
budgets, and every selected pair must be physically connected before the
atomic bundle can succeed. The report distinguishes completed members from
completed branches and includes branch indices.
Full-stack vias obey fabrication and copper clearance on every layer; the
protected layer policy forbids new track routing there, not drilled vias
through the stack. Length and via budgets measure newly added copper;
previous fanout is preserved and separately counted. The result records
attempts, rejected alternatives, selected member order and actual copper
IDs. Budget exhaustion returns the unchanged parent. The checkpoint runs
independent non-open DRC, connectivity and milestone guards as usual.

Checkpoint routing does not implement autonomous scheduling, global
congestion optimization, general push-and-shove or a wall-clock guarantee.
The agent owns review, alternative selection, rollback and promotion.

## Branch intent

```json
{
  "schema": "pcb-route-branch/1",
  "baseline_digest": "<board sha256>",
  "net": "data",
  "terminals": ["X0:pad", "X1:pad"],
  "active_layers": ["F.Cu", "B.Cu"],
  "protected_layers": [],
  "protected_nets": ["GND"],
  "width_mm": 0.2,
  "grid_mm": 0.1,
  "max_length_mm": 100,
  "via_diameter_mm": 0.6,
  "via_drill_mm": 0.3,
  "max_vias": 4,
  "max_cells": 500000,
  "region_mm": [0, 0, 50, 30],
  "costs": {
    "layer_weights": [1, 1],
    "via": 30,
    "secondary_via_extra": 12,
    "bend": 5,
    "extra_turn": 3
  }
}
```

## CLI

Experimental bounded whole-board routing (for the default, see above):

```bash
kicad-scene route board.json --backend bounded \
  --intent board-intent.json \
  --manufacturer jlcpcb \
  --profile fr4-4l-o1-i0.5-standard-color-routed \
  --fill \
  -o routed.json \
  --report routing-report.json \
  --format json
```

Experimental bounded single transaction:

```bash
kicad-scene route board.json --backend bounded \
  --intent branch-intent.json \
  -o candidate.json \
  --report branch-report.json \
  --format json
```

Independent geometry audit:

```bash
kicad-scene route board.json --audit -o audit.json
```

Set each footprint's mounting side with `parts[].layer` (`F.Cu` or
`B.Cu`). Legacy entries without a layer default to `F.Cu`. The
courtyard audit compares footprints on the same side. Copper and drill
clearance checks still use the actual pad layers and hole geometry.

The output board is not written unless the candidate is accepted, or
`--allow-partial` is passed for inspection. The input is never overwritten.
`--no-verify` skips authoritative DRC and is intended only for diagnostics.

Exit codes:

| code | meaning |
| ---: | --- |
| 0 | accepted route and clean authoritative verification |
| 1 | candidate rejected by verification or findings remain |
| 2 | invalid input, configuration or missing routing capability |
| 3 | partial, blocked or incomplete result |

## Python API

```python
from kicad_scene import constraint_bundle
from kicad_scene.routing import (
    apply, load_kernel, normalize_board_intent, route_board, verify_candidate,
)

board, bundle = constraint_bundle.load_context(
    "board.json", manufacturer_name="jlcpcb",
    profile_id="fr4-4l-o1-i0.5-standard-color-routed",
)
constrained = apply(board, bundle)
policy = normalize_board_intent(constrained, intent, bundle, constrained["constraints"])
routed, report = route_board(constrained, policy, load_kernel())
verification = verify_candidate(routed, board)
```

`route_two_terminal` and `evaluate` provide the branch transaction API.
`kernel_info()` reports whether the compiled or Python kernel is active.

## Acceptance semantics

A transaction is not successful merely because a path was found. Inference
uses the fast routing audit; accepted candidates are then checked by the
production DRC engine. Unconnected nets, shorts, new findings and incomplete
rule coverage prevent acceptance. Provisional planes must be filled or verified
before they are presented as final copper.

## Supported scope

- two-terminal and multi-terminal branch transactions;
- protected nets and layers;
- explicit active-layer selection;
- track width, clearance, via geometry, hole clearance and edge clearance;
- maximum via count, path length and search cells;
- baseline fingerprints and deterministic candidate selection;
- bounded retries, alternative ordering and local rip-up;
- provisional plane generation.

Not supported: comprehensive autorouting, automatic multilayer group corridor
search, unrestricted length tuning, advanced HDI, blind/buried approval, impedance
synthesis or electromagnetic qualification.

## Ordered signal groups

Add `groups` to a `pcb-route-board/1` intent. Each member identifies a net and
two physical pad IDs. A group reserves copper before normal net routing;
all members are emitted together, or none are. Order in the member list
defines the lateral order (negative to positive offset relative to travel).

```json
{
  "id": "ETH_TX",
  "members": [
    {"net": "ETH_TX_P", "from": "U1:1:0", "to": "J1:1:0"},
    {"net": "ETH_TX_N", "from": "U1:2:0", "to": "J1:2:0"}
  ],
  "width_mm": 0.15,
  "gap_mm": 0.15,
  "max_skew_mm": 0.5,
  "allowed_layers": ["F.Cu"],
  "grid_mm": 0.1,
  "max_cells": 250000
}
```

Width and gap are engineer-selected from the actual stackup. The automatic
single-layer search inflates obstacles for the entire group and uses the
existing kernel. Explicit sections can supply `points` (centerline
waypoints) on named layers instead; endpoints are connected to offset paths
by straight local fanout. Group spacing, skew, connectivity and geometry
are checked before committing; blocked groups do not fall back silently to
independent net routing. All pads on grouped nets must ultimately be
connected (additional branches may be seeded in input). One group per net.
Optional bounded local skew tuning uses approved `tuning.reservation_ids`,
`max_amplitude_mm`, `min_leg_mm`, `max_attempts` (total cell budget, 1–64), optional `min_radius_mm`
and optional `layer`. Legacy `tuning.region_mm` remains for unguarded
diagnostics. Use native rounded accordion meanders (including semicircular cells) with tangent entry/exit on shorter members, preserving
the requested minimum spacing and independently
audited connectivity. If no legal correction exists, the whole group
remains blocked. The caller can also improve explicit centerline waypoints.
Track spacing is minimum copper spacing, not full coupled-length/maximum
gap qualification.

### Tuning space reservations

For required tuning, freeze `tuning_windows` on the actual `pcb-geometry/1`
placement snapshot before M3. Each rectangle reserves a single named signal
lane on a specified layer. Example values are illustrative, not defaults:

```json
{"tuning_windows": [{"id":"RX_N_trim", "net":"RX_N", "layer":"F.Cu",
  "bounds_mm":[20,12,30,16], "axis":"x", "width_mm":0.15,
  "amplitude_mm":1.5, "min_leg_mm":0.5, "self_gap_mm":0.3,
  "guard_mm":0.2, "required_extra_mm":1.0}]}
```

The usable run and transverse span subtract guard and half trace width on
both sides. Use a common rounded rectangular centerline primitive. Optional
`leg_separation_mm` (B) and `corner_radius_ratio` (k, greater than zero and at
most one) define the shape at the allowed maximum amplitude A. The default
B=A and k=1 preserves the original semicircular behavior. For example,
A=1.0 mm, B=0.8 mm, k=1 gives radius 0.4 mm and a semicircular crest with
straight side legs. A lower radius ratio can retain a flat crest as well.
These are illustrative dimensions, not electrical defaults.

The radius is `r=k*min(A,B)/2`; the cell spans `B+2*r` and adds
`2*A-(8-2*pi)*r` of geometric length. Native quarter-circle arcs join the
straight portions tangentially. When B=2*r, the crest becomes one true
180-degree arc. When A=B=2*r, both legs disappear and the cell is fully
semicircular. No chamfered or faceted tuning is generated. The tuner solves
for the required amplitude up to its approved maximum, rather than forcing
unneeded length or shrinking below the approved minimum radius. The same
primitive determines reservation capacity. A tuning group is one consecutive
accordion train, not isolated cells separated by additional straight track.
Every adjacent leg has centerline pitch B, including at the upper crests.
For N cells the complete span is `(2*N-1)*B+2*r`, and added length is
`N*(2*A-(8-2*pi)*r)`. At maximum radius with B=2*r, both upper and lower
crests are semicircles; otherwise any straight crest is intrinsic to the
chosen B and radius, not an extra inter-cell gap. `min_leg_mm` applies only
at the two outer leads. Self-spacing and electrical guards remain required.
The bounded tuner tries increasing cell counts with uniform amplitude to
fit a complete correction on one straight run in one reserved lane; it does
not insert disconnected partial trains to consume a remaining deficit.
It does not yet optimize the joint choice of leg pitch, radius and window
allocation across multiple lanes.
Optional `min_radius_mm` constrains the radius of actual arcs. Select it from
the interface/stackup policy; the geometric floor for a reserved cell is
half the sum of trace width and self-spacing. Shape parameters belong to
the approved window, not a later route override. Unguarded legacy diagnostic
regions may supply the optional shape parameters directly in `tuning`.
Reject inadequate capacity, overlaps, invalid clearance guards or
out-of-board windows. The model is a template budget, **not** the actual
routed length, electrical delay, or proof of accessible entry/exit.

Placement and routing protect declared windows. Same-side outer-layer
courtyards, all pads/regions and foreign signal copper on the reserved layer,
and drilled holes through the window are excluded. An owner track may use
its lane; other layers are not globally blocked. Keep the reference plane
continuous and use the existing group reference checks after final fill.
The independent geometry audit rejects occupancy violations. Placement and
checkpoint SVGs show translucent reserved rectangles, not copper. M3 freezes
the exact window declarations, with owners in the critical net scope.

A coupled group can refer to reserved windows as follows:

```json
{"tuning":{"reservation_ids":["RX_N_trim"], "max_amplitude_mm":1.5,
  "min_leg_mm":0.5, "max_attempts":4, "layer":"F.Cu"}}
```

The bounded skew tuner selects a straight owner segment crossing an eligible
window on the correct axis/layer, keeps the detour inside the guard, checks
spacing to existing owner copper, and records the reservation ID and actual
added length. If skew cannot be met, roll back the group. A reservation is
not a demand to add length when the skew already meets intent. Do not add
unjustified meanders. The existing pair-spacing and reference gates still
apply. Native circular arcs use the optional `mid` coordinate on a
`pcb-geometry/1` track, meaning the actual arc midpoint between `a` and `b`.
Measure analytical arc length, not the endpoint chord. Copper predicates
use bounded tessellation; native export writes true KiCad `(arc ...)`
objects and native preparation preserves their geometry. Independent group
audit checks arc tangency, authorized region and minimum bend radius. Do not
replace tuning arcs with 45-degree traces or a chain of line segments.
For same-layer differential timing groups, use the hierarchical checkpoint below.
Electrical delay synthesis and self-coupling models are not implemented. Do not
infer a universal length target or tolerance.

Use `critical_group_trials` in placement preflight to test actual coupled
routing/tuning before ordinary routes; missing reference fill is explicitly
reported as pending, not acceptance. These reservations are internal planning
metadata, not native KiCad net-specific rule areas or native tuning profiles.
Retain the approved JSON artifact alongside native delivery; reapply and audit
it when importing a natively edited PCB. Native geometry parity and timing
qualification are independent requirements.

For explicit outer-layer transitions, declare, for example:

```json
{
  "allowed_layers": ["F.Cu", "B.Cu"],
  "sections": [
    {"layer": "F.Cu", "points": [[10,10],[20,10]]},
    {"layer": "B.Cu", "points": [[20,10],[30,10]]}
  ],
  "transitions": {
    "type": "through", "max_transitions": 1,
    "diameter_mm": 0.45, "drill_mm": 0.2,
    "pitch_mm": 0.65, "ground_spacing_mm": 0.65,
    "taper_mm": 1.5, "return_topology": "GSSG"
  },
  "reference": {
    "net": "GND",
    "layers": {"F.Cu": "In1.Cu", "B.Cu": "In2.Cu"},
    "max_uncovered_mm": 1.0
  }
}
```

This is an example of **two actual ground references**, not permission to
use a power plane as GND. Supply the real stackup, real ground regions and
justified projection tolerance. Both signal vias use the same dimensions,
lateral pitch and layer sequence; symmetric GSSG vias and taper geometry are
generated atomically. Only outer-to-outer full through vias are supported
(no unused barrel; equal vertical lengths). Reference projection and ground
return land contact are checked after plane creation, and again after final
fill if requested. Provisional evidence is not final fill evidence. A
ground-to-power transition requiring a capacitor, arbitrary inner-layer
transitions, antipad synthesis and transition impedance modeling are not
implemented and must not be inferred from a geometric pass.

Set `repair_budget` (0–32, default 8) to bound blocker trials. Repair now
handles multiple open nets, retaining only strictly improving candidates
with no connectivity regression or new geometry findings. Source, RF,
protected and grouped nets are not ripped up. It is still local bounded
one-blocker recovery, not a global negotiated-congestion solver.


## Hierarchical differential timing groups

`pcb-route-timing/1` atomically routes 2–8 distinct two-terminal differential
pairs and geometrically matches their mean P/N path lengths, after independent
intra-pair skew correction. This first implementation requires a common signal
layer, unrouted member nets, no auxiliary branches or layer transitions, and
an explicit `pair_spacing` maximum gap/separated-length budget per pair.
Do not equate the geometric result with electrical delay, impedance, package
flight time or eye-diagram acceptance. Source actual tolerances and timing
relationships from the interface, transceivers, PHY and stackup; not every
Ethernet or LVDS interface requires equal pair lengths.

For each coupled correction, reserve one **shared** tuning window with the
existing fields plus `partner_net` (the other conductor) and `pair_gap_mm`
(the same edge gap as the pair's `gap_mm`). The original `net` identifies
one conductor. Width remains the width of one trace. Amplitude and leg
separation refer to the shared centerline. The capacity calculation includes
both conductors, the offset radii and guards; neither member may lose its
reserved space to other signals. Use separate single-net windows for local
P/N skew. The group `tuning.reservation_ids` lists the approved windows for
both operations. Example coupled window (illustrative dimensions):

```json
{"id":"DATA_pair_trim","net":"DATA_P","partner_net":"DATA_N",
 "pair_gap_mm":0.35,"layer":"F.Cu","bounds_mm":[3,12,18,18],
 "axis":"x","width_mm":0.15,"amplitude_mm":2.2,"leg_separation_mm":1.4,
 "min_radius_mm":0.15,"min_leg_mm":0.3,"self_gap_mm":0.15,
 "guard_mm":0.15,"required_extra_mm":3.0}
```

The timing checkpoint uses the same baseline digest and protection fields
as other routing checkpoints. Its `timing` object has a unique `id`,
`max_inter_skew_mm`, `max_search_states` (1–256, default 64), an optional
`target_length_mm`, and `pairs`, a list of objects containing a complete
`group` (the existing two-member group specification) and optional signed
`offset_mm` relative to the common target. The engine chooses the longest
initial mean length minus its offset if no explicit target is supplied.
It verifies both the max difference among adjusted means and each adjusted
mean's absolute difference from the common target against the inter-pair
limit. An explicit target cannot shorten already-routed paths. A target or
offset is a geometric length requirement, not an inferred protocol delay.

For each deficient pair, the bounded search enumerates consecutive-cell
counts and positions on overlapping straight, nominal-gap portions of the
pair. Both paths are exact offsets of one native circular-arc centerline,
so curvature radii differ but the net added lengths agree. The inner radius
and self-spacing constrain the center radius; every candidate must pass
actual copper geometry, path connectivity, pair gap/separation and skew
checks. The search backtracks coupled alternatives across pairs, preserves
previously connected paths, and rolls back the entire interface if the
specified timing constraints cannot be met. It does not yet backtrack the
initial pair-routing order, split a coupled correction across multiple
windows, jointly optimize leg pitch/radius, or synthesize multilayer delay.
A blocked bounded search is not proof of infeasibility.

Use `critical_timing_trials` in placement preflight with a list of `timing`
objects. Scoped bounded routing uses `kicad-scene route --backend bounded --checkpoint` with the full
`pcb-route-timing/1` intent and the critical routing phase. Both conductors
of every paired window must belong to the approved critical scope. Record
the actual selected timing target and path inventory, and recheck them after
final routing and plane fill:

```sh
python -m kicad_scene.routing.timing routed.json \
  --intent timing-intent.json --report timing-report.json \
  --output timing-audit.json
```

This audit remeasures actual paths from the preserved routing IDs and requires
final reference evidence when reference constraints were specified. Native
export/reimport preserves arcs and analytical lengths, but native-generated
IDs cannot be substituted directly for the original report inventory.
Reference-plane checks and geometric matching do not prove SI; confirm the
final board with native DRC and appropriate electrical/timing evidence.


## Physical hole-to-SMD-land clearance

For mechanically drilled vias which must stay out of SMD lands, set
`rules.smd_drill_clearance_mm` in the pcb-geometry/1 input (for example
`0.08` for IEC-01). This opt-in policy applies even between same-net copper.
The branch search and plane escapes avoid the drill envelope; the independent
routing audit reports violations as `via_smd_drill_clearance`. Existing boards
without this explicit rule retain the previous behavior. This is a routing
geometry rule, not general native custom-rule import; keep the corresponding
native rule and final DRC as separate acceptance gates.

See [engineering audits](ENGINEERING-AUDITS.md) for package and differential
path checks.

## Dense-package escape planning

An optional board-intent `fanout` list reserves real tracks and through vias
before ordinary branches, after critical groups. Example request:

```json
{
  "id": "U1-service-escape",
  "pads": ["U1:12:0", "U1:13:0", "U1:14:0"],
  "layer": "F.Cu",
  "target_layer": "B.Cu",
  "width_mm": 0.15,
  "diameter_mm": 0.45,
  "drill_mm": 0.20,
  "start_mm": 0.5,
  "stagger_mm": 0.25,
  "step_mm": 0.1,
  "max_candidates": 16,
  "required": true
}
```

Pad IDs must be from the board. Cardinal outward directions are inferred
from the part origin and pad location; `directions` may explicitly map
pad IDs to left/right/up/down. Selected pads on each package side are
ordered and assigned staggered escape distances. Each launch is audited
before it is retained; a required failed request rolls back all its
launches. Branch search uses the real via as an endpoint only after checking
the launch track contacts both the original pad and via. `target_layer`
declares the planned exit; the branch uses that layer for reserved via
access and requires it to be active for the net. Select compatible
per-net active layers. This is bounded QFP/QFN-style escape planning, not
automatic BGA row extraction or global channel reservation.

### Independent group geometry recheck

```sh
kicad-scene group-audit routed.json --intent routing-intent.json --route-report routing-report.json -o group-audit.json
```

The group recheck reconstructs each path from real track and via records
identified in the route report, recomputes lengths and spacing, verifies
signal via pitch/dimensions, GSSG symmetry, layer sequence and mirrored
entry/exit tangents, and checks final reference fill projection and ground
via contact. Missing final reference fill is incomplete. Use the regular
independent DRC and connectivity gate as well. This checks the generated
group geometry, not arbitrary imported differential pairs (the latter have
the separate planar pair-audit tool).

### Multiple reference planes on the same net

Use `"planes": {"GND": ["In1.Cu", "In2.Cu"]}` for two dedicated GND
layers. The previous single-layer string remains supported. Each plane
is constructed independently with layer-specific IDs and copper cutouts;
a layer cannot be assigned to two different plane nets. A separate
power-plane net on an inner layer is not automatically treated as GND.

### Dense endpoint access anchors

The conservative corridor envelope may be blocked at the centroid of a
closely spaced pad row even if individual traces can escape. For automatic
single-layer groups, set `"access_points": {"from": [x1,y1], "to": [x2,y2]}`
to identify two clear trunk centerline anchors in board millimeters. The
router searches between those anchors using the same inflated corridor
kernel; each real pad is connected to its respective offset trunk endpoint.
The escape tracks are included in clearance, spacing, length/skew, path
connectivity and reference-plane checks. Anchors must lie inside the board,
be distinct, and may not be combined with explicit sections. This is
caller-directed endpoint access, not automatic dense-package breakout or
a guarantee of routing closure. Blocked escapes roll back the entire group.

### Explicit escapes and auxiliary terminals

For a dense connector or IC, a member may declare `escapes.from` and
`escapes.to` as ordered intermediate board-mm waypoints between its actual
pad center and its offset trunk endpoint (or vice versa). Both directions
are ordered in the direction of routing. An optional group-level
`escape_width_mm` applies only to these endpoint connections, including
implicit endpoint connections when a width is specified. The actual trunk
retains `width_mm`. Both widths must meet the active manufacturing
constraints; choose them from the real electrical design, not to evade
clearance. Length tuning does not alter explicit escape segments.

A member may additionally specify `auxiliary`, an ordered list of local
same-net physical pad-to-pad branches. Each branch has `from`, `to`,
`layer`, `max_length_mm`, optional intermediate `points` and optional
`width_mm` (default escape width). The to-pad must already be connected
to the trunk or an earlier accepted branch. These branches are included
in group spacing, independent copper connectivity and reference checks,
but not trunk skew. Stub limits must be explicitly selected by the
engineer; geometric length is not electrical delay. A failed branch
rolls back the entire group. Set `require_all_terminals: true` to reject
any remaining disconnected pads on group nets. No implicit routing of
auxiliary branches or inner-layer vias is performed.

```json
{
  "escape_width_mm": 0.15,
  "require_all_terminals": true,
  "members": [
    {
      "net": "DP",
      "from": "J1:1:0",
      "to": "U1:1:0",
      "escapes": {"from": [[12, 10], [13, 11]], "to": []},
      "auxiliary": [
        {"from": "J1:3:2", "to": "J1:1:0", "layer": "F.Cu",
         "points": [[11, 9], [12, 9]], "max_length_mm": 3}
      ]
    }
  ]
}
```

This is an excerpt of a group intent, not a complete one-member routing
request. Use a complete group of at least two distinct nets and actual
pad IDs. Group audit rechecks branch geometry against the declared
waypoints, track inventory, measured width and stub length. Final
reference copper and native verification are still separate gates.

### Pair proximity budget

For two-member groups, optionally declare `pair_spacing`:

```json
{
  "pair_spacing": {
    "max_gap_mm": 0.20,
    "max_separated_mm": 2.0
  }
}
```

Values are illustrative, not universal PCB requirements. Select the maximum
gap and allowable separated length from the actual stackup and interface
engineering constraints. The maximum gap must not be less than the
required minimum group gap. The budget applies independently to each
member's entire main path, including local escapes and tuning detours.
The measurement uses actual trace widths and same-layer copper proximity;
auxiliary branches are not counted as main-path coupling. This is a
geometric proxy, not a check of parallelism, electromagnetic coupling,
impedance or electrical delay. Both limits must be supplied together.
An exceeded budget rolls back the group; independent group audit
recomputes the measurement from the geometry. Existing intents without
this optional constraint retain their original behavior.

## Routing-aware component placement

Run before final zone fill, on a clean pcb-geometry/1 board with resolved
manufacturing constraints:

```sh
kicad-scene route board.json --audit -o placement-baseline-audit.json
kicad-scene placement-optimize board.json --intent placement-intent.json -o candidate.json --report placement-report.json
```

Use the audit digest for the placement intent's baseline_digest. The input
board and intent remain unchanged. A blocked search writes the unchanged
candidate and a failure report, returning exit 1. The schema is
pcb-placement-route/1. Its fields are movable (explicit authorized part IDs),
protected_nets, groups (optional existing group intent objects), branches
(optional existing branch settings including actual pad IDs and net), and
max_trials (1–128, including unchanged control). Branch search uses a
terminal bounding window with margin_mm (1–30, default 4), and every result
is rechecked against the full board. Use pre-resolved manufacturing
constraints and explicit width, layer, via, length and kernel budget settings.
This command does not load or invent a manufacturer profile.

Provide explicit coordinated poses using trials:

```json
{
  "id": "local-alternative",
  "poses": {
    "C24": {"origin": [57.65,21.1], "angle": 270},
    "R23": {"origin": [54.25,16], "angle": 180}
  }
}
```

Or generate alternatives with a search list of objects such as:

```json
{
  "ref": "C24",
  "region_mm": [50,16,74,38],
  "step_mm": 0.85,
  "angles": [0,90,180,270],
  "focus_nets": ["ETH_1V2"],
  "max_options": 8
}
```

These are excerpts, not complete intents. The bounded grid prefilter checks
courtyards, pads and existing copper before ranking candidate poses by
nearest-terminal distance. Actual route transactions, not estimated
wirelength, determine the winner: gained target connectivity first, then
fewer added vias, shorter new tracks and less displacement. Individual
search entries generate separate single-part alternatives; explicit trials
allow coordinated moves. Surface-mount moves only, cardinal rotations,
no fixed or protected-net parts, no post-fill moves, no original copper
removal or prior connectivity regression. An unchanged pose may win. A
candidate must add a connection relative to the unrouted baseline; this
is not a rip-up optimizer for already-closed nets. The caller must still
review placement electrical consequences, fill and perform independent
native/standalone checks.

### Bounded automatic pair escapes

In placement optimizer groups, an optional trunk_search object can contain
region_mm, grid_mm (<=0.25), max_cells, trunks (1–1024 explicit centerline
point lists, at most 16 points each), allow_reverse_order and max_trials
(1–4096). The router tries both routing orders and optionally both physical
member orders, generates each endpoint escape and auxiliary branch using
the existing kernel, then regenerates and audits the entire group. This
supports two-member single-layer groups; no implicit via transitions.
Provide auxiliary terminal IDs and length limits without waypoints.
All generated escapes/branches share the specified escape width. Do not
combine trunk_search with explicit sections or access_points. The winning
trial's group report contains resolved_intent; save it with the corresponding
report for final group-audit. Geometry/proximity acceptance is not proof
of electrical coupling or impedance. A failed group blocks that placement
trial and may not be silently replaced by independent branches.

### Connected-copper branch access

For branch requests, set connected_access: true to allow legal access
through actual same-net copper connected to the terminal, including tracks
and plated layer transitions. The search samples bounded legal launch sites
and tries at most eight endpoint combinations. There are no synthetic pad
aliases, and the final independent connectivity gate still uses the real
physical pad IDs. The via mask and same-transaction via spacing now use
the effective hole-to-hole minimum in addition to the board hole rule.

### Circular courtyards and slotted pads

The authoring adapter supports a single circular courtyard as a circle;
mixed line, rectangle and circle primitives use a conservative bounding
rectangle. Circular anchors participate in the normal geometry audit.
Plated and non-plated slots use the optional pad field
`drill_slot: {"size_mm": [1, 3], "angle_deg": 90}`. Its dimensions are
the original local drill axes; its angle is clockwise in board
coordinates. Set `drill_mm` to the smaller dimension. Native parsing,
routing hole masks and independent hole clearance checks use the same
capsule geometry. DRC uses the actual slot width and physical annular
ring, not a bounding-box aspect ratio. The original native footprint is
required for slot export; no round-hole fallback is permitted. Offset
drills remain unsupported by the authoring adapter. Preview drill labels
may show minimum width rather than complete slot geometry.

## Experimental ratsnest-aware sequential routing

Opt in with `"lookahead": {"max_neighbors": 2, "margin_mm": 5}` in
`pcb-route-board/1`. Leave absent for unchanged ordinary routing.
Remaining ratsnest vectors connect real audited disconnected copper groups
using a minimum spanning forest. A new branch is evaluated against nearby
future vectors on compatible layers, prioritizing constrained nets. The
existing branch solver probes current-first and future-first copper on
copies of the board; only the current branch survives. Choose a strict
improvement in projected open links, then added via count, then added
length. Grouped, plane, RF and protected nets are excluded from the
ordinary lookahead. Normal alternate-order passes and repair remain
available. No route-rule relaxation, kernel change, component motion or
permanent speculative copper. This is a limited feasibility witness, not
complete future-demand prediction or a global congestion solver.

The per-branch neighbor budget is 1–4 (default 2), probe margin 0–30 mm
(strictly positive, default 5). Worst case is 2+3*k branch calls for k
neighbors. This can be expensive on dense boards; keep disabled by
default. Placement-aware ratsnest ranking and spatial demand costs are
not implemented in this prototype. Verify with the ordinary acceptance
pipeline. See the research benchmark notes for measured scope.

The lookahead shares the audited ratsnest forest with the checkpoint review,
but this research option is currently available only for explicitly authorized
`pcb-route-board/1` batch runs. `route --backend bounded --checkpoint` still executes exactly
one agent-selected transaction; it does not invoke lookahead or schedule the
remaining nets. Checkpoint review and final acceptance requirements are unchanged.

### Bounded copper repair

`route --backend bounded --checkpoint` accepts `pcb-route-repair/1` for agent-directed local
negotiation. Use the exact parent `baseline_digest` and constraint fingerprint,
`allowed_nets`, `protected_nets`, `protected_layers`, and `region_mm` (the
full copper, not just centerlines, must fit). `edits.tracks` and `edits.vias`
accept explicit `remove` ID lists and `add` geometry objects. `move_vias`
accepts `{ "id": "existing-via-id", "at": [x, y] }`; track endpoints exactly
at the old center move with it. Supply ordered `branches` for bounded search,
with `access_vias` mapping terminal IDs to physically connected existing vias.
`zone_edits` permits an explicitly allowed reserved, refillable zone to change
shape within the scope; electrical requalification is required. Plane roles,
clearances and zone identity cannot change. All edits are speculative until the
original parent's connectivity partitions and authoritative refill/DRC pass.
This is not an automatic shove solver; the agent selects obstructing objects,
reviews the local geometry, and chooses the repair. Rejection keeps the parent.

### Experimental ordered timing bundles

`kicad_scene.routing.timing_bundle.route_timing_bundle(board, request)` is a
separate proposal API for same-layer timing groups with identical pair width
and gap, ordered cardinal terminal banks, and identical signed pin offsets at
both ends. Explicit timing-group membership, not net-class membership alone,
identifies the bundle. The original `route_timing` API is unchanged. A request
uses `pcb-route-timing/1`, the original baseline digest, a `timing` object with
its normal pair policies, and a top-level `bundle_routing` object:

```json
{
  "grid_mm": 1.0,
  "min_inter_pair_gap_mm": 0.2,
  "max_layouts": 30,
  "max_tuning_trials": 10000,
  "min_radius_mm": 0.45,
  "min_edge_radius_mm": 0.375,
  "min_straight_mm": 0.15,
  "self_gap_mm": 0.15,
  "max_cells": 12,
  "max_skew_cells": 3
}
```

The grid is anchored to the first bank and the destination center must lie on
that grid. P/N order defines the directed bank normal. No manual sections,
access points, escape paths, per-pair route regions or tuning reservations
are required or supported by this proposal API. Both banks must have the same
ordered offsets. The planner searches a conservative envelope of the entire
bundle using heading-state octilinear A*, with a minimum straight run before
turns. The pair lanes are offsets of the selected backbone; the only lane
expansion is a bounded tuning bay on an automatically selected cardinal run.
It evaluates legal unexpanded and expanded layouts and proposes rectangular
single-conductor and coupled tuning reservations using actual copper and
keepouts. It tunes intra-pair skew first, then matches the timing group to the
longest corrected pair (unless an explicit target was supplied). Coupled
allocation tries the largest remaining corrections first and backtracks up to four accepted
local alternatives. It compares at most two complete feasible layouts by
adjusted target length, maximum tuning amplitude, reservation area, and bends
(in that order). Coupled tuning candidates prefer smaller transverse amplitude, not
minimum area alone. Intra-pair correction instead prioritizes short runs to
limit decoupling; its default cell budget is three. Native variable-sweep cells use equal-radius tangent arcs
with sweep angles solved from the requested extra length; rounded accordions
remain a fallback. The physical inner conductor radius and copper edge are
constrained after offsetting and rounding. Defaults are 3 track widths for
conductor centerline radius, 2.5 track widths for inside copper edge radius,
one track width for minimum straight length, 0.15 mm self gap, and 12 cells.
These are configurable proposal policies, not universal SI limits. The
quality audit independently walks each physical path, rejects short straight
segments and small radii, and tests nonlocal centerline proximity on a
conservatively padded 0.02 mm (or finer) sample grid, excluding portions less
than twice the required center distance apart along the trace. It is a bounded
nonlocal check rather than a full electromagnetic or continuous clearance
qualification. Sweep reservations record exact radius and sweep, with
capacity checked analytically; legacy tuning generators do not reuse them. Search is bounded and not a
proof of infeasibility or optimality; `max_tuning_trials` is per layout.

The returned report includes `resolved_timing` (the original timing policy
with generated reservation IDs), the shared backbone, pre-/post-skew lengths,
search counters and proposed reservations. Successful proposals have
`proposed_reservations: true`; the caller must review and authorize them before
milestone routing/commit. An unsuccessful proposal returns the unchanged
board. Re-audit using `audit_timing(candidate, report['resolved_timing'],
report['pairs'])`, the board audit, `audit_bundle_quality(candidate, nets,
request['bundle_routing'])`, and the bundle angular/spacing checks.
The CLI is an experimental proposal interface, not a milestone-authorized
route command:

```sh
python -m kicad_scene.routing.timing_bundle baseline.json intent.json routed.json report.json
```

The current implementation is single-layer and does not change lane order,
negotiate multiple simultaneous tuning bays, route arbitrary
non-cardinal bank orientations, or support different pin-bank pitches.
Mitered turns are geometrically legal but have local separation increases; the explicit pair-spacing budget still
applies. All new reservations are provisional. No delay/impedance qualification
or KiCad DRC replacement is claimed. See `tests/test_timing_bundle.py` for a
four-pair, perpendicular-bank, ten-obstacle fixture and a blocked-wall test.

#### Fixed timing-bundle routing regions

An optional `bundle_routing.routing_region` is a hard caller-authorized shape
using the existing `pcb-geometry/1` rectangle or polygon format (including
polygon holes). For example:

```json
{
  "routing_region": {"kind": "rect", "bounds": [3, 20, 58, 34]},
  "region_guard_mm": 0.15,
  "max_tuning_sections": 2
}
```

The example coordinates are illustrative, not a legal corridor for every board.
The optional guard defaults to the maximum effective member-to-other-net
clearance on the common layer and cannot be set below it. Fixed terminal pads
are not generated routing. The complete backbone envelope must be inside the
region eroded by its clearance and conservative bundle radius. Expanded layouts
are rejected unless physical copper is inside the region and meets the guard.
Each proposed tuning reservation must be contained by the original polygon;
actual arc copper must also satisfy the guard. The independent
`audit_bundle_region(board, nets, layer, request['bundle_routing'])` repeats
these tests against physical geometry, including holes, and rejects unsupported
bundle vias or region copper. For native re-audit, reattach the proposed
reservation metadata as with `audit_timing`. Region constraints do not authorize
new reservations or change milestone permissions.

Constrained search adds intermediate bay pitches and does not consume the
complete-layout budget for region-invalid expansions (those attempts are
counted separately). It can try splitting a coupled correction into two
sections, using deterministic fractions 1/2, 1/3, and 2/3 and bounded local
alternatives. `coupled_tuning_sections` contains per-section geometry and IDs;
`coupled_tuning` gives totals if distributed. `max_tuning_sections` is 1 or 2
(default 2 with a region, 1 without). The same radius, gap, angle and timing
constraints apply to each section. The existing engine still uses a common
single expansion bay and there is no claim of globally optimal distributed
allocation. A blocked result means the bounded search did not find a legal route, not proven infeasibility.
The proposed region constrains this group only; reserving it against other
routers requires a separate placement/routing authorization step.

#### Orientation-independent adaptive tuning

The shared-bundle tuner searches eligible straight runs in all four canonical
orientations (0, 45, 90 and -45 degrees). Parallel runs are matched by their
longitudinal projections and perpendicular spacing. The same circular-arc
constructors operate in the resulting local orthonormal frame. The actual
copper is checked against the rotated reservation, keepouts, other copper,
physical radius, pair spacing, self-spacing and the hard authorized region.

Legacy `axis: "x"` and `axis: "y"` windows retain their world-coordinate
`bounds_mm`. An oriented window has `axis: "u"`, an `angle_deg` strictly
between -90 and 90 (nonzero), and `bounds_mm: [u_min, v_min, u_max, v_max]`
in a frame rotated around the board origin. Consumers must use
`routing.tuning_windows.window_region(window)` rather than treating those
bounds as a board-coordinate rectangle. The legacy non-bundle tuning
constructors do not allocate oriented reservations; the shared geometry and
audit paths do validate them.

The allocator enumerates candidate shapes on all eligible runs and checks
nine longitudinal positions in both transverse directions. Cheap region,
keepout and foreign-copper tests precede the physical arc generation and
independent audit. Candidate shapes for coupled tuning are ranked by cell
count, nominal area, span and amplitude; intra-pair tuning ranks short span
first to limit the decoupled run. A local boundary-distance packing heuristic
breaks shape ties, followed by centered placement and deterministic coordinate
ties. More cells remain available when a smaller cell count fails geometry,
space or amplitude constraints. This removes the unconditional preference for
low amplitude and the start-first skew placement heuristic; it does not forbid
early tuning when that is the best candidate under this heuristic.

Complete layout scoring compares target length, additional coupled tuning
sections, total tuning cell count, reservation area, amplitude, bend count
and total length. The joint allocator first searches complete layouts with
one coupled train per pair. It tries coupled-first and skew-first allocation
orders and backtracks completed pair edits if a later pair fails. Coupled-first
intermediate candidates have a private pending-skew audit against their initial
skew; they are incomplete and must be reaudited under the unchanged original
skew limit before leaving the allocator. Two-section compensation is a bounded
fallback, not the default. The search considers up to four local options per
stage and 48 completed-pair candidates per phase per layout, sharing the
physical trial budget. The search returns after two feasible complete layouts
or budget exhaustion. The tuning trial budget counts physical candidate attempts
following cheap placement filtering. The local packing proxy does not model
future ordinary-net capacity. An optional bounded ordered sub-bundle fallback is described below;
multiple common expansion bays remain unsupported. The full-region and
physical geometry audits remain authoritative; no electrical qualification or
proof of global optimality is claimed.

#### Ordered alternate-bend fallback and dense-bank launches

Set `bundle_routing.max_partition_states` to a positive integer (up to 512;
0 disables the experimental fallback). After no complete full-width layout
is found, the planner enumerates contiguous partitions, preferring fewer
and balanced sub-bundles. Each sub-bundle has its own heading-aware shared
backbone and optional local expansion. Both allocation orders and alternate
backbones are considered with backtracking; the full original timing group
is tuned jointly only after a complete raw topology passes copper checks.
`sub_bundles` records member IDs, actual backbones and expansion metadata.
The original region, net order, skew, radius, width and clearance limits
remain unchanged. Every subgroup search and attempted emitted layout counts
against the partition budget. A blocked search leaves the original board
unchanged. This is not a graph-level branch/rejoin router: sub-bundles use
separate endpoint-to-endpoint backbones and singleton partitions are allowed
as a last resort. No general feasibility or optimality claim is made.

For dense pad banks, the router can discover a straight launch from a pad
bank to a legal backbone node, where the conservative disk envelope would
otherwise overlap pads behind the bank. The emitted launch copper is checked
against every foreign pad/track, keepout, drill obstacle and region guard.
The grid may refine to an aligned step down to 0.125 mm within its cell
budget, and minimum straight run length is measured in physical units rather
than treating a diagonal step as a cardinal step. Inner BGA ball fanout,
layer transitions and arbitrary bank pin mappings remain unsupported.

If a complete layout requires distributed compensation after a bounded
contiguous search, `split_decision` reports that no contiguous complete
allocation was found. It explicitly leaves single-section feasibility
undetermined; it is not evidence that no continuous layout exists.
The staggered regression uses independent rectangular authorization and
two offset obstacles, not guided paths. The synthetic BGA fixture is a
separate benchmark, not a production circuit or milestone-authorized design.

Synthetic multi-group BGA stress benchmark (no production approvals):

```sh
PYTHONPATH=src python tools/benchmark_bga_timing.py /tmp/bga-test
PYTHONPATH=src python tools/benchmark_bga_schematic.py /tmp/bga-test
```

The first command intentionally returns 2 when one or more timing groups
remain blocked. It emits baseline and partial native PCB/project files,
per-group input/output reports and native audits; it never labels the partial
board a completed design. The second command generates an interface-only
native schematic and checks its named net/pin sets against the baseline.
Unused BGA physical balls are represented in the PCB and ball map, not in
the synthetic schematic symbols. Power, ground, reset and configuration
networks are deliberately not routed by the timing benchmark. The four
timing groups share one synthetic LVDS net class, use only accessible outer
balls and include one explicit 1 mm package-delay proxy offset. This is a
routing stress fixture, not real device selection, electrical qualification
or authorization to bypass production milestone gates.

#### Experimental local BGA escape channels

The optional `channel_escape=True` argument to `route_bga_bundle` permits
physical ordered narrow channels through the through-via field before the
common trunk. The permitted `escape_width` is a caller-owned geometric
constraint. The search uses real copper checks, prefers nominal width, and
restores that width whenever it fits. No manual egress coordinates are
required. Trunk search and channel allocations are provisional until the
original complete physical path passes spacing, timing, radius, region and
connectivity audits. A failed candidate rolls back; bounded search failure
is not proof of geometric impossibility. See the six-layer benchmark for
positive and negative regression evidence.

## Mandatory fanout audit (M3 and M4)

Engineering sequence: mechanical anchors, critical circuit topology, complete
simultaneous fanout and local placement, M3 verification/approval, local
breakout, critical routing with reservations, M4 verification, general
routing with Freerouting. Temporary witness copper need not be committed to
the placement board. Preserve layer corridors, including continuation after
vias; critical connectivity and DRC alone are insufficient.

Run:

```sh
kicad-scene fanout-audit source/board.kicad_pcb --plan docs/m3-fanout-plan.json -o docs/m3-fanout.json
kicad-scene fanout-audit source/board.kicad_pcb --plan docs/m3-fanout-plan.json -o docs/m3-fanout.json --check-report
kicad-scene workflow complete M3 --revision REV --approval "ACTUAL USER WORDING" --evidence docs/placement-review.md --fanout-board source/board.kicad_pcb --fanout-plan docs/m3-fanout-plan.json --fanout-report docs/m3-fanout.json
```

The audit also accepts an authoritative authored pcb-geometry/1 JSON board.
For diagnostic routing checkpoints, audit the exact constraint-bound portable
snapshot. Native-derived snapshots may be used for diagnostics, but the
workflow gate must reproject the live native PCB/project. Checkpoints with an
explicit plan/report emit fresh candidate .fanout.json and .fanout.svg.
Use distinct immutable evidence names for M3 and M4. The latter uses the
same workflow flags without human approval, and a fresh M4 plan/report/SVG.
The milestone-ledger interface requires frozen board, fanout_plan,
fanout_report and sibling SVG artifacts in both entries. Critical checkpoint
guards recheck the approved plan; an independently passing changed plan can
be supplied using `route --backend bounded --checkpoint --fanout-plan PLAN
--fanout-report REPORT` with the remaining routing options. Unguarded
low-level diagnostic routing is not milestone acceptance.

Plan schema `pcb-fanout-plan/1`:

- `pads`: one row per actual physical pad on the board. Fields: `pad` (physical
  geometry ID), `part`, `net`, `strategy` (descriptive topology), `items`
  (IDs of actual or proposed tracks/vias), `destination`.
  For genuine unconnected pads use `strategy: "no-connect"`, empty items and
  no destination. For non-dense connected pads outside the required scope,
  use `strategy: "not-required"` or provide a complete witness.
- `additional_dense_parts`: optional extra part IDs. Automatic floor:
  at least 12 pads, or at least three pads with center pitch <= 0.8 mm.
  This is a conservative discovery heuristic, not a footprint classification;
  explicitly add any other package that requires escape planning.
- `tracks`, `vias`, `regions`: optional arrays of actual pcb-geometry/1
  records for temporary reservation copper or anticipated critical copper.
  Matching installed IDs must have identical geometry. The entire union
  is checked together. Via dimensions, layer span, trace widths and
  clearances follow the existing geometry contract and effective constraints.
- Destination: `{"kind":"pad","id":"R1:1:0","layer":"F.Cu"}` for another
  same-net physical terminal; `{"kind":"plane","id":"zone-id","layer":"In1.Cu"}`
  for accessible filled same-net region; or
  `{"kind":"corridor","id":"continuation-track-id","layer":"B.Cu","at":[x,y]}`
  for an explicit reserved continuation track reaching beyond the source
  package's local escape area and clear of via lands. A courtyard is used
  only to establish a corridor endpoint outside the local escape area,
  never as a copper obstacle. A bare via is not an accepted endpoint.
- `via_in_pad`: optional map keyed by exact physical pad ID, with
  `approval` and `reason` strings documenting authorized process exceptions.
  No authorization permits a different-net via. Record approved thermal pad
  process and geometry separately; ordinary pads are off-pad by default.

The report binds the entire board and plan by digest, lists per-pad
geometry, strategy, destination and effective clearance, records combined
conflicts and includes the hash of the layer-separated SVG. All physical
pads and required escapes must pass; no conflicts, unauthorized via-in-pad,
unresolved destinations or stale evidence. Check-report recomputes the
geometry and compares both artifacts. M4 requires actual region geometry
(not a prospective outline). Current routing geometry supports full-stack
through vias; unsupported native geometry/constraints fail closed. This is
a constructive escape witness, not proof of full-board routability,
impedance, or final native DRC.

Recheck after every critical group and every zone creation/modification.
When repeated Freerouting failures concentrate near one package, inspect
actual copper versus the witness. If a reservation is blocked, reopen
affected placement/critical routing stages, restore feasibility, and
revalidate affected critical paths. Alternative routers are appropriate
only for demonstrated algorithmic limitations.

Generate the physical inventory using `kicad-scene fanout-audit BOARD --init-plan -o PLAN.json`. Required escapes start unresolved. Optional `net_requirements` records per-net minimum width, allowed track layers, minimum via diameter/drill; these requirements are frozen between M3/M4. Effective net minima are independently enforced. Corridor endpoints must also admit a simultaneous short forward/tangential continuation at routing width and clearance (at least 1 mm or four width-plus-clearance pitches); the report and SVG contain the allocated temporary exits. This conservative local test is not proof of full-board routability. Native fanout projection retains serialized fill and M4 requires it for native zones.

Managed workspace routing now automatically enforces the active workflow: M4 requires verified scoped checkpoints and reuses the approved fanout plan unless a fresh revised plan/report is supplied; M5 protects the entire accepted M4 copper inventory and existing pad partitions. Each M3/M4 event retains an immutable board snapshot and independently checks live placement/constraints; M5 records the exact final board using `--fanout-board`. Disposable planning trials remain separate from managed production routing. Critical reference/return, SI/PI and native DRC still require their own current evidence.

Managed M3 also requires explicit `critical_nets`, `critical_scope_reason` and optional `protected_layers` in the fanout plan (an empty set requires a reason). M4 must prove these actual critical net partitions are joined, all planned critical tracks/vias are implemented and actual geometry is clean; a passing temporary witness alone is not sufficient. M5 rejects additions on approved critical nets and protected track/zone layers as well as modifications to accepted copper.

### Existing-copper witnesses and explicit exceptions

`kicad-scene fanout-audit BOARD --existing-plan -o DRAFT.json` builds a
read-only draft from actual same-net contacts, including named intermediate
physical pads. It does not invent a corridor, a via, a mechanical waiver or a
process approval. A same-package pad alone is not a valid escape destination.
Resolve every outstanding row, review the complete plan and independently
run the fanout audit before seeking approval.

If a human has explicitly approved a particular courtyard overlap, record it
in `mechanical_exceptions` as an object with `parts` (two exact references),
`placement_digest` (current plan placement digest), `approval` (recorded
approval), and `reason`. This waives only that courtyard pair at that exact
placement. It never waives copper, keepout or drill rules. A `via_in_pad`
entry is keyed by physical pad ID and requires `pad_digest`, a `vias` map of
exact via IDs to canonical geometry digests, `approval` and `reason`.
Use `routing.geometry.digest` on the corresponding pad/via record. A moved
via, additional via or changed pad requires new process authorization.
These attestations are frozen at M3; native/assembly verification is separate.

For prospective antipads, a plan may explicitly list `refill_regions` and
`reference_windows` (objects with `id`, `region` and a polygon/rectangle
`shape` in board coordinates). Every refillable region must have at least one
protected reference window. The verifier regenerates only named fills in a
disposable combined witness and independently checks existing connectivity,
actual reference-window coverage and all candidate geometry. Select windows
from reviewed return/current-path requirements, not to avoid findings. A
passing geometric window is not an impedance or PDN simulation. M4 requires
actual serialized native fills or generated internal fills, not prospective
unfilled regions. Zone identity/settings must match the plan; fill polygons
may change only with fresh evidence. M5 revalidates the M4 fanout plan as well
as preserving implemented copper. Ordinary additions before M4 are limited to
exact planned breakout copper. Critical/protected scope must agree between
ledger and fanout plan.


### Managed fill and general-router publication

A managed `fill` transaction stages the serialized candidate and its fill
sidecar, checks that authored copper and placement are unchanged, preserves
all existing pad partitions, verifies actual reference windows, and reruns
the approved fanout and independent non-open DRC checks before publishing.
The command writes new board, fill evidence, fill-report JSON and fanout
JSON/SVG files; `--force` and reused paths are rejected. Native output needs
its destination project context prepared in advance. Persist manufacturer
selection in the project rather than overriding it at fill time. A failed
fill must not replace an accepted board. Open nets are deferred only for
intermediate transactions, never for final release.

General routing in a managed workspace uses new output paths and cannot
publish a candidate from an unrelated workspace directly into that project.
Freerouting batch intent must include all approved critical nets and
protected layers. The adapter's preliminary geometry audit respects exact
approved exceptions, but final independent DRC must still pass. Existing
Freerouting limitations still apply, including its prohibition on through
vias crossing protected layers and its requirement for refillable unreserved zone outlines or actual immutable
filled planes on protected nets and layers. Do not silently relax these policies to get a
route; explicitly review reference-plane and via requirements first.

### Construct a simultaneous draft before M3

Use `fanout-plan` when existing copper does not yet provide complete escape
witnesses. It is a local proposal generator, not an approval or general router.
Supply the actual placed board, explicit permitted signal layers and fabrication
via dimensions (omit `via` for a same-layer-only trial). An optional current
`--seed-plan` retains the caller's already-authored critical topology, approved
constraints, exceptions and resolved witnesses. It does not approve a new pose,
change the source board, or invent a plane, keepout exception or via-in-pad waiver.

```json
{
  "layers": ["F.Cu", "B.Cu"],
  "width_mm": 0.2,
  "via": {"diameter_mm": 0.6, "drill_mm": 0.3},
  "radius_mm": 6,
  "grid_mm": 0.1,
  "max_options_per_pad": 48,
  "time_limit_s": 30
}
```

```sh
kicad-scene fanout-plan source/board.kicad_pcb \
  --request docs/m3-escape-search.json --seed-plan docs/m3-seed.json \
  -o outputs/m3-trial.json
```

When the audit fails, use the allocation JSON before starting a router:
- No retained candidates: inspect `blocker_diagnostics` for fixed board
  objects and search limits. Inspect those locations on the actual board.
- `joint_recovery.pads` lists which **selected** pads conflict with each
  unresolved pad, the number of distinct retained candidates affected, and
  the rule and layer where applicable. Re-plan the listed pads together on a
  copy, holding unrelated and protected copper fixed. Do not seed the retry
  with the conflicting group already locked.
- Address any `unsatisfied_shared_peers` by giving the peer an independent
  continuation. If candidates remain unblocked and the solver was bounded,
  retry the allocator within a fixed budget instead of rerunning the router.

Use `generated_per_pad` and `options_per_pad` to detect catalog truncation.
Neither a failed partial allocation nor a catalog-optimal result proves the
board unroutable. If compliant local recovery fails, reopen placement on the
affected cluster and independently verify the revised plan. Do not relax
fabrication rules or accept a failing audit.

#### Mandatory power representation preflight

Read [polygon-first power copper](../skills/kicad-layout/references/routing/power-polygons.md)
before using this command for supply/return distribution. At M3 plan and
reserve shaped source-to-load and decoupling copper jointly with other
escapes. Uniform tracks are appropriate only when sufficient reasonably
uniform free space exists for the electrically required width; document the
representation decision. Nominal netclass width is not a universal polygon
cross-section rule. Hard fabrication minima, explicit electrical requirements
and device-specific topology remain mandatory.

This constructive planner enumerates track/via/direct/plane candidates;
it does not synthesize arbitrary shaped power polygons or establish electrical
cross-section through them. A failed uniform-track or neckdown-to-trunk
allocation is not a demonstrated physical power-route obstruction.
Before requesting rule changes, material placement changes or another router,
trial intentionally authored same-net polygon copper in a disposable board/seed
where supported. Inspect actual fill, pad contacts, copper/drill clearance,
local constrictions and preserved reference/return and other escape
reservations. Use supported region/plane witnesses only where they actually
prove required connectivity; a zone outline or generic plane destination
cannot stand in for an exact source-to-load contract. If the polygon path
cannot be expressed, materialized or independently verified, report a
capability blocker and keep the gate incomplete. Do not weaken a critical
pad contract to accommodate the tool.

During M4 materialize the reviewed power geometry, recheck actual fill and
complete power paths and retain revision-bound views and independent
verification before Freerouting. Review PDN/thermal performance separately.
Record source/load pad IDs, chosen representation, clearance and cross-section,
rejected alternatives and justification for track-only paths.

The default width is the greater of the request and the resolved nominal
routing width; optional `net_widths` explicitly overrides that preference for
named nets, but never reduces an effective fabrication or seed-plan minimum.
Nominal routing widths are preferences unless established as explicit electrical
requirements; RF/impedance synthesis and approved electrical minima remain
binding. A diagnostic width sweep is not approval to narrow them. The user or responsible engineer must
review the neckdown, length, current density, impedance and transition before
adopting such a proposal. Through-via trials cannot use protected layers
without a separately reviewed reference-plane transit policy. Existing filled
copper is conservatively retained by this generator; disposable refill and
reference-window checks belong to the independent verifier.

The finite catalog includes octilinear direct same-net paths, straight and
bent escapes, inward/outward/tangential through-via launches with real
second-layer continuation, and optional bounded raster path candidates. The
allocator maximizes covered pads jointly over retained candidates, with
physical copper and drill conflict constraints and a secondary length/via
cost. A corridor stores `destination.onward_at` to bind the selected onward
segment; the normal audit must rederive that exact continuation. At most
128 unresolved pads, four requested routing layers and 48 retained options
per pad are supported per run. `grid_mm` is optional (0.05–0.25 mm, at most
100,000 cells per local grid); `radius_mm` is at most 15 mm. The solver time
limit (1–60 s recommended) covers allocation, not all candidate generation.

The command writes four new artifacts: the draft plan, `.allocation.json`,
`.audit.json` and `.audit.svg`. Return code 0 means that the complete draft
passed independent geometry verification; 1 is a failed/partial draft with
review evidence; 2 is invalid input or an execution error. `catalog-optimal`
means optimal only over the retained finite candidates; `bounded` and
`bounded-greedy` are partial search results, not impossibility proofs. The
allocation report separates `no-candidate` from `joint-conflict-or-budget`
and records sampled rejected geometry objects. These counts are diagnostic,
not proof that moving a particular component will solve the obstruction.

Compare explicit permitted placement alternatives on disposable board
projections and regenerate the entire draft after any pose change. Do not
reuse old placement-bound approvals or approve an unresolved draft. Review
proposed critical copper and plane topology in the same combined witness;
only then obtain the normal M3 approval and use the existing M4/M5 guards.

#### Escalate package/technology conflicts with evidence

When the approved fabrication or electrical dimensions obstruct a specific
package escape, report the conflict promptly to the human, even if the board
may still be routable by another topology. Report the exact board/plan
revision, physical pad IDs, measured pitch and land-to-land gaps, applicable
trace/via/drill/clearance bounds and their sources. For a straight channel
between two foreign-net copper boundaries, compare its measured width with
`via_diameter + clearance_A + clearance_B`; for equal round drills compare
center spacing with `drill_diameter + hole_to_hole_clearance`. These are
local dimensional checks, not proofs of global unroutability. Same-net
lands, staggered escapes, edge curvature and alternative paths require
separate actual geometry checks.

Use the allocation and independent audit JSON/SVG, compare full joint
reallocation rather than only frozen residual paths, and vary one parameter
at a time where possible. Preserve nominal electrical trunks, reference
windows and mechanical anchors unless explicitly authorized otherwise.
Label all hypothetical smaller vias, neckdowns, alternate fabrication
profiles and moved unapproved parts as diagnostic only. Do not use a diagnostic
rule projection as native manufacturing evidence or promote it to an accepted
milestone. Include a compliant alternative and a recommended specific change
with manufacturing, SI/PI and cost implications, or explain why no compliant
alternative was found. Distinguish no candidate in a bounded catalog from a
proved local geometric exclusion. Stop the affected gate for a human decision
when a material change or experience-based route is required; record the exact
instruction, update approved intent and reopen/revalidate affected milestones.
Do not require intermediate human pauses for routine compliant corrections.

#### Pad-local neckdowns, shared escapes and reference-plane transit

An explicit `net_requirements[net].min_track_width_mm` remains the full-width
trunk requirement. An optional `neckdowns` map keyed by **physical pad ID**
may specify `min_width_mm`, `max_length_mm` (at most 5 mm), and an engineering
`reason`. The planner tries a short narrow launch followed by a wider trunk;
the independent verifier permits only the named simple endpoint-connected
source-layer path, within the total length budget, with an exact full-width
continuation on that layer or at a named same-net via. Every other track on
that net remains subject to the full-width rule. Fabrication minima cannot be
waived. Length and trunk width are geometric bounds, not PI/RF/thermal proof;
review neckdown current and impedance before approving M3.

`shared_escape_nets` maps explicitly reviewed net names to the engineering
reason for sharing an escape. Each such net requires a full-width trunk
requirement. The constructor can connect a same-package pad to a peer only
if allocation also selects the peer's independent full-width path to an
actual external pad, plane or corridor. It expands the peer's physical path
into the witness. It cannot satisfy a circular pair of claims or share a
narrow peer launch. Aggregate current, return and impedance must be reviewed.

To propose a full-stack via across protected layers, a plan may declare
`via_transit: {"layers": [...], "reason": "..."}` with the exact set of
`protected_layers`. Every zone on those layers must be a named refillable
region, with explicit protected reference windows; the via drill and its
foreign-net antipad must avoid those windows. Construction can propose a
same-net via into an actual or explicitly refillable plane; the independent
audit must prove the resulting actual copper contact, existing pad partitions
and reference window survival. M4 permits only exact reserved protected-layer
via geometry, and M5 must preserve the verified result. No new general router
via transit is implicitly authorized. Protected trace layers remain excluded.
Exact zero-area keepout boundary contact is not copper intrusion; any interior
intersection remains prohibited. The planner remains conservative at boundaries.
All of these fields are revision-bound and require M3 review when changed.

### Materialize a passing fanout witness before general routing

A passing prospective escape plan is not installed copper. With the exact
source, plan, audit JSON and companion SVG, create a disposable candidate:

```sh
kicad-scene fanout-audit BOARD --plan PLAN.json \
  --materialize-report AUDIT.json -o trial-geometry.json
```

The operation refuses stale, altered or incomplete evidence, preserves the
placement and constraints, and installs the exact selected tracks, vias and
onward continuations into a copy. Refillable region outlines in the internal
draft still require actual fill. M4 completion and the fanout-aware Freerouting
handoff require the reserved tracks, vias, onward segments and reference
copper to be physically present; a prospective passing audit is insufficient.

For a native source, `-o trial.kicad_pcb` stages an additive native
candidate, preserves the source footprint and settings text, and independently
reads back exact geometry and effective destination rules. Native constructive
reservations have deterministic UUIDs. Prepare the matching destination project
configuration before writing the trial. Outputs must be new paths outside a
managed workspace. Every existing native zone must be named for refill with a
protected reference window. The transaction recomputes and serializes fill,
checks exact region definitions, fresh fill evidence and preserved connectivity,
and publishes only after independent readback. New or changed native zone
definitions must be authored and separately qualified first; do not use stale
native fill or an internal projection as a final native board. Re-audit any candidate before promotion and recheck the full
native DRC and critical electrical evidence. Previous native audit reports
using temporary string identities must be regenerated.

For exact native PCB correction replay, `pcb-corrections capture` can explicitly
allow same-side footprint silkscreen primitive changes using
`--allow-silkscreen-graphics` together with the exact `--allow-part` scope.
The default still rejects such changes; copper, pads, courtyard, board outline
and opposite-side graphics remain outside this exception.

### Critical pad launch contracts

A generic local corridor does not qualify a crystal, RF matching-network or
switch-node connection. Before allocating ordinary escapes, declare the
critical net scope and, where needed, `pad_requirements` in the fanout seed.
Each entry is keyed by physical dense pad ID and names `destination_pads`
(exact same-net pads on other components), `allowed_layers`, `max_length_mm`
(total named track length), `max_vias` (zero forbids a via in the witness), and
an engineering `reason`. The constructive planner generates actual target-pad
paths, not arbitrary corridors, for those rows. The independent verifier
checks the same limits and physical connectivity. Changing a contract requires
reopening M3; failed or unsatisfied contracts require measured escalation,
not silent relaxation. These local contracts do not replace paired-route,
impedance, return-plane, clock-loop, PDN or complete-net critical checks.

The allocation objective prioritizes contracted-pad coverage before generic
local escape coverage and length. Incomplete results still fail the gate.
Use `net_requirements[NET].allow_vias: false` to prohibit all vias on a net,
including copper not named in a particular pad witness. Combined with
`allowed_layers`, this protects same-side crystal and switch-node topology
through later critical routing as well as the initial launch.

### Review temporary launch tails after native routing

Keep immutable native snapshots from before temporary launches, after adding
the launch copper, and after importing routes. At staging time, record the
UUIDs of straight terminal segments intended as temporary guides. Never
reclassify a permanent segment just because a later DRC flags it.

Use `fanout-stub-review --frozen FROZEN.kicad_pcb --staged STAGED.kicad_pcb
--routed ROUTED.kicad_pcb --temporary TRACK_UUID -o stub-review.json`,
repeating `--temporary`, `--protected-net` and `--protected-layer` as
applicable. This runs fresh native DRC and matches only reported dangling
straight segments by staged UUID and unchanged geometry. Frozen/locked copper,
protected nets/layers, and undocumented or changed tracks are not candidates.
The report is read-only, not authorization to remove anything.

If reviewing a proposed cleanup, work on a disposable copy and obtain a new
actual-copper fanout witness. Recheck protected scope, connectivity, native DRC
and schematic parity. Reject a cleanup that loses any required witness or
changes protected copper. Do not treat dangling-track warnings, old Kicad
reports, or a clean general routing audit alone as disposition authority.

### Stored native return-path projection witness (opt-in)

Run `kicad-scene return-path-review exact-refilled.kicad_pcb --intent witness.json`.
This read-only diagnostic reports exact straight track-centerline gap intervals
over selected, stored, adjacent-layer native zone copper, including holes.
Declare the exact PCB SHA-256, refill provenance, and each span by its trace UUID,
net and layer. Explicitly name the selected reference-zone UUIDs, their shared
net and adjacent copper layer; a zone is not a reference merely because its net
is named GND. Choose spans based on circuit/interface intent, not the router's
trace names alone.

```json
{
  "schema": "pcb-return-path-witness/1",
  "candidate_sha256": "<sha256 of the refilled PCB>",
  "native_refill_provenance": "<native version and exact refill procedure>",
  "spans": [{
    "net": "/CLK",
    "track_uuid": "<native trace UUID>",
    "signal_layer": "F.Cu",
    "reference_layer": "In1.Cu",
    "reference_net": "GND",
    "reference_zone_uuids": ["<selected native reference-zone UUID>"],
    "rationale": "<why this span and copper are being reviewed>"
  }]
}
```

The tool exits 2 if blocked, 1 if a centerline gap is observed and 0 if no
gap was observed in the declared scope. Neither 0 nor any other result is
electrical approval. Unselected copper, arcs, coplanar return, via transfers,
trace-width corridor and reference connectivity/qualification are not verified.
No minimum acceptable gap, stackup suitability or RF exclusion is inferred.
