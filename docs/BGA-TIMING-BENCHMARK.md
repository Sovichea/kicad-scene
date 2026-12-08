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
