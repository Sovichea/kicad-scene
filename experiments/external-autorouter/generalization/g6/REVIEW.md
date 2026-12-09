# G6: expanded power copper and review visualization

Nine intentionally shaped native power zones on the outer layers expand six supply nets, adding 181.335 mm² of actual net copper in total. Five bottom switch-feed track segments replaced by continuous zone copper. All 93 footprint poses, 340 pads, 184 vias and 678 remaining tracks unchanged. Both inner ground copper geometries identical. Outer ground fill area decreases by 60.41 mm² on top and 111.31 mm² on bottom. The switching node is not expanded; examined same-layer RF and USB tracks are at least 0.31 mm away from new power fill. Native KiCad 10.0.8: zero DRC, opens, parity and ERC findings under five inherited ignored checks. Prior dedicated ground fanout geometry preserved. This is not an exhaustive optimization of every residual copper gap.

3.3 V net copper area increases from 74.178 to 178.238 mm². With the same provisional 290 mA DC load, 60 C copper and 25 um barrel plating, native stored fill analysis yields 3.198 mV (0.12 mm, 489955 nodes) and 3.203 mV (0.10 mm, 703144 nodes) worst load drop; convergence delta 0.00435 mV, provisional 50 mV budget passes. G5's fine 0.15 mm result was 10.454 mV; observed reduction 69.4 percent, at different mesh resolutions. Base mesh loss 0.732 mW. Local current-density convergence and AC, maximum-load, thermal, RF/USB and fabrication qualification remain pending.

Exported self-contained review uses neutral board and pad geometry, layer-based routing colors, sequential blue PDN scale, exact native copper clipping and exact 0.12 mm base mesh samples. The supplied older source snapshot was adapted locally to implement equivalent renderer and normalized fingerprint behavior from the current branch; this is not a test of the exact remote checkout. All four freshness fingerprints and DC result checksum verified. Twelve local PDN tests passed; browser DOM and interactive routing/PDN layer selections tested with Chromium using loaded HTML content (direct file navigation blocked by environment). No JavaScript errors. Private native project and evidence retained outside Git. No production solver changes or full CI claim.

## Subsequent manager review: power-first routing order

The manager identified unnecessary overlapping same-net track skeletons and
notches in the filled power polygon caused by ordinary signal vias. The G6
power copper was expanded after GPIO routing, so the resulting boundary
inherited ordinary routing constraints. The earlier DC result remains valid
for G6 but does not establish the desired routing workflow or geometric
quality. The manager requires intentional polygons after necessary critical
routing and before GPIO, with protection against unrelated tracks and via
antipads across layer spans. Route around them first; deliberately negotiate
local shape changes only where necessary and recheck. Provide isolated
actual filled copper views without redundant track shading, with PDN as a
separate quantitative overlay. No G6 board changes or new PDN results in
this policy checkpoint.
