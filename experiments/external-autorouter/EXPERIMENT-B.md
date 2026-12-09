# Experiment B: engineering-guided external routing

## Scope
Same 124-component STM32H750 D1 placement, six copper layers, three signal
layers, conventional 0.4064/0.2032 mm through vias, original schematic and
native rules as Experiment A. Only the power seed is protected; this is not
a full critical-signal or power-integrity design.

The explicit native power seed comprises 54 segments and 13 vias. Selected
widths are 1.00 mm entry trunk, 0.65 mm backlight trunk, 0.50 mm buck input,
0.40 mm switch paths and 0.80 mm buck output, versus 0.102 mm general routing.
Native seed verification: zero DRC violations, 439 open items versus 462
on the empty reference. Widths are provisional engineering choices.

## Exchange and verification
The seed exports as 53 DSN wires and 13 vias, type fix. Bidirectional
centerline/width/via audit allows 1.1 um DSN quantization. Freerouting omits
input-fixed geometry from SES; the raw imported board had 24 opens and 55
dangling-track findings. Restore the exact original 67 native objects after
rejecting duplicate/overlapping fixed geometry. Merged native result: zero
opens, zero parity issues, 54 dangling-track warnings. Four accepted
native-verified cleanup transactions: 54 -> 31 -> 2 -> 1 -> 0; no connectivity
regression and no seed alteration. Independent final refill/recheck: zero
opens, DRC findings and parity issues; all 67 protected UUIDs and parsed
objects identical, nonrouting object diff empty, original project/rules/
schematics unchanged. Nine unit tests passed.

Freerouting internal closure 332.59 s, 601.28 s elapsed with 10-minute
optimization cap; exported fully connected incumbent despite TIMED_OUT status.
No controlled runtime superiority claim.

| Metric | D1 | A cleaned | B cleaned |
| --- | ---: | ---: | ---: |
| Native opens / DRC / parity | 0/0/0 | 0/0/0 | 0/0/0 |
| Through vias | 740 | 509 | 502 |
| Segments | 5328 | 2360 | 2119 |
| Planar length mm | 4735.939 | 4728.294 | 4610.115 |

95 matched closed two-pad nets, A vs B: planar length 2795.730 -> 2740.031 mm,
vias 208 -> 205, segments 1330 -> 1214, bends 1009 -> 939, median stretch
1.173 -> 1.159. SDRAM subset length increased 1063.588 -> 1091.347 mm.

5 V centerline minimum-series-resistance proxy, assuming 35 um copper at
1.724e-8 ohm m and excluding pad/via resistance: entry to buck input capacitor
88.1 -> 9.5 mOhm; entry to buck VIN 75.1 -> 12.2 mOhm; entry to boost inductor
170.3 -> 26.3 mOhm. Not a solved DC PDN or thermal model.

## Limitations and next decision
Fixed component placement causes overly long switching paths, including
copper under IC packages. Feedback Kelvin sensing, power widths/via capacity,
actual stackup, timing, impedance, decoupling, EMC and thermal/fabrication
qualification remain unresolved. Five inherited ignored DRC checks retained:
missing courtyard, track_not_centered_on_via, tuning_profile_track_geometries,
footprint_filters_mismatch, footprint_type_mismatch. No new rule relaxation.
Visual plots reviewed; interactive HTML not independently browser-tested.

A preliminary C placement probe registered 265 reference ST BGA ball centers
(max residual 0.00002856 mm). Moving the memory center to the registered
reference position and testing four rotations worsened straight pad-distance
sum across 38 pairs from 860.316 to at best 1088.919 mm (+26.6%). Different
memory package and pin mapping matter. No C placement/routing accepted.
Next: adapt reference patterns to real pad geometry, optimize power cluster
placement, then test routing again. Avoid direct coordinate copying.

Final board SHA-256:
8767755fa8a27087e62c80881c4fcd6938f4de3462eccd4162508567d432809d.
Delivery stm32h750-guided-freerouting-experiment-b.zip contains native boards,
seed, DSN/SES, reproduction scripts, audits, DRC, plots and checksums.
Core adapters and regression tests are in guided/. No vendor binaries or
design archives committed. Production main unchanged.
