# Experimental six-layer BGA routing benchmark

This is a synthetic fixture, not a device-specific design or fabrication approval. The three packages expose 612 physical balls, of which a subset is assigned; the schematic has 86 nets and 196 connected pins. The fixture has 16 timing groups (32 differential pairs) and 18 ordinary signal nets. It intentionally places banks at several ball-row depths and overlapping authorized routing regions, with layer-specific keepouts.

## Running

From the repository root:

```sh
export PYTHONPATH=src:tools
python tools/benchmark_six_layer_bga.py out/six-layer-bga
python tools/benchmark_power_polygons.py out/six-layer-bga
python tools/benchmark_six_layer_schematic.py out/six-layer-bga
python tools/verify_six_layer_bga.py out/six-layer-bga
python tools/render_six_layer_bga.py out/six-layer-bga
pytest -q tests/test_bga_layers.py
```

The optional render requires Matplotlib. No milestone approval is used for this fixture. The script's per-group wall-clock budgets are experimental safety bounds; results can vary with hardware. The benchmark reports blocked groups instead of supplying hand-drawn routes or reducing constraints. The separately frozen baseline, intents and reports allow replay of the inputs.

## Router scope

`routing.bga_layers.route_bga_bundle` is an experimental wrapper around the planar timing-bundle engine. It tries candidate signal layers, generates interstitial dog-bone through vias and nearby ground vias, routes a planar shadow view whose terminals coincide with via centers, and then audits the actual board. It does not select arbitrary mid-route transitions or use blind/buried vias. The shadow view is not emitted as physical copper. Failed candidates roll back. The physical path audit checks real via junctions, per-layer copper quality, pair-spacing bands, planar lengths, equal via counts and routing-region containment; it does not calculate propagation delay or reference discontinuity.

The supplied fixture forces escape for assigned inner-row banks. It uses 0.8 mm pitch, 0.38 mm lands, 0.48 mm through-via lands, 0.25 mm drills, 0.10 mm clearance and 0.15 mm differential trunk traces. A 0.65 mm nominal differential gap follows the ball-bank pitch; impedance has not been qualified. Narrower BGA neck-down and coordinated dense via-column escape are unresolved. Both ground layers and the power layer are protected from signal routing. `benchmark_power_polygons.py` allocates experimental disjoint power-domain polygons from the actual supply-via locations and runs the canonical zone solver; five supply balls remain isolated. These polygons are not current-capacity, PDN or SI/EMC qualified. Return-via proximity is reported, not equivalent to return-path verification.

The acceptance evidence covers five routed timing groups, nine fully connected ordinary nets plus two partial ordinary nets, and 25 connected power/ground terminals. The final board has 52/110 joined links with zero internal geometry findings. KiCad native DRC and electrical checks remain unverified. Do not interpret this incomplete board as a successful PCB design or manufacture it.

### Recovery experiment

The layer wrapper now discovers legal offsets for both endpoint banks before
consuming its route trial budget. It caches each legal bank independently of
trunk layer, checks combined bank conflicts and tries alternative combinations.
An optional escape width may be narrower than the trunk width if the board's
physical width rules allow it. Ground stitching is attempted on the completed
signal candidate; a missing return candidate still rejects the transaction.
This is not global all-bank via assignment or an inner-layer neck-down planner.

`tools/recover_six_layer_bga.py previous-output recovery-output` reopens the
previous filled checkpoint without its generated regions, independently retries
failed timing groups and incomplete ordinary branches, merges only compatible
physical copper and regenerates the power polygons. The fixture explicitly
permits 0.10 mm ordinary routing (including its entire recovered path), not
merely a narrow BGA neck. No timing or clearance limit is relaxed. The recovery
report distinguishes failures in the finite trial budget from impossibility.
The reference recovery experiment produced 66/110 joined links, seven accepted
timing groups and 15 fully connected ordinary nets. Wall-clock-limited searches
may choose different accepted candidates on different hardware; frozen reports
and native copper provide the measured evidence. The seven accepted timing
groups pass native re-audit. Five supply terminals remain unresolved.

## Joint launch allocation and supply recovery

`routing.bga_allocation.allocate_bga_sites` enumerates legal uniform
interstitial offsets for each ordered bank. Each request is atomic, including
both ends of a timing group. A conflict-constrained MILP maximizes assigned
pads, then assigned requests. The selected physical launch geometry must pass
an independent board audit. The solver is bounded; candidate optimality does
not establish trunk feasibility. `route_allocated_bga_bundle` consumes only
its own allocated launches and preserves the other reservations on rollback.

`tools/benchmark_joint_bga_allocation.py` uses the unchanged six-layer fixture
baseline. The recorded candidate model assigns all 148 requested pads (10
via-required timing groups, ordinary and supply pads), 432 options and 1344
conflicts. The fresh trunk trial accepts four direct top-layer groups; none of
the ten reserved-bank groups complete under the 4 s budget. Legal via sites
alone do not guarantee escape corridors. No fresh full-board success is claimed.

`tools/recover_supply_bga.py` discovers blocking ordinary nets by trial launch
audits on the 66-link checkpoint, enumerates bounded rip-up sets, reserves
missing supply escapes together, reroutes authorized ordinary nets, then
compares all six power-domain allocation orders. Select a clean improvement
that preserves previous pad connectivity. The recorded run reroutes SIG_01,
SIG_02 and SIG_07 and connects four additional supply links. The remaining
1.8 V ball U2:D5 has a physical launch but no accepted plane connection.
All seven timing groups retain their paths. The 70/110 checkpoint is not a
fabrication-ready design. Native DRC, arbitrary mid-route differential
transitions, channel-aware joint escape and electrical SI/PDN remain open.

Reproduce with the prior six-layer recovery directory as `source`:

```sh
export PYTHONPATH=src:tools
python tools/recover_supply_bga.py "$source" out/supply prepare
python tools/recover_supply_bga.py "$source" out/supply reroute --seconds 8
python tools/recover_supply_bga.py "$source" out/supply finish
python tools/verify_six_layer_bga.py out/supply
python tools/benchmark_joint_bga_allocation.py "$source" out/joint --seconds 4
```

### Local channel escape and nominal-width restoration

`route_bga_bundle(..., channel_escape=True, escape_width=.1)` optionally
searches real ordered escape-bank copper between the selected through vias
and a clear shared trunk bank. Cardinal and 45-degree translations of the
whole bank are enumerated on the half-pitch lattice. Individual conductor
clearance is used through the via field; the conservative full-envelope
constraint still applies to the common trunk. The nominal width is used
unless a corresponding local segment requires the authorized smaller width.
Collinear equal-width fragments are merged. Each bank has equal added length
on all members; an explicit timing target includes the physical dogbones and
escape runs. The final audit uses the original pads, actual through vias,
physical copper, and original pair spacing/timing/region rules.

On the unchanged six-layer checkpoint, LINK_12 is recovered on B.Cu with
0.8 mm of neck-down per endpoint and a two-cell coupled correction. The
selected layout uses ordered partitioning for its two pairs. Refill of the
original zone outlines preserves the previous 70 links and adds four; native
round-trip 74/110. Eight timing groups pass the physical-path audit. The
narrow-channel regression deliberately blocks the old full-envelope search
with a real through via, and requires the new route to restore nominal width.

`tools/recover_bga_channels.py` reproduces the bounded checkpoint probes,
pair-level via-site diagnostic, and transactional refill/export. It does not
perform joint channel allocation across all timing groups, arbitrary
inner-ball permutations, mid-route multilayer bundle transitions, impedance
or fabrication qualification. The native KiCad DRC remains a separate gate.

### Whole-group congestion negotiation

`routing.bga_negotiation` discovers launch conflicts by inserting trial dogbone
copper and examining the independent board geometry findings. The movable
units are explicitly authorized ordinary nets and already accepted whole timing
groups, including their tuning reservations. Only report-owned return vias
without attached ground tracks can be removed; a shared return via is retained
unless every owning unit participates in the transaction. Fixed power and
unreported copper are retained. A launch conflict is evidence of the candidate
site's blockage, not evidence that no alternate topology exists.

For the synthetic six-layer checkpoint, run the following from the repository
root with `PYTHONPATH=src:tools` (Linux, because the fixture runner uses a
per-attempt SIGALRM budget):

```bash
python tools/recover_bga_congestion.py CHECKPOINT OUTPUT auto-joint --seconds 35 --limit 4
python tools/recover_bga_congestion.py CHECKPOINT OUTPUT select
python tools/verify_six_layer_bga.py OUTPUT
```

The fixture runner automatically enumerates single-blocker timing-group
exchanges, jointly reserves the two groups' launch banks, then tries both trunk
allocation orders. The resulting provisional reservations are not connected
signals. A candidate is selected only after both groups route, all original
plane outlines are refilled, the original connected terminal partitions are
preserved, total connectivity strictly increases, and every accepted timing
group passes its independent physical-path audit. The `diagnose`, `attempt`
and `joint` subcommands expose intermediate experiments, not production route
waypoints. This is a bounded fixture recovery search, not an exhaustive solver
or production milestone bypass. It currently enumerates one joint via-site
allocation per group exchange and does not negotiate multiple blockers jointly.

On the 74/110 checkpoint, LINK_15 could route after LINK_13 was removed, but
LINK_13 then could not be restored. Joint launch reservation and the same
channel/trunk search recovered both groups, producing a 78/110 checkpoint.
LINK_06/LINK_02 remained blocked in the bounded joint trial. A supplemental
1.8 V trace produced an independent 75/110 checkpoint but could not be merged
into the 78/110 checkpoint without losing geometry/connectivity; the 78-link
candidate is retained. No ball assignment, region or timing limit changed.

### Multi-blocker negotiation and existing-via supply repair

`tools/recover_bga_multi.py` enumerates distinct authorized conflict sets in
increasing number of obstructing routing units, interleaving target groups
at equal cost. It jointly reserves the displaced and requested timing banks,
tries bounded timing-group orders, and restores ordinary routing units. If
ordinary restoration fails, the failed nets receive first access in the next
trial. Full launch assignments can be excluded from the MILP with no-good
cuts; excluding a combination does not prohibit its individual via sites in
other combinations. The final gate requires strictly better connectivity,
preservation of all prior terminal partitions, fixed design inputs and
power region outlines, and the full physical timing audit. No intermediate
layout is committed. These are heuristic search bounds, not an infeasibility
proof. The ordinary-net restoration still relies on the existing router.

On the 78-link checkpoint, four tested two-unit exchanges failed; two
six-unit exchanges admitted valid timing trunks for LINK_05 and LINK_07,
but ordinary-net restoration prevented acceptance. Retrying other bank
assignments and restoration orders did not produce an accepted additional
timing group in this iteration.

A separate deterministic supply-repair trial avoids new through-via antipads
by searching single signal layers using only existing access vias. The
selected VDD_1V8 connection from U2:D5 to C5:1 uses seven 0.15 mm B.Cu
segments, 39.184 mm total, no new vias, and at most 45 degrees abrupt turn.
The original power polygons are refilled unchanged. All 30 supply terminals
and previous 78 required links remain connected: 79/110 native required
links, nine accepted timing groups, zero internal geometry findings. This
thin, long repair is a connectivity witness, not a current-capacity, voltage
drop, PDN, manufacturing or EMC qualification.

From the repository root, with `PYTHONPATH=src:tools`:

```sh
python tools/recover_bga_multi.py checkpoint output --min-blockers 2 --limit 4 --seconds 22 --max-orders 2 --max-allocations 1 --max-ordinary-orders 1
python tools/recover_bga_multi.py checkpoint output-heavy --min-blockers 6 --limit 2 --seconds 22 --max-orders 1 --max-allocations 1 --max-ordinary-orders 1
python tools/recover_bga_supply_no_vias.py checkpoint output-supply --seconds 8 --max-targets 4 --export
python tools/render_six_layer_bga.py output-supply
python tools/render_bga_supply_repair.py checkpoint output-supply
```

Use distinct output directories. `--start-plan` is an index into the sorted
candidate list for bounded continuation. No route waypoints or hand-selected
via coordinates are required. Native KiCad DRC and electrical verification
remain separate gates.

## Prospective channel allocation (experimental)

`routing.bga_global.allocate_bga_channels` enumerates physical ordered-bank
launches and local escape channels on allowed internal/bottom layers. It
selects compatible channel/site allocations together using a bounded MILP:
first complete timing-bank requests, then site-only pad coverage, then a soft
penalty for overlapping authorized regions on the same layer and local
channel cost. The overlap score is a coarse congestion estimate, **not** an
exact trunk capacity proof. The static launch catalog avoids repeated
whole-board audits during candidate generation; the selected proposal is
independently audited. Handoff discs are part of the candidate conflict
model, not native copper or permanent keepouts. Subsequent trunk search may
still invalidate a pending handoff. Reserved copper is physical and cannot
be occupied by a foreign net.

`route_reserved_channels` consumes only a selected reservation, regenerates
its exact geometry against the current board and rolls back atomically when
the trunk fails. A blocked reservation may be released; a consumed timing
channel cannot be released as if it were unused. The output is still a
prototype, not an arbitrary multilayer bundle router.

Run from the immutable original six-layer `baseline.json` and `intents.json`:

```sh
export PYTHONPATH=src:tools
python tools/benchmark_bga_global.py fixture output --seconds 12 --bank-limit 1
python tools/benchmark_bga_global.py fixture output-unbalanced --seconds 12 --bank-limit 1 --no-balance
python tools/recover_fresh_bga_ordinary.py fixture output-unbalanced output-released --seconds 5
```

The prospective pass covers via-requiring timing groups and ordinary/supply
site requests; direct-launch timing groups and ordinary trunks are routed
subsequently. Local channel coverage does not guarantee board completion.
The experiment must not overwrite the best audited prior checkpoint. The
ordinary release experiment removes only unused ordinary reservations from
the timing-only checkpoint, preserving accepted timing paths and supply sites.
Compare actual physical connectivity and native timing audits, not the number
of reservations. No AI-generated escape paths or waypoints are inputs.

### Mixed ordinary/timing escape channels (experimental)

The optional `ordinary_pads` argument to `allocate_bga_channels` enumerates
physical single-pad channels on the allowed signal layers, using the two
nearest package edges, interstitial launch offsets and bounded local
45-degree path alternatives. With mixed requests the MILP maximizes assigned
terminal coverage, retaining atomic timing-bank requests, rather than always
prioritizing timing requests. Supply sites remain separate site-only demands.
The candidate conflict model is conservative; it does not prove whole-net
or trunk routability. Ordinary reservations may be incomplete or unused.

`pcb-route-branch/1` may include `access_tracks` with `connected_access: true`,
mapping a terminal ID to the reserved final track ID (its `b` endpoint must
be on the routing grid). It is mutually exclusive with `access_vias` for
that terminal. The transaction independently verifies physical attachment,
requires the existing escape heading at departure/arrival within 45 degrees,
and limits all abrupt search turns to 45 degrees for this handoff mode.
The native kernel retains the original ABI; a second heading-aware entry
point and the Python fallback implement the stricter search. The historical
unconstrained routing mode remains unchanged. Physical connectivity and
angular checks are still required before accepting a complete board.

```sh
export PYTHONPATH=src:tools
python tools/benchmark_bga_global.py fixture output --mixed-channels --seconds 8 --bank-limit 1
```

Do not use the reservation count as a connectivity metric. Keep the best
verified PCB independently of any lower-scoring experimental output.

The unchanged six-layer mixed-channel experiment (`--seconds 8 --bank-limit 1`)
selected six timing-bank reservations, 25 of 38 ordinary pad channels, and
30 supply sites from 1,048 candidates and 29,916 pairwise conflicts. The
finite MILP reported zero optimality gap; allocation took 229.862 seconds.
The routed experiment completed nine timing groups and 13 of 18 ordinary
nets. The two isolated 3.3 V terminals left 28 of 30 supply terminals
connected. It has 449 tracks, 144 vias, and 75 of 110 required links, with
zero internal geometry findings and nine passing native timing audits.
This matches the previous balanced fresh-board connectivity but does not
surpass the retained 79-link checkpoint. The per-terminal objective can
reserve only one endpoint of a multi-terminal ordinary net; full-net
escape/trunk allocation and plane reachability remain open problems.

### Complete-net escape allocation (experimental)

Research motivation: [Simultaneous Escape Routing using Network Flow
Optimization](https://mnij.um.edu.my/index.php/MJCS/article/view/7006)
coordinates ordering and inter-pin capacity; [A Complete PCB Routing
Methodology with Concurrent Hierarchical Routing](https://ieeexplore.ieee.org/document/9586143/)
links layer assignment and escape order to subsequent area routing. AMD's
[UG1099 Layer Count Optimization](https://docs.amd.com/r/en-US/ug1099-bga-device-design-rules/Layer-Count-Optimization)
allows local neck-down inside breakout regions. The present change is an
incremental finite conflict MILP, not an implementation of either research
router. PathFinder's [negotiated congestion approach](https://www.sciencedirect.com/science/article/pii/B9780123705228500248)
suggests tracking actual channel demand and historical overuse in later work.

`complete_nets=True` requires every pad of each ordinary net in the request.
Equality constraints select either all of that net's channels or none, even
if one terminal has no candidate. Site-only requests have priority over
potential signal links; complete timing groups count their conductors and
complete ordinary nets count their required pad links. Soft layer-mismatch
and authorized-corridor overlap penalties break ties without forbidding
future layer changes. Report full, partial and unreserved ordinary nets
separately; reservation is not connectivity or power-plane reachability.
The legacy terminal-coverage mode remains available for controlled comparison.

```sh
export PYTHONPATH=src:tools
python tools/benchmark_bga_global.py fixture output --complete-nets --seconds 8 --bank-limit 1
```

A regression with an actual inner-layer keepout blocks one terminal of an
ordinary net. The terminal-coverage mode reserves its other terminal; the
complete-net mode reserves neither, retaining a different complete net.
The four prospective-channel tests pass. Full dense-board connectivity
has not yet been measured for this allocation mode.

### Complete ordinary trunk search and static reachability (experimental)

The [two-stage ordered escape routing study](https://doi.org/10.1145/3566097.3567901)
uses a capacity-aware global stage, while the [matching-based escape routing
work](https://scholars.lib.ntu.edu.tw/entities/publication/84cb474e-5460-4f5a-a1b7-208929c42bea)
incorporates variable design rules and channel-aware initialization. A
[survey of multi-net global routing](https://www.sciencedirect.com/science/article/pii/S0167926001000207)
discusses multi-terminal tree construction and the limitations of sequential
net ordering. These motivate the following incremental changes, not a claim
to have implemented those research algorithms.

- `route_ordinary_tree` searches alternative terminal pairs and backtracks
  when a later branch fails. A candidate must connect the complete net,
  preserve previous copper and terminal partitions, and pass geometry and
  angular audits. The branch-call budget is explicit; a blocked search is
  not proof of infeasibility. This still decomposes the tree into terminal
  pairs and accepts the first complete candidate, not an optimal Steiner tree.
- An optional `max_turn_deg: 45` branch policy uses the existing heading-aware
  kernel even without explicit track handoff. The normal legacy policy is
  unchanged. Angular auditing remains a track-junction check, not a full SI
  analysis of tees or copper geometry.
- `--ordinary-tree` enables the atomic tree search in the fresh-board
  benchmark. Entire unconsumed ordinary-net reservations may be removed
  after a failed search only if the existing connectivity is preserved.
- `--trunk-reachability` screens timing-channel candidates against continuous
  single-layer free-space components before the allocation MILP. It relaxes
  clearance slightly and ignores coupling, turn restrictions, tuning and
  other proposals. The filter is specific to the current common-trunk-layer
  model; it must not be used to exclude future arbitrary multilayer paths.
  It rejects a layer with a complete fixed wall even when both banks are
  locally legal. The regression then routes the group on the other layer.
  None of the selected timing-channel candidates in the dense iteration-8
  or complete-net iteration-9 plans failed this optimistic screen, either on
  the unrouted board or with all provisional reservations. Passing the screen
  is not evidence of available bundle width or detailed routability.

Controlled ordinary-tree rerun from iteration 8's exact timing checkpoint:
75/110 native links, zero internal geometry findings and nine passing native
physical timing audits. One previously isolated 3.3 V terminal was recovered,
but one ordinary branch was lost relative to iteration 8. The best 79-link
checkpoint is retained. The complete-net allocation selected 6 timing groups,
10 complete ordinary nets (21 terminals, no partial net reservations), and
30 supply sites from 1,048 candidates and 29,916 conflicts in 215.376 seconds.
The finite allocation MILP reported zero gap; this is not board-level
optimality.

The complete-net allocation benchmark finished at 68/110 native links,
seven of sixteen timing groups, thirteen of eighteen fully connected
ordinary nets, and 29/30 supply terminals in their largest connected
components. It used 381 tracks and 116 vias, with zero internal geometry
findings and seven passing native timing audits. This regresses the mixed
terminal-coverage result (75 links) and is not selected. The ordinary-tree
rerun reached 75 links with 398 tracks and 138 vias, 13 fully connected
ordinary nets and 29/30 supply terminals. The native timing audit passed
for all nine groups. The retained best remains 79/110. The static-screen
regression passes, but a fresh dense-board run with the screen enabled
has not been performed. The targeted regression batches reported 29
passes before static screening and seven with it; the batches overlap.
Neither experiment qualifies electrical SI/EMC/PDN or native KiCad DRC.

### Iteration 10: physical route portfolio and agent-guided exchange

[Simultaneous escape routing with a path-conflict graph](https://ieeexplore.ieee.org/document/10617655/)
and [two-stage ordered escape routing](https://www.sciencedirect.com/science/article/pii/S0167926024001342)
motivate the finite route-portfolio experiment. This is not an implementation
of those complete research algorithms. Select whole previously routed units
using a MILP over copper, drill, tuning-window and object-identity conflicts.
Require the prior connected units and hold supply copper fixed. The proposal
must still pass the physical and timing audits after plane refill. Ten
unchanged-fixture layouts supplied 105 distinct alternatives, with 1,184
pairwise conflicts and 19 fixed-copper conflicts. The MILP reported zero
optimality gap but only recovered the original 53 signal links plus 26
supply links. The 79/110 checkpoint was not improved.

Two targeted regression tests passed: a conflicting old route can be
replaced by a compatible alternative while adding another unit, and a
fixed through via blocks a conflicting route. The catalog is finite;
failure is not proof of physical infeasibility.

The subsequent agent-guided experiment explicitly chose SIG_11 (U1:F4 to
U2:H7), authorized temporary removal of SIG_04, and selected dogbone shifts
(+0.4,+0.4) mm and (-0.4,-0.4) mm at its two endpoints. The deterministic
router found the detailed path with B.Cu/In2.Cu as the initial layer set,
restored SIG_04, and refilled the original power outlines. This accepted
candidate has 80/110 joined links (414 tracks, 143 vias), zero internal
geometry findings and nine passing native timing audits. All 79 previously
joined links and fixed design inputs were preserved. Ordinary connectivity
is 16/18 and supply connectivity is 30/30; timing groups remain 9/16.
This is guided recovery, not a new autonomous-routing success.

Reproduce with `PYTHONPATH=src:tools`:
`python tools/benchmark_route_portfolio.py checkpoint-v6 out-portfolio other-checkpoints...`
and `python tools/benchmark_guided_bga.py checkpoint-v6 out-guided`,
then `python tools/verify_six_layer_bga.py out-guided`.
The guided script records fixture-specific decisions, not a production
approval bypass. Native KiCad DRC, SI, EMC and PDN qualification remain
unverified.
