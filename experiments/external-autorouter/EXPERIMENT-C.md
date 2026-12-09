# Experiment C: reference-informed placement

Scope: retain Experiment B's six layers, original outline, electrical topology,
native rules, 115 fixed footprints, and all 67 protected power copper objects.
Move only SDRAM U3 and C35–C42. The ST MB1381B reference is registered by
265 physical MCU ball correspondences, maximum residual 0.00002856 mm.
Do not redistribute reference source archives. Re-extraction and registration
reproduced exactly. Source SDRAM package and resistor topology differ.

## Placement evidence

Bounded 0.5 mm grid, four rotations, rigid memory cluster, native courtyard
bounds and soft reference direction. 23,942 geometrically feasible candidates.
Selected center (148,113.5) mm versus (154,117) mm, unchanged rotation.
Actual 38-pair direct distance sum 860.316 -> 674.315 mm; crossing proxy
106 -> 58; maximum pad separation 36.192 -> 31.319 mm.
Facing courtyard overlap 10.45 -> 16.09 mm, gap 8.15 -> 4.65 mm.
Distance-only winner 666.291 mm/65 crossings; distance plus crossings
666.335 mm/61 crossings; reference-weighted 674.315 mm/58 crossings.
Crossing-only winner (167.5,93) mm, 863.601 mm/19 crossings. This alternate
passes placement DRC but was not routed. No claim of isolated reference
prior benefit or global optimality. All 708 pad positions, nets and layers
audited; 115 fixed footprint objects unchanged. Nine moved definitions differ
only in position. Native seed 439 open items, zero findings/parity.
Negative controls rejected unauthorized pose and pad-net changes.
18 relevant core tests and nine earlier adapter tests passed.

## Routing

Freerouting 2.6.0, 0.102 mm trace/clearance policy, 0.4064/0.2032 mm
conventional vias, three signal layers, NC filtering and protected seed.
Routing 295.24 s, optimization 268.82 s, job completed 564.79 s.
Raw SES import: 24 opens, 62 findings, zero parity (fixed input omitted).
Restore exact seed: zero opens, 61 dangling-track findings, zero parity.
Four accepted cleanup transactions 61 -> 35 -> 4 -> 3 -> 0, no opens.
Independent final refill/recheck: zero reported findings, opens and parity.
All seed geometry preserved. Five inherited ignored checks retained.

| Metric | D1 | A | B | C |
| --- | ---: | ---: | ---: | ---: |
| Through vias | 740 | 509 | 502 | 492 |
| Segments | 5328 | 2360 | 2119 | 2091 |
| Planar length mm | 4735.939 | 4728.294 | 4610.115 | 4437.166 |

SDRAM 38-net B -> C: 1091.347 -> 850.352 mm, 83 -> 84 vias,
536 -> 455 segments, 420 -> 341 degree-two bends.
16 data-net planar spread 14.083 -> 14.892 mm; clock length 47.402 mm.
95 matched nets: 2740.031 -> 2551.030 mm, 939 -> 903 bends,
median stretch 1.159 -> 1.194. ETH subset worsens 208.792 -> 234.161 mm.
Protected 5 V resistance proxy unchanged. No timing or electrical signoff.
Single-run durations not a controlled speed comparison; B optimizer timed out.

Final native board SHA-256:
9eb9be4f3d3350fbbec298d028abb2e126677f2ac9fac4804a7c917803575d03.
User deliverable stm32h750-reference-informed-experiment-c.zip includes
selected native board, unrouted alternate, actual placement geometry,
command and SES, independent reports, comparison plots and scripts.
Interactive review exported, not browser-tested.

Stop the bounded A/B/C PoC. Integrate proven orchestration, selective copper
protection, verified cleanup and candidate placement metrics behind a
separate experimental backend interface before deciding production adoption.
Do not rebuild general-purpose pathfinding. C is not a professional layout
signoff: timing, actual stackup/impedance, SI/PI, power, mechanics, thermal,
EMC and fabrication requirements remain open. Main and production engine
unchanged.
