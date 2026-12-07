# Uno-compatible linear regulator and USB layout review

Scope: Uno-compatible design at 23b6b48; diagnostic v2 native PCB SHA-256 `e4300f0615d009b2a393040f8786402dfb5bf45dc03bff088386e403a55f032c`. Not approved hardware. See REVIEW.md and critical-distances.csv in diagnostic evidence.

- LP2985 SLVS522S (May 2025), sections 5.3 and 7.1.1: legacy requires at least 2.2 µF effective output cap; new chip at least 1 µF effective. Nominal 1 µF not accepted. 4.7 µF X7R is a candidate, not selected MPN; verify bias/temperature/tolerance/ESR. Local input bypass requirement in §7.1.2. Source https://www.ti.com/lit/ds/symlink/lp2985.pdf.
- NCP1117/D Rev31, pp 2 and 9: input bypass shortest possible directly across VIN/GND; output capacitance minimum 4.7 µF and specified ESR window; tab is output. Existing 47 µF parts lack exact ESR data. P=(VIN−VOUT)I is initial heat estimate; thermal path is geometry dependent. Source https://www.onsemi.com/pdf/datasheet/ncp1117-d.pdf.
- ATmega16U2 7799E, Fig 1-1 and §20.3.3: QFN EP grounded, 22 Ω ±5% USB resistors, UCAP 1 µF ±10%, short differential route and avoidance of unnecessary vias. Source https://www.microchip.com/content/dam/mchp/documents/OTH/ProductDocuments/DataSheets/doc7799.pdf. Local pin-based placement must check two supply pins and USB clock corridor together.
- Mechanical coordinate agreement alone is insufficient. Actual catalog ICSP/socket courtyards overlap despite exact pin centers; mounting-hole access envelopes overlap fixed headers, and switch/USB courtyards overlap. Exact fastener and connector models needed. Do not waive rules or move approved anchors to pass.

## Authorized LP2985 correction (subsequent diagnostic)

User explicitly authorized C4 correction and local input bypass. C4 now 4.7 µF and C15 added 2.2 µF; both use the catalog 0805 footprint, X7R and 16 V procurement requirements. At assumed 50% derating, 2.35 µF output and 1.10 µF input are estimates only; exact part data still required. TI §7.1.2.1 calls for legacy input bypass within 1 cm of VIN. Corrected diagnostic input pad-center distance 2.6625 mm and output 2.3125 mm. First C15 placement shorted DIP pin 15; rejected and relocated U4/C4/C15. Final export 0 shorts, native ERC 0, native XML partitions 54/54, strict parity 54 components and 213 pins each side; 145 open links, 17 non-connectivity DRC findings remain. Native PCB SHA-256 `e0053b8fc783f4ef52b7290b96545ea78c67a734250f6f5051321b9a60cec4c3`. No routing, PDN, hardware or milestone acceptance. See `source/regulator-capacitors.json` for procurement requirements.

## Power copper necks

The Uno demo at base revision `d5d9633` had narrow power corridors where
wider regions joined. Widening the free side of each corridor kept the
spacing to the pad or via that constrained the other side. Inspect the
refilled copper at the transitions as well as the straight sections.
Eroding each authored polygon by 0.35 mm per side revealed a remaining
+5 V neck near J2 after the first correction. After correcting J2, the
VIN corridor and each inner +5 V region retained a connected core in
this geometric test. The 0.70 mm test width was specific to this layout.

| Filled copper cross section | Layer | Before | After |
| --- | --- | ---: | ---: |
| VIN above J8 | F.Cu | 0.430 mm | 1.215 mm |
| USBVCC near Q1 | F.Cu | 0.350 mm | 0.665 mm |
| +3V3 between U1 pads | F.Cu | 0.480 mm | 0.550 mm |
| +5 V near Q1 | In2.Cu | 0.580 mm | 1.190 mm |
| +5 V above J8 | In2.Cu | 0.580 mm | 1.270 mm |

The primary In1.Cu ground fill was geometrically identical before and
after. The secondary In2.Cu ground fill stayed connected and gave up
8.78 mm² to the widened corridors and their clearances. Standalone strict
DRC and parity passed. KiCad 10.0.8 reported the same baseline findings
and zero unconnected items. The
[DC PDN results](../../../../demo/uno-compatible/simulation/pdn/README.md)
cover the regulator output rails and their returns. Filled-copper width
measurements cover VIN and USBVCC upstream of those modeled rails.

The [authoring record](../../../../demo/uno-compatible/source/layout-source/routed-copper.json)
regenerates the measured board under the demo's pinned catalog. The
verified native PCB SHA-256 was
`bd658af1e667c50676cebf3ffcb77bc0b604464dc7f049c49a967daf61c358fa`.

## 3D model coverage

The installed KiCad 10.0.8 model library lacked the referenced models for the
Lumberg 2411 02 USB-B receptacle, 1812 fuse and 5 mm QFN with a 3.1 mm exposed
pad. The Uno builder binds those footprints to
[project-local visual models](../../../../demo/uno-compatible/source/models/)
and resolves the other component models through the installed KiCad library.
The generated PCB contains 54 component footprints with resolvable models
and four bare mounting holes. All route segments, vias and filled zones are
byte-identical to the verified copper revision above. The model-linked PCB
SHA-256 is `93e4e10d1c9df0d40d6a71d6e7ef04dae725cf94f0ac311d6aa86e8f5ab903cc`.
The local models use simplified package geometry for rendering. Use the
manufacturer drawing for connector fit and access. [Lumberg 2411 02 drawing, May 2023](https://downloads.lumberg.com/datenblaetter/en/2411_02.pdf#page=2).

## Silkscreen reference placement

On the Uno, the clearance-only placement pass separated references on the
bare PCB but placed some under installed bodies. The generator now keeps
reference text clear of the populated connector, crystal and IC envelopes,
uses local anchors near crowded components, and removes the switch footprint's
duplicate `REF**` placeholder. The populated KiCad render was inspected at
board and component scale. KiCad reported zero silkscreen overlaps. Four
edge-clearance warnings remain on the J1 and J3 footprint artwork. The
footprint positions, pads, tracks, vias, fills and outline matched the baseline.
Native PCB SHA-256
`3a5e59249941ba5960edf0ad83e3ee7774f9a5c95b3d668cd1489d5a2fd043ea`.
