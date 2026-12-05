# Compact radio critical routing

**M4 · IN_PROGRESS**

The approved [M3 placement](M3-PLACEMENT.md) is the native board with
SHA-256 `cdcc005eb3c60998c91197b725c9252caf6fdb639e5cae93c21e1e2003c5e53d`.
The routing baseline retained all 214 pad shapes, 29 holes and pad nets
from that board. Its maximum pad-edge readback difference was below
0.000001 mm. The board remains centred inside the KiCad worksheet.

The initial audit and layer review reported zero connected links and 149
expected open links. It listed four projected overlaps between front-side
parts and back-side headers as fixed overlaps:

- C6, C7 and C20 against J3.
- R4 against J4.

KiCad 10.0.8 reported zero native placement violations on the approved
board. The original routing audit compared courtyard polygons across both
sides, and the checkpoint rejected any fixed overlap, including the four pairs
above. The first checkpoint covered U1.21 to LN1.1 and U1.20 to LP1.1.
It proposed two 1.504 mm traces at 0.12 mm width, with zero skew and no
vias, and found no non-open electrical DRC findings. The checkpoint
rejected the transaction and emitted no routed board.

The local evidence is in `outputs/compact-m4`:

- `baseline-verified-audit.json` and its layer review SVG.
- `001-launch-intent.json` and `001-launch-report.json`.

The corrected audit reports zero findings and accepts the same TX launch
checkpoint. Review of the copper at the pad row showed symmetric fanout.
The GND ratsnest crossing near C5 and U1.19 is reserved for local plane
attachment. The native checkpoint has zero DRC violations, zero schematic
parity issues and 147 unrouted links. In1.Cu reference coverage remains
pending plane fill.

- `side-aware-audit.json` records the corrected baseline.
- `002-launch.json`, `002-launch-report.json` and the review SVG record
  the accepted checkpoint.
- `002-native/radio.kicad_pcb` is the native checkpoint board with
  SHA-256 `8ba24f4171f96d435b53d27c5a369555ab2909de7274a4299e8a45e1e983d0a8`.
