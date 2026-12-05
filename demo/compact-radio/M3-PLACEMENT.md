# Compact radio PCB placement

**M3 · APPROVED**

Open `outputs/compact-m3-work/candidate/radio.kicad_pcb` in KiCad PCB
Editor. The historical editable project and its checks remain in Git history. The current reviewed design is recovered from explicit source data as described in [README](README.md). Board SHA-256
`cdcc005eb3c60998c91197b725c9252caf6fdb639e5cae93c21e1e2003c5e53d`.
The maintainer reviewed this placement in KiCad and approved it in the
conversation: “I approve of the placement”.

## Placement review

| G3 check | Result | Evidence |
| --- | --- | --- |
| Outline and anchors | PASS | Native readback matched the [approved anchor board](M3-ANCHORS.md) for the outline, connector transforms, sides, and all pad and drill geometry. J1 through J4 are locked. J2's two silk tails were removed from the PCB instance and its matching cache so its approved overhang does not clip silk. |
| Footprints and fabrication | PASS | The board has 56 footprints and the JLC04161H-1080A stackup. The manufacturer-aware check initially found a 0.060 mm QFN mask web against a 0.100 mm minimum. The PCB-local footprint uses 0.035 mm expansion on the 56 perimeter pads, giving 0.110 mm nominal web at 0.4 mm pitch and 0.22 mm copper width. Copper, paste and exposed-pad dimensions were preserved. |
| Functional placement | PASS | U1 faces its RF outputs toward the SMA end and puts the HF and LF crystals on adjacent outer edges. The two first-stage inductors have equal lateral fanout to the MCU outputs. Separate space is reserved to their right for the receive branch. Bypass capacitors surround their supply banks, with space beyond the small bypass parts for bulk and return vias. The flash is beside its SPI and bypass paths. The USB regulator and capacitor banks face the power connector and are separated from the RF region. |
| Routing policy | PASS | The critical groups and routing constraints below define the scope of M4. In1.Cu is reserved for GND and In2.Cu for +3V3. |
| Native visual review | PASS | The top and mirrored bottom plots and the RF/clock and flash/power close-ups were inspected. Iteration removed courtyard collisions, copper overlaps and edge-silk clipping. The underside remains free of parts between the breadboard headers. |
| Placement audit and parity | PASS | Native DRC reports zero placement violations and zero schematic parity issues. Standalone parity agrees on 56 components and 206 physical pins. The manufacturer-aware check reports 47 open nets as expected for an unrouted board. The native ratsnest has 149 unconnected links. The inspected ratsnest separates the RF and oscillator links from most longer GPIO and rail connections. |

Constraints fingerprint
`f2c110a80b36499ea2c4279123121301d8c161e5c6cf86c2c3ee24839163868d`
from the built-in 2026-12-04 dataset, profile
`fr4-4l-o1-i0.5-standard-color-routed`. The archive includes the resolved
bundle, reports, native PDFs, ratsnest preview and explicit component poses.

## M4 critical routing scope

| Group | Connections | Constraints for routing review |
| --- | --- | --- |
| TX matching | U1.21 and U1.20 through LN/LP, CN/CP and CD1 to U4.3 and U4.4 | F.Cu, 0.12 mm local traces, zero signal vias. Review paired geometry together. Match the two launch fanouts and keep bridge and parallel branches short. |
| Balun and antenna | U4.1 through LM1, CM1 and CM2 to J1.1, with U4.2 and U4.5 returns | F.Cu, zero feed vias, continuous In1.Cu reference. Use 0.27 mm as the preliminary 50 Ω feed width on this stackup, tapering at narrow pads. Keep shunt and connector ground connections local. The shared microstrip estimate uses 0.1604 mm F.Cu-to-In1 dielectric, Er 3.91 and 0.035 mm outer copper. |
| RX | U1.18 through LR1 to the antenna junction | F.Cu, 0.12 mm local trace, zero signal vias. Keep the branch out of the TX ladder and preserve the local reference return. |
| HF and LF clocks | U1.13 and U1.14 to X1.1 and X1.3, U1.55 and U1.56 to X2 and C26/C27 | F.Cu, 0.12 mm local traces, zero signal vias. Short direct paths, paired X1 ground returns and no unrelated signals beneath the oscillators. |
| Supply and return | U1.8/41/50/47/46/44 and their bypass pairs, U1.42, RFVDD and PAVDD filters, EP and ground pins, USB and LDO banks | Route the HF bypass first at each pin. Use 0.15 mm local supply branches, 0.18 mm filtered rails and 0.25 mm USB input distribution. Use 0.50 mm / 0.20 mm ground and supply vias where clearances permit. Inspect bypass loops and EP returns with In1.Cu reserved continuously beneath the critical paths. |

Ordinary signals use F.Cu and B.Cu. Neither inner plane is available to
ordinary routing. The M4 review will evaluate actual copper and reference
continuity after incremental routing checkpoints.
