# EFR32FG25 915 MHz FSK: investigated engineering knowledge

Recorded 2026-12-05 from compact-radio M1. Scope: B222 Clock Out silicon/package
variant, 3.3 V direct supply with integrated DC/DC disabled, constant-envelope
915 MHz FSK, ceramic balun and single-SPI flash. OFDM is excluded. This is
mixed-evidence knowledge, not an approved or electrically qualified design.

## Provenance

- [Original M1 investigation (e77cfa6)](https://github.com/Sovichea/kicad-scene/blob/e77cfa67c7c6341b68e29f3cc6f6b23fafad64a1/demo/compact-radio/M1-ELECTRICAL-REVIEW.md):
  detailed source registry, findings, calculations, and unresolved issues.
- [Candidate MPN and pin/net inventory (2ce260a)](https://github.com/Sovichea/kicad-scene/blob/2ce260a5f955f9706401a410b345e04ec15a0cfa/demo/compact-radio/M1-INTENT.json):
  56 instances; canonical parts array SHA-256
  11599eae30a5f41c3328d7db2399a172024c062768c55107261dfadebe64e4b8.
- [QFN land-pattern candidate (3a0bd88)](https://github.com/Sovichea/kicad-scene/blob/3a0bd88ad0802b8039b6ace92d82708b126e1a67/demo/compact-radio/library/footprints/Compact.pretty/EFR32FG25_QFN56_EP4.8.kicad_mod).
- M1 was BLOCKED / NOT_READY at these revisions. Historical schematic and
  routes were rejected. No hardware measurements or RF/thermal simulations.

## Source registry

For the Molex 47346-0001, the PCB front edge and connector mating face
are separate datums 0.70 mm apart. In the pinned KiCad 10.0.8 footprint,
these are local Y = 2.65 and 3.35 mm with 0° front-side orientation.
Use the PCB datum to derive the origin from Edge.Cuts and evaluate cable
access from the mating face. The
[compact radio anchor proposal](https://github.com/Sovichea/kicad-scene/blob/db99572e59669565decf70e675b55fec60de546d/demo/compact-radio/M3-ANCHORS.md)
records the checked nominal geometry.
[Molex SD-47346-001, sheet 1](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/473/47346/473460001_sd.pdf?inline=#page=1)

Consult original vendor documents for the actual design. Earlier PDF visual
access was incomplete. The review records the following sources:

- [EFR32FG25 datasheet](https://www.silabs.com/documents/public/data-sheets/efr32fg25-datasheet.pdf),
  Rev 1.2, tables 4.2, 4.35, 4.36, 5.1, 6.2, 6.3, 7.1, 7.2.
- [AN0002.2](https://www.silabs.com/documents/public/application-notes/an0002.2-efr32-efm32-series-2-hardware-design-considerations.pdf),
  Rev 2, sections 2.4, 2.5, 2.8, figure 2.12.
- [AN923.2](https://www.silabs.com/documents/public/application-notes/an923-2-series-2-subghz-matching-guide.pdf),
  Rev 0.8, section 5, figure 5.3; [BRD4270B-A05](https://www.silabs.com/documents/public/schematic-files/BRD4270B-A05-schematic.pdf),
  sheets 2 and 4; [AN928.2 RF layout](https://www.silabs.com/documents/public/application-notes/an928.2-efr32-series2-layout-design-guide.pdf).
- [AP2112 datasheet](https://www.diodes.com/assets/Datasheets/AP2112.pdf),
  DS39724 Rev 2-2; [Johanson balun](https://www.johansontechnology.com/docs/4422/Balun-0900BL15C0050001E.pdf)
  (legacy 0900BL15C050); [Macronix flash](https://www.mxic.com.tw/Lists/Datasheet/Attachments/8755/MX25R3235F%2C%20Wide%20Range%2C%2032Mb%2C%20v1.8.pdf), Rev 1.8.
- [ECS HF crystal](https://ecsxtal.com/products/crystals/surface-mount-crystals/ecs-390-cdx-1932-tr3/);
  [Epson LF crystal](https://download.epsondevice.com/td/pdf/td_xtal_32khz/FC3215AN_X1A0001610002_en.pdf);
  [Murata BLM03 model list](https://www.murata.com/-/media/webrenewal/tool/library/common-pdf/static-model/component-list-fb-s-2602.ashx?cvid=20260515010000000000&la=en-sg).
  Exact capacitor and RF passive MPN candidates are in the intent.

## Native schematic reproduction

At [e880619](https://github.com/Sovichea/kicad-scene/tree/e880619012b4837325330c311c63245f261b49a6/demo/compact-radio),
KiCad 10.0.8 confirmed 56 components, 206 physical pins, 47 connected
partitions and 18 explicit no-connects against the current M1 inventory.
C26 and C27 retain their electrical connections and emit actual native
DNP properties. The local flash symbol offsets the ground pin from the
long RESET/SIO3 field while preserving the stock pinout and electrical
types. Full-page plotting exposed RF drawing-frame crowding that earlier
cropped plots missed.

For portable native ERC, ship both project-local library tables with exact
resolved definitions. Embedded symbols alone left footprint-link findings
on this checkout. The reviewed build caches 15 exact native footprints
from the pinned catalogs and checks numbered pad identities for all 56
parts. Compare KiCad XML by pin partition, with explicit checks for
no-connect types, DNP properties and scoped interface names. KiCad exports
the reset net as `/Clock oscillators and reset/RESET`.

For the Clock Out QFN56 variant, the Rev 1.2 datasheet tables 6.2 and 6.3
support PA01/SWCLK (30), PA02/SWDIO (31), PA03/SWV (32, shown as SWO),
PD01/LFXTAL_I (55) and PD00/LFXTAL_O (56). The SPI wiring uses PC00 to
PC03 (1 to 4) following the BRD4270B serial-flash mapping and requires
matching firmware configuration. [EFR32FG25 datasheet](https://www.silabs.com/documents/public/data-sheets/efr32fg25-datasheet.pdf)
[BRD4270B UG536, section 5.4](https://www.silabs.com/documents/public/user-guides/ug536-brd4270b-user-guide.pdf#page=22)

These checks establish schematic and library interoperability. The
electrical margins and hardware checks below remain open.

## Package and component selection

Source-derived: QFN56 7 x 7 mm, 0.4 mm pitch, recommended EP land
4.8 x 4.8 mm, not generic EP3.2 x 3.2 mm. Internal pad 57 maps to
manufacturer VSS pad 0. Candidate has 56 perimeter pads 0.86 x 0.22 mm,
opposite rows 6.87 mm center-to-center. Candidate mask expansion 0.06 mm
gives mask web 0.4 - 0.22 - 2(0.06) = 0.06 mm. Nine 1.2 mm square
paste apertures give 9(1.2^2)/(4.8^2) = 56.25% paste coverage.
Mask/paste/via plan still requires assembly verification. Do not confuse
correct pad identities with approved land pattern or thermal behavior.

The compact radio M3 placement's PCB-local QFN uses 0.035 mm perimeter
mask expansion. The prior 0.06 mm expansion yielded 0.060 mm web and
triggered 51 manufacturer-aware mask web findings. With the same 0.4 mm
pitch and 0.22 mm pad width, the revised nominal web is 0.110 mm against
the selected JLCPCB profile's 0.100 mm minimum. Native and standalone
placement checks found no mask findings on the revised candidate. Copper,
paste and exposed-pad geometry were preserved.
[M3 placement evidence](https://github.com/Sovichea/kicad-scene/blob/db99572e59669565decf70e675b55fec60de546d/demo/compact-radio/M3-PLACEMENT.md)

Compact radio M4 found that the original checkpoint placement audit
projected courtyards onto a single plane. It rejected four front-to-back
projected overlaps despite clean native KiCad placement DRC. An
opposite-side courtyard projection and a physical lead, drill or
copper clearance violation are separate checks. With side-aware courtyard
checks, the same approved board and TX launch passed the checkpoint and
native DRC. The regression test also detects a short between a back-side
pad and a plated through-hole land.
[M4 routing evidence](https://github.com/Sovichea/kicad-scene/blob/db99572e59669565decf70e675b55fec60de546d/demo/compact-radio/M4-ROUTING.md)

BLM03AG700SN1D and BLM03PG330SN1D require 0201, not 0402. Recorded
maximum DCRs 0.4 and 0.09 ohm, current ratings 200 and 750 mA. Verify
actual bias, transient behavior and vendor ratings for the new design.

## Direct supply and pin-specific decoupling

Device-specific source findings and candidate implementation:
- VREGVDD(44) and DVDD(46) shorted, VREGSW(43) NC; disable DC/DC.
- IOVDD0/1/2(8/41/50): local 100 nF + 1 uF per pin group.
- AVDD(47): 10 nF + 1 uF. DVDD needs at least 2.7 uF effective bulk;
  candidate DVDD and VREGVDD each use 100 nF + 10 uF.
- DECOUPLE(42): internal regulator output, ground capacitors only,
  effective total 0.75–2.75 uF; nominal 100 nF + 1 uF.
- RFVDD(16): ferrite with 1 uF + 100 pF downstream; PAVDD(22):
  470 nF + 100 pF upstream, 100 pF downstream of separate ferrite.
  RFVSS(17), PAVSS(19), VREGVSS(45), EP share ground.
- Recorded PA range 3.0–3.8 V constant envelope; 3.45–3.8 V OFDM.
  Require PAVDD >= RFVDD. 3.3 V nominal is not proof of dynamic margin
  or relative rail voltage. The two-ferrite ordering remains unverified.

Map each bypass to its actual supply pin and return; do not substitute an
undifferentiated bank. Candidate uses mostly 0603 bypass and 0805 bulk.
Obtain exact part DC-bias, temperature, tolerance and aging evidence.
LDO input/output must meet effective capacitance requirement as well.

## Power-budget screening and formulas

Proposal: dedicated current-limited USB power 4.75–5.25 V; 0–40 C;
150 mA total allocation = MCU/radio 120 + flash 15 + external 10 +
reserve 5 mA. Allocations are not guaranteed device-current maxima.
Do not use DC/DC-enabled TX current as a direct-supply worst case.

P_loss = (V_in - V_out)*I_load + V_in*I_q.
T_j_est = T_ambient + theta_JA*P_loss.
At 5 V, 3.3 V, 150 mA ignoring I_q, P_loss = 0.255 W.
With AP2112 reference theta_JA 184 C/W, rise = 46.92 C.
At 5.25 V, assumed V_out_min 3.23 V, 150 mA and I_q 80 uA,
P_loss = 0.30342 W; T_j_est = 95.83 C at 40 C ambient.
This is a reference-board thermal estimate, not a measured junction
temperature or a guaranteed worst-case design bound.

Ferrite drop = I*R_DCR. FB2 0.09 ohm at allocated 150 mA gives
13.5 mV. With assumed additional 100 mV copper/transient loss,
V_PA_screen = 3.23 - 0.0135 - 0.100 = 3.1165 V; 116.5 mV above
3.0 V. Neither the 100 mV budget nor relative RFVDD/PAVDD is verified.
Calculate separate rail load ranges and dynamic behavior, not just
total current. AP2112 candidate uses 2 x 1 uF nominal on each side;
verify the required minimum 1 uF effective. The regulator current
rating is not a board/header load rating. No back-power, USB enumeration
or reverse-protection claim.

## Clock, reset and flash

ECS-390-CDX-1932-TR3 candidate: 39 MHz, 10 pF CL, 35 ohm max ESR,
2016 package; below recorded FG25 60 ohm ESR limit at 39 MHz/10 pF.
Epson X1A000161000216 candidate: 32.768 kHz, 9 pF CL, 50 kohm max ESR
through 85 C, 3215; recorded LFXO gain 1 range 6–10 pF, 100 kohm max.
Use internal tuning; inherited 12 pF external capacitors are DNP options.
Verify exact package terminals, pad geometry, parasitics, firmware
load tuning and startup. For a two-capacitor Pierce network,
CL ≈ C1*C2/(C1+C2) + C_stray; do not double-load an internally tuned
oscillator or use this approximation as startup proof.

MX25R3235FM1IL0 candidate 1.65–3.6 V, 150 mil 8-SOP; single SPI,
WP#/RESET# pulled high, local supply bypass. Pin sequence CS#, SO,
WP#, GND, SI, SCLK, RESET#, VCC. Changing 330 kohm CS pull-up to
10 kohm: at assumed 2 uA leakage, drop changes from 0.66 V to 0.02 V
(V = I*R). Reset 10 kohm/100 nF nominal tau = 1 ms; verify timing
and debugger drive, not only RC constant.

## 915 MHz matching

AN923.2 figure 5.3 supports the ceramic-balun topology. Starting values:
each differential leg 0.8 nH, 0.9 nH paralleled by 5.7 pF,
220 pF series DC block; 4.2 pF differential bridge; ceramic 1:1 balun
0900BL15C0050001E (legacy 0900BL15C050); 2.2 pF, 7.5 nH, 4.4 pF
unbalanced match and 18 nH RX branch. Check exact connections against
reference figure, device variant, part tolerance/Q/SRF and actual
layout. Alternate in A05 is not necessarily fitted. Treat values and
MPNs as candidates until verified. Plan 50-ohm feed against actual
stackup, local shunt return and protected reference copper. Conducted
testing into 50 ohm before any permitted on-air operation; no RF
performance, regulatory or impedance qualification is claimed.

## Actual evidence and remaining work

Prior candidate inventory checked with repository part tooling:
56/56 instances have matching intended pin, symbol pin and numbered pad
sets; 14/16 distinct combinations clean, 2 info-only repeated-pad
notices for SMA ground and USB shield. 47 nets, 18 intentional NCs,
no singleton nets. These are structural checks, not circuit validation.

Open at the source revision: exact vendor part/lifecycle and passive
characteristics, effective capacitance, relative rail voltage, supplier
land geometry/assembly, DNP export, and hardware thermal/clock/RF
qualification. Consult current project review for later evidence.
A new design must recheck applicability, regenerate calculations and
independently satisfy its own human milestones.

## Superseding correction pass (2026-12-05)

See [second correction pass and explicit calculations](https://github.com/Sovichea/kicad-scene/blob/275ab081378a9aee0a86671115fa8d12d34863ad/demo/compact-radio/M1-ELECTRICAL-REVIEW.md#second-correction-pass-lifecycle-bias-screening-and-supply-dependencies)
and [revised component intent](https://github.com/Sovichea/kicad-scene/blob/2a1d2438653c5c4451d84bc3aeaab921e377b794/demo/compact-radio/M1-INTENT.json).
The new canonical parts array digest is
42f558c6d4274167b74cb08f44aa1651a810e4cb9736e0016fa57b8f6054daba.
Prior MPN selections are superseded: GRM188R71H104KA93D ->
GRM188R72A104KA35D (100 nF); GRM188R71C105KE15D ->
TDK C2012X7R1H105K125AB (1 uF, now 0805, listed in production);
GRM21BR71A106KE51K -> GRM21BR71A106KA73K (10 uF).
Three old part numbers are listed obsolete. Replacement status is not
a blanket supplier/assembly acceptance. Actual 16-pair / 56-instance
pin-pad checks reran; 14 clean exits and two connector repeated-pad info
notices. All intended pin identities still match.

Reusable capacitance screening: if f is the non-bias derating factor
and b is the bias-retention fraction, C_eff_screen = C_nom*f*b.
For assumed factors 0.90 tolerance, 0.85 temperature, 0.95 aging,
f=0.72675. Required b: LDO 2 uF -> 1 uF, 68.80%; DVDD 10 uF ->
2.7 uF, 37.15%; DECOUPLE 1.1 uF -> 0.75 uF, 93.82% (equal
retention assumption). DECOUPLE no-bias upper screen 1.3915 uF,
not a guaranteed bound. Do not extrapolate these screening margins
to an exact part without actual voltage/temperature characteristics.
Use actual internal regulator output voltage for DECOUPLE.
Vendor numeric bias curves were not recovered, so capacitance remains
open. TDK [characterization sheet](https://product.tdk.com/system/files/dam/doc/product/capacitor/ceramic/mlcc/charasheet/c2012x7r1h105k125ab.pdf)
and Murata [model family](https://ds.murata.com/simsurfing/mlcc.html?partnumbers=%5B%22GRM21BR71A106KA73%22%5D)
are starting points.

Voltage dependency: RFVDD allowed range 1.71 V to PAVDD; PAVDD >= RFVDD,
DVDD >= DECOUPLE, IOVDD2 >= IOVDD0 when USB is unused. From separate
beads on the same upstream rail, V_PA - V_RF = I_RF R_RF - I_PA R_PA
plus distribution-drop differences, ignoring dynamics. For example,
100 mA PA current and approaching-zero RF current would create a
negative 9 mV difference through 0.09 ohm PA bead; this is a mathematical
counterexample, not an observed operating mode. Need real current bounds,
min/max component impedance, startup/shutdown and transients. A lower
dedicated RF rail is an alternative, not the currently accepted topology.
AP2112 3.3 V electrical-table screenshot verified: 1.5% accuracy under
listed conditions, load regulation max 1%/A, line max 0.1%/V, dropout
max 200 mV at 300 mA, max 80 uA IQ at no load and specified input.
Do not combine these into an unconditional guaranteed output bound.

Johanson 36S0022A Rev 3.0 (2025) confirms legacy mapping and pin functions,
800–1000 MHz 1:1 50 ohm balun, 1.2 dB maximum insertion loss.
ECS Rev 2 confirms ±8 ppm initial, ±13 ppm temperature, ±3 ppm five-year
aging; 100 uW drive. Epson 2025-06-11 confirms 50 kohm max ESR through
85 C, 60 kohm through 105 C, 0.5 uW max drive. Manufacturer dimensions
still need visual supplier land-pattern comparison; no fresh RF
simulation, hardware or thermal qualification. M1 remains BLOCKED.

The source design reproduces the seven-sheet schematic and the 21.4 by 53 mm
layout with 56 footprints, 401 track segments, 88 vias and two plane outlines.
The pinned libraries and authoring scripts generate the native project.
The source-native build passed standalone ERC, parity and DRC, and KiCad
reported zero ERC violations, DRC violations, unconnected items and
schematic parity issues. [Historical schematic checks](https://github.com/Sovichea/kicad-scene/blob/db99572e59669565decf70e675b55fec60de546d/demo/compact-radio/review-m2/REVIEW.md)

## Native render model coverage

The current source generates 56 footprints, 416 segments, 104 vias and eight
zone outlines. The native generator restores model references from the same
footprint library used for schematic generation. The installed KiCad 10.0.8
models cover the stock components. The SMA uses the 132134-10 visual stand-in,
and the 7 × 7 mm QFN uses a stock 0.4 mm pitch model with a different exposed
pad size. The local balun model uses the manufacturer's 2 × 1.25 × 0.70 mm
package dimensions. These models provide visual packaging context.
[Johanson mechanical drawing](https://www.johansontechnology.com/docs/4422/Balun-0900BL15C0050001E.pdf#page=2).

The footprint fingerprint omits the model nodes. The canonical schematic,
placement, copper, and rule fingerprints matched the source baseline.
Standalone ERC, DRC and parity passed. KiCad reported the same three
dangling-via warnings as the pre-change build. The current native board
and PNG hashes are in the
[render manifest](../../../../demo/compact-radio/export/render/manifest.json).
