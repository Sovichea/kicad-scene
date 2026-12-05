# Compact radio M1: electrical-design correction record

Status: BLOCKED / NOT_READY. The prior single-sheet composition and routing
checkpoints are rejected as design acceptance evidence. Do not start schematic
composition (G2), placement or routing until G1 passes and the human approves M1.
This file records the candidate corrections; it is not a claim of acceptance.

## Baseline and scope

Baseline compose.mjs blob: d9d6323-era composition, current source blob
63dfd7fbf05ac240dcbcc45c251783723c703033 (confirm against the current file).
Confirmed scope (human decision, 2026-12-05): 915 MHz constant-envelope FSK
only; OFDM is out of scope. Retain the 3.3 V direct-supply architecture.
Existing scope: 915 MHz breadboard demonstration, USB Micro-B power only,
3.3 V regulated rail, 21.4 x 53 mm nominal board, two 12-pin 2.54 mm headers
17.78 mm apart, SMA, SWD and SPI flash. Preserve connector pin identities.
Do not infer mechanical approval from these dimensions. Do not claim
Wi-SUN interoperability, RF output power, regulatory approval or hardware
qualification. No prior human milestone approval is recorded.

## Source evidence

1. Silicon Labs EFR32FG25 data sheet, Rev 1.2, tables 4.2, 4.35, 4.36,
   5.1, 6.2, 7.1 and 7.2:
   https://www.silabs.com/documents/public/data-sheets/efr32fg25-datasheet.pdf
2. Silicon Labs AN0002.2 Rev 2, sections 2.4, 2.5, 2.8, figure 2.12:
   https://www.silabs.com/documents/public/application-notes/an0002.2-efr32-efm32-series-2-hardware-design-considerations.pdf
3. BRD4270B-A05 sheets 2 and 4:
   https://www.silabs.com/documents/public/schematic-files/BRD4270B-A05-schematic.pdf
4. Diodes AP2112, DS39724 Rev 2-2:
   https://www.diodes.com/assets/Datasheets/AP2112.pdf
5. Johanson 0900BL15C050 Rev 2.1:
   https://www.johansontechnology.com/datasheets/0900bl15c050/0900bl15c050.pdf
6. Macronix MX25R3235F Rev 1.8:
   https://www.mxic.com.tw/Lists/Datasheet/Attachments/8755/MX25R3235F%2C%20Wide%20Range%2C%2032Mb%2C%20v1.8.pdf
7. Murata BLM03 model list (0603 metric / 0201 inch):
   https://www.murata.com/-/media/webrenewal/tool/library/common-pdf/static-model/component-list-fb-s-2602.ashx?cvid=20260515010000000000&la=en-sg
8. ECS candidate HF crystal:
   https://www.ecsxtal.com/store/pdf/ECS-390-CDX-1932.pdf
9. Epson candidate LF crystal:
   https://download.epsondevice.com/td/pdf/td_xtal_32khz/FC3215AN_X1A0001610002_en.pdf

## Verified defects and proposed electrical corrections

- U1 selected package is QFN56 7 x 7 mm, 0.4 mm pitch. Current footprint
  EP3.2x3.2 is incorrect relative to manufacturer 4.8 x 4.8 mm recommended
  land. Corrected local candidate Compact:EFR32FG25_QFN56_EP4.8 has all 56
  perimeter pads 0.86 x 0.22 mm, center spacing 6.87 mm across opposite
  rows, 4.8 mm square ground land and 0.06 mm mask expansion. Pin 57 is the
  existing internal convention for manufacturer exposed VSS pad 0; retain
  explicit mapping. No exact EP4.8 stock footprint found in installed
  KiCad 10.0.8 library. Local candidate was compiled and catalog verified;
  all 57 copper IDs match the symbol. Actual component render was viewed.
  Nine 1.2 mm square paste windows (56.25% area) are a proposed stencil
  pattern, NOT a manufacturer recommendation. Via-in-pad and mask web
  (0.06 mm nominal between adjacent outer pad openings) require assembler
  approval. Footprint is not yet selected by the rejected generator.
- FB1/FB2 BLM03AG700SN1D and BLM03PG330SN1D are 0201 parts, not 0402.
  Select the actual 0201 land patterns with RF supply exception to the
  generic 0402 policy. Their listed maximum DC resistances are 0.4 and
  0.09 ohm and current ratings 200 and 750 mA respectively; check bias
  and transient behavior for the actual rail currents.
- Direct supply: VREGVDD (44) and DVDD (46) must be shorted; current
  net intent meets this, VREGSW (43) stays unconnected. VMCU supplies
  IOVDD0/1/2 (8/41/50), AVDD (47), VREGVDD and DVDD. DECOUPLE (42)
  is internal-regulator output, exclusively 1 uF + 100 nF to ground
  (effective allowed total 0.75–2.75 uF). RFVDD (16) and PAVDD (22)
  use separate ferrite filters; VSS, RFVSS (17), PAVSS (19), VREGVSS
  (45) share ground. Require PAVDD >= RFVDD across relevant operating
  conditions. Confirm firmware disables internal DC/DC.
- Current PA filter C3/C4 upstream and C5 downstream of FB2 corresponds
  to AN0002.2 fig. 2.12; keep 470 nF + 100 pF upstream, 100 pF
  downstream. FB1 RFVDD output 1 uF + 100 pF matches table 2.4.
  Map each bypass pair to its specific supply pin. DVDD needs at least
  2.7 uF bulk effective capacitance; allocate an appropriate rated
  capacitor plus local 100 nF. AVDD needs its own local pair.
  Do not treat the undifferentiated VMCU capacitor bank as evidence.
- 3.3 V is inside the constant-envelope PA operating range (3.0–3.8 V).
  OFDM PA requires 3.45–3.8 V. Do not claim OFDM support on the existing
  3.3 V architecture. Human confirmed constant-envelope FSK only on 2026-12-05, preserving
  existing 3.3 V connector supply. OFDM is explicitly excluded; no
  additional PA rail is required for the confirmed modulation scope.
  Verify actual PAVDD/RFVDD voltage margins under load.
- AP2112K-3.3 pin map (VIN 1, GND 2, EN 3, output 5, unused 4)
  is compatible with current intent. Nominal 2 x 1 uF at each side
  must provide at least the required effective capacitance over bias
  and temperature. SOT25 thetaJA 184 C/W is a reference thermal figure,
  not an actual PCB measurement. At 5 V input, 3.3 V output and
  150 mA total load, estimated dissipation is 0.255 W and temperature
  rise 47 C under that reference condition. Define worst-case total
  current and ambient; no 600 mA board/header rating. Retain USB power
  only, no upstream powering from header, no host USB enumeration
  or reverse-current protection claim. Specify dedicated supply
  capability and permissible external GPIO/rail load.
- Flash MX25R3235FM1IL0 is the candidate exact 150 mil 8-SOP,
  1.65–3.6 V, reset-option device. Current pins 1 CS#, 2 SO, 3 WP#,
  4 GND, 5 SI, 6 SCLK, 7 RESET#, 8 VCC agree with datasheet.
  Verify actual land pattern, pull-up sizing, maximum operating current,
  SPI frequency and firmware before gate acceptance. Add clear local
  bypass at U2. No QSPI claim with hard pull-ups on WP#/RESET#.
- X1 candidate ECS-390-CDX-1932-TR3, 39 MHz, CL 10 pF, 35 ohm
  ESR max, 2.0 x 1.6 mm (not existing 3225). Verify its actual
  terminal mapping and land pattern; on-chip oscillator load tuning
  per FG25. X2 candidate Epson X1A000161000216, 32.768 kHz,
  CL 9 pF, ESR max 50 kohm over -40 to +85 C; 3.2 x 1.5 mm.
  Prefer on-chip load tuning (gain range 6–10 pF); reassess/remove
  external C26/C27 12 pF rather than blindly retaining them. Confirm
  stray capacitance, start-up and tuning in firmware.
- RF ladder nominal values align with 915/920 MHz typical network
  (0.8/0.9 nH, 5.7 pF parallel, 4.2 pF bridge, 220 pF DC blocks,
  7.5 nH, 2.2/4.4 pF, 18 nH RX). CR1 is DNP in typical circuit.
  A05 lists Johanson alternate U8 as not mounted; default reference
  transformer is a different component. Alternate 1:1 balun requires
  exact part/land-pattern confirmation and RF network verification.
  Select exact RF BOM including tolerance/Q/SRF and provision for
  matching/tuning; do not claim equivalent performance. Preserve
  50-ohm feed and calibrated conducted testing requirement.

## FSK-only correction pass: candidate electrical intent

Candidate: [M1-INTENT.json](M1-INTENT.json), commit
`2ce260a5f955f9706401a410b345e04ec15a0cfa`. The full candidate part array
has canonical sorted-key compact JSON SHA-256
`11599eae30a5f41c3328d7db2399a172024c062768c55107261dfadebe64e4b8`.
The GitHub content was cross-checked against the locally checked candidate.
It is proposed electrical intent, not the schematic generator's input yet.
The rejected compose.mjs remains unchanged.

### Agent-selected operating envelope (proposal, not measured rating)

- Dedicated current-limited 4.75–5.25 V source, USB Micro-B power only.
- Indoor lab, 0–40 °C ambient; 3.3 V rail, internal DC/DC disabled.
- 150 mA total rail design budget: MCU/radio 120 mA, flash 15 mA,
  combined external GPIO/header loading 10 mA, reserve 5 mA.
  These are allocations to validate, not guaranteed device current maxima.
  Do not reuse DC/DC-enabled TX current figures as direct-supply maxima.
- FSK only. Conducted commissioning into a 50-ohm load, initially at
  0 and 12 dBm settings; 16 dBm is a device capability target, not
  an output power guarantee. No unqualified on-air or compliance claim.
- VMCU pin is output/reference only. No back-powering. 3.3 V logic;
  debugger reset open-drain; no separate high-voltage interface claim.

At the allocated 150 mA and an assumed minimum 3.23 V LDO output,
5.25 V input and 80 uA quiescent current give approximately 0.303 W.
Using the datasheet's reference 184 °C/W thermal resistance gives an
estimated 95.8 °C junction at 40 °C ambient, not a PCB thermal result.
FB2 maximum DCR 0.09 ohm gives at most 13.5 mV drop at that allocation.
With 100 mV separately allocated for copper/connector/transient losses,
the PAVDD screening estimate is 3.1165 V, above the 3.0 V constant-envelope
minimum. The 3.23 V assumption and 100 mV allowance are design targets,
not proven dynamic limits. Relative RFVDD <= PAVDD is still unresolved:
using separate beads from the same supply does not prove the inequality
through every load transition. Resolve this without silently adding a
new supply architecture; reference topology and actual rail validation
remain required.

### Component and topology corrections

- Candidate exact package choices and pin intent recorded for all 56
  instances. U1 uses the corrected device-specific 4.8 mm exposed-pad
  footprint. Preserve the existing B222 clock-out package variant,
  which supports FSK; firmware must not select OFDM.
- FB1, FB2 and LR1 use 0201 footprints. X1 now specifies the ECS 39 MHz,
  10 pF, 35 ohm max ESR 2016 crystal. Its ESR is below the FG25 60 ohm
  limit at 39 MHz/10 pF. X2 specifies the Epson 9 pF, 50 kohm max
  through 85 °C crystal; FG25 LFXO gain 1 supports 6–10 pF and
  100 kohm ESR. C26/C27 are DNP tuning positions, not fitted 12 pF
  capacitors. Tune internal load capacitors in firmware; verify land
  geometry, startup, parasitics and frequency in subsequent checks.
- Map each bypass capacitor to its actual pin. IOVDD0/1/2 get 100 nF
  and 1 uF per group; DVDD and VREGVDD get local 100 nF and proposed
  10 uF bulk parts (short their rails as required); AVDD gets 10 nF
  and 1 uF; DECOUPLE gets 100 nF and 1 uF; flash gets C18 locally.
  Use 0603 for most bypass caps, 0805 for 10 uF, rather than presume
  0402 effective capacitance. Candidate exact parts are in the JSON.
  Vendor DC-bias/lifecycle confirmation remains pending.
- R2 is 10 kohm instead of 330 kohm. With 2 uA leakage, 10 kohm
  drops 20 mV compared to 660 mV across 330 kohm. Preserve the 10 kohm
  reset pull-up and 100 nF filter (nominal 1 ms time constant).
  Single-SPI flash only with WP# and RESET# pull-ups; verify firmware
  timing and logic levels. Candidate MPN is MX25R3235FM1IL0.
- Additional primary reference: Silicon Labs AN923.2 Rev 0.8 section 5,
  figure 5.3 expressly recommends the 915 MHz ceramic-balun topology.
  https://www.silabs.com/documents/public/application-notes/an923-2-series-2-subghz-matching-guide.pdf
  This supports the alternate ceramic-balun architecture, but does
  not demonstrate equivalent RF performance on this compact board.
  Keep the nominal ladder values; selected exact RF part candidates
  are recorded. Check Q, SRF, tolerance, lifecycle and mounting
  recommendations before claiming final part acceptance. Some reference
  PDF screenshots were unavailable. No RF simulation or measurement
  was performed.

### Actual local checks on candidate component inventory

Source baseline blob matches the GitHub compose.mjs blob. Executed the
repository's `kicad-scene part` checks for 16 distinct symbol/footprint
combinations using the resolved native symbol definitions from the existing
export, KiCad 10.0.8 Lite stock footprints, and local Compact library.

- All 56 component instances have exact matching intended pin, symbol
  pin and numbered footprint pad sets.
- 14 of 16 combinations returned clean status (54 instances).
- J1 (four pads numbered 2) and J2 (six pads numbered SH) returned
  info-only repeated-pad notices. Their pin sets match. Retain these
  notices; do not claim all CLI exits were zero.
- All 57 U1 symbol pin names match the Clock Out package pin table
  including the explicit internal 57-to-manufacturer-0 ground land
  convention. SWD and LF crystal pin functions checked against table 6.3.
- The candidate preserves 47 named nets and 18 intentional no-connect
  pin identities; there are no singleton nets.
- These tests do not check supplier land dimensions, actual schematic
  layout, native ERC/DRC or physical RF/thermal functionality.

## G1 checklist status

| Check | Result | Evidence |
| --- | --- | --- |
| Requirements and operating limits | PASS for proposal | Human-confirmed FSK-only scope; explicit bounded lab, current and interface assumptions above |
| Exact parts, pin functions, footprints and NCs | PENDING | Candidate inventory, actual 56/56 pin-set matches and corrected footprints; manufacturer land geometry and full part/lifecycle review still open |
| Power tree, signal direction and functional circuits | PASS (architecture only) | Explicit rail/pin associations, manufacturer matching and filtering references |
| Critical values and operating margins | PENDING | Preliminary power/thermal and oscillator checks; effective capacitance, relative RFVDD/PAVDD, RF parts and load verification not closed |
| Net/pin intent and qualification limitations | PASS for candidate | Explicit candidate JSON, unchanged 47-net / 18-NC intent and recorded restrictions |

Agent decision: BLOCKED / NOT_READY. The next work is the remaining
supplier land and capacitor/RF evidence, including relative supply-voltage
constraints. Do not submit M1 as a completed milestone yet. Do not start
schematic composition, placement or routing before mandatory G1 checks
pass and explicit human M1 approval is recorded. Old exports and routing
checkpoints are rejected historical candidates, not milestone evidence.
