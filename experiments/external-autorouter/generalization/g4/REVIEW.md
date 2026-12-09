# G4 corrected physical-layout checkpoint

The manager clarified that via-in-pad is prohibited on ordinary component pins, not IC exposed thermal pads. Preserve intentional thermal arrays and solid exposed-pad zone connections. This supersedes the earlier overly broad restriction.

Private board corrected from G3. 23 ordinary solderable-pad annulus overlaps removed; final actual polygon audit has zero ordinary overlap, intentional IC thermal-pad associations exempted. All 106 numbered physical GND pad instances have explicit pad/track paths to via or plated-hole copper. Three IC exposed pad groups have solid zone-connect overrides. Both inner GND planes remain intact. Native KiCad 10.0.8 DRC, ERC, parity and connectivity report zero findings under inherited exclusions. Eight locked anchor poses, all schematic bytes and assembly side preserved. Four unlocked matching passives moved locally, and three silk warnings corrected. 624 tracks, 173 through vias, 0.70 mm minimum via-center spacing.

Actual stackup nominal outer dielectric 0.0994 mm, Dk 4.1, copper 35 um. Native KiCad calculator grounded CPWG 0.20 mm width/0.20 mm gap gives about 50.09 ohms at both RF frequencies. Coupled microstrip 0.19 mm width/0.16 mm gap gives 92.48 ohms at 100 MHz. Main USB trunks widened and zone pullback >=0.30 mm; constrained short launches and duplicate pad bridges retained. Single-ended TPMS feed shortened from 1.840 to 1.620 mm and straightened. Bare-conductor calculator cross-section only, mask/process/launch and nonuniform local reference effects not qualified.

Existing DC mesh solver run on stored native filled copper (no production solver changes). Provisional 290 mA 3.3 V rail at 60 C, 25 um barrel plating; 0.18/0.15 mm grids give 10.038/10.457 mV worst drop, convergence delta 0.420 mV within 2 mV, provisional 50 mV budget passes. Coarse modeled loss 1.835 mW. No isolated nodes. Earlier coarser pair did not meet the convergence criterion; final finer pair passed. No hardware, AC impedance, transient, temperature-rise or maximum-load qualification.

Final private package and standard self-contained review generated from exact final board and native reports. Archive verified, PDN board SHA-256 matches packaged PCB. No private geometry, screenshots or coordinate-bearing reports published. This is a corrected layout review candidate rather than manufacturing release.

## Subsequent human review: acceptance reopened

The manager identified arbitrary-angle repairs, shared ordinary GND drops,
and off-center exposed-pad vias. The existing connectivity audit did not
verify dedicated pad-to-via ownership and must not be used as evidence of
that requirement. The physical routing quality gate is not accepted.
See the [reusable G4 review record](../../../../skills/kicad-engineering/references/knowledge/g4-fanout-review.md). G4's native DRC and provisional DC results remain historical evidence for that exact board, not approval of a repaired revision.
