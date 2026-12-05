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

## G1 checklist status

| Check | Result | Evidence |
| --- | --- | --- |
| Requirements and operating limits | PENDING | FSK-only scope confirmed by human; current/ambient and interface budgets not frozen |
| Exact parts, pin functions, footprints and NCs | FAIL | U1 and bead mismatches identified; U1 candidate created, remaining selections not all verified |
| Power tree, signal direction and functional circuits | PASS (architecture only) | Explicit rails/pins and RF/SPI/clock topology identified above |
| Critical values and operating margins | PENDING | Partial calculations above; capacitor bias, supply transients, oscillator loading and RF BOM outstanding |
| Net/pin intent and qualification limitations | PENDING | Existing intent inspected; corrected exact part/net inventory not yet frozen |

G0 tooling: local source workspace, Node, pinned catalog and KiCad 10.0.8
CLI were exercised. Candidate local library build and verify passed; 57
copper pad identities match symbol. Native board ERC/DRC not rerun, because
no accepted circuit or new board exists at this stage. Reference PDF
screenshot retrieval was incomplete; text and accessible manufacturer
figures used. No schematic composition or routing undertaken in this pass.

Agent decision: BLOCKED / NOT_READY. Do not request formal M1 acceptance
until mandatory applicable checks pass. The FSK-only scope decision is resolved by the human. Finish exact part
selections, operating budgets and calculations, then submit M1. This
requirements decision is not milestone approval. Recompose the schematic in functional multi-unit/hierarchical blocks
only after M1 approval. Review blocks individually and the whole sheet set
before M2. Existing generator/export and old checkpoints are historical
rejected candidates, not evidence of any accepted milestone.
