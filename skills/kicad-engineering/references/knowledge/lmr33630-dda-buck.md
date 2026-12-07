# LMR33630ADDA 24 V to 3.3 V buck

## Scope and source

Applicable to the 8-pin DDA HSOIC, A (400 kHz) variant, not the RNX
VQFN. Source: TI [LMR33630 datasheet SNVSAN3F, Rev. F](https://www.ti.com/lit/ds/symlink/lmr33630.pdf),
sections 6, 7.5–7.6, 9.2.2, Table 9-2, and 10.1–10.2 (Figure 10-2).
Reference layout was visually inspected. This is a design investigation,
not an approved circuit, verified new placement, or hardware result.

## Circuit intent and screening

The existing [buck demo](../../../../demo/buck-converter/README.md) assumes
18–30 V regulated input, 24 V nominal, 3.3 V/2 A output, no surge
qualification. Its nominal L=6.8 µH, RFB=100 kΩ/43.2 kΩ, CIN=10 µF
plus 220 nF, COUT=4×22 µF, CBOOT=100 nF and CVCC=1 µF match
Table 9-2 at 400 kHz. Pin 3 is EN tied to VIN, not a second VIN pin.
PG (pin 4) may be left open. Pin 9 is the exposed grounded thermal pad.

Ideal continuous-conduction estimates at 2 A, ignoring switch losses:
D=VOUT/VIN; tON=D/f; ΔIL=VOUT(1-D)/(Lf);
Ipeak=IOUT+ΔIL/2; ICIN,rms≈IOUT√(D(1-D)) (ignores ripple).

| VIN (V) | D | tON (ns) | ΔIL (A p-p) | Ipeak (A) | ICIN,rms (A) |
| --- | --- | --- | --- | --- | --- |
| 18 | 0.183 | 458 | 0.991 | 2.495 | 0.774 |
| 24 | 0.138 | 344 | 1.046 | 2.523 | 0.689 |
| 30 | 0.110 | 275 | 1.080 | 2.540 | 0.626 |

With an assumed −20% L tolerance and the specified 340 kHz oscillator
minimum at 30 V, estimated ΔIL=1.588 A and Ipeak=2.794 A. This is
below the specified 3.85 A minimum high-side current limit at the stated
datasheet test conditions; it is not a saturation/fault/thermal guarantee.
At 30 V and 460 kHz, ideal tON=239 ns, above the 108 ns maximum
DDA minimum-on-time specification. Check actual operating waveforms.
Nominal VOUT=1 V×(1+100/43.2)=3.315 V. Assuming 1% resistors
and the 0.985–1.015 V reference limits gives 3.220–3.412 V before
other errors. Actual resistor tolerance and load regulation remain open.

Section 9.2.2.6 calls for at least 10 µF input ceramic capacitance
and an additional local 220 nF HF capacitor. Effective capacitance
under bias and temperature is not the nameplate value (section 9.2).
Do not treat a single nominal 10 µF MLCC as proof of adequate effective
capacitance. Select exact parts, check bias/temperature/ripple current,
and increase input capacitance if needed. Verify output capacitance,
load-step response, loop stability, inductor hot saturation/current/DCR,
and input-source impedance. The assumed regulated input is not a
24 V industrial surge specification.

## Layout application

Use Figure 10-2 as a topology reference, not artwork to copy:
- Orient inductor so its SW pad is adjacent to pin 8, filtered pad toward
  output capacitors, and SW copper compact. Local input bypass bridges
  pins 1 and 2 via short wide top copper.
- Place CVCC and CBOOT close to their pins. Put FB divider at pin 5;
  sense the filtered output on a quiet route with an explicit reference.
- Shape VIN/VOUT/PGND conductors intentionally, using asymmetric widening,
  bends and local necks where needed. Review actual copper and qualify
  constrictions by electrical/thermal performance, not uniform width.
- Connect the exposed pad to ground with adequate heat spreading.
  Section 10.1.1 specifies a minimum 4×3 array of 10-mil thermal vias
  evenly distributed under the pad, and recommends 2/1/1/2 oz copper.
  The simplified Figure 10-2 is not a dimensioned via array. Verify
  actual pad, drill, annular ring, spacing, solder/assembly and plating
  feasibility; do not assume thermal vias in a stock footprint suffice.
- The demo's current 1/0.5/0.5/1 oz stack is a deviation from the
  thermal recommendation. Do not silently substitute a fabrication
  profile: obtain approval or qualify the existing copper thickness.
  Keep In1.Cu continuous GND and prefer In2.Cu as reference GND; bottom
  routing is available for quiet FB sensing.

## Evidence and limitations

Baseline sandbox revision `2f70944119a53b514ce865deb05cbb7c7d2f8fff`
(policy/render patch applied to uploaded snapshot). Inspected
[compose source](../../../../demo/buck-converter/source/compose.mjs)
and historical [native netlist](../../../../demo/buck-converter/export/verification/schematic.net)
(SHA-256 `e7e4cb1584267cc06026deda8be8ecb0356882cb4a79b8b66909c9692c3a6f65`).
The archived netlist confirms U1 pin 1/9 GND, 2/3 VIN, 4 NC,
5 FB, 6 VCC, 7 BOOT and 8 SW. This is historical evidence only.
No fresh catalog-based footprint validation, native build, PDN simulation,
or hardware qualification was performed. The redesign is blocked at G0/G1.

## KiCad 10 package model

The authored Texas HSOP-8 thermal-via footprint referenced
`HTSOP-8-1EP_3.9x4.9mm_Pitch1.27mm.step`. KiCad 10.0.8 ships the
`HTSOP-8-1EP_3.9x4.9mm_P1.27mm.step` model for that package envelope.
Updating the model reference made all 14 footprints renderable. The
authored land pattern and routing were preserved. Standalone checks passed,
and KiCad's silkscreen and schematic net-name findings matched the source
baseline. See the
[render manifest](../../../../demo/buck-converter/export/render/manifest.json).
