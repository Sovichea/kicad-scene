# Compact radio mechanical anchor proposal

**AWAITING_HUMAN_APPROVAL**

Review `outputs/compact-m3-anchors/radio-anchors.kicad_pcb` in KiCad PCB
Editor. SHA-256
`5811ff6a66cf145b2d680482ab2e2e8f379eef7e51bc69b338d3ebf45d898665`.
This proposal follows the approved [M2 schematic](M2-REVIEW.json).

All dimensions are in millimetres, viewed from the front of the PCB.
The outline runs from (0, 0) at the upper left to (21.40, 53.00) at the
lower right. X increases rightward and Y downward.

| Anchor | Part | Side | Origin X, Y | KiCad angle | Mating direction |
| --- | --- | --- | --- | --- | --- |
| J1 | Amphenol 132134 | Front | 16.80, 4.60 | 0° | Perpendicular to the PCB |
| J2 | Molex 47346-0001 | Front | 10.70, 50.35 | 0° | Out the lower edge |
| J3 | Harwin M20-9991245 | Back | 1.81, 21.00 | 180° | Down into the breadboard |
| J4 | Harwin M20-9991245 | Back | 19.59, 21.00 | 180° | Down into the breadboard |

- J1 retains the earlier mechanical coordinates. The courtyard has
  0.43 mm nominal clearance to both the top and right edges. Keep its
  mating axis clear for the SMA plug.
- J2 is centred on the lower edge. The connector drawing separates the
  PCB edge and the mating face by 0.70 mm. The pinned KiCad footprint
  places these at local Y = 2.65 and 3.35 respectively, so the proposed
  face is at board Y = 53.70. Reserve access from below the outline for
  the USB cable. [Molex drawing SD-47346-001, sheet 1](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/473/47346/473460001_sd.pdf?inline=#page=1)
- J3 and J4 span 27.94 mm from pin 1 to pin 12 at 2.54 mm pitch.
  Both rows have pin 1 toward the SMA end and pin 12 at Y = 48.94.
  The row centres are 17.78 mm apart, centred about X = 10.70.
  [Harwin M20-9991245](https://www.harwin.com/products/M20-9991245)

The anchor footprints were loaded from the pinned M2 cache and checked
after native serialization using KiCad 10.0.8. All connector origins,
rotations, sides and pad coordinates were read back. Nominal clearance
and access refer to the board and footprint geometry. The selected
fabrication stackup for full placement is JLC04161H-1080A. This preview
contains only the four connector footprints and the outline.
