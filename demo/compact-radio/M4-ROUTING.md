# Compact radio critical routing

**M4 · BLOCKED**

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
board. The routing audit compares courtyard polygons across both sides,
and the checkpoint rejects any fixed overlap, including the four pairs
above. The first checkpoint covered U1.21 to LN1.1 and U1.20 to LP1.1.
It proposed two 1.504 mm traces at 0.12 mm width, with zero skew and no
vias, and found no non-open electrical DRC findings. The checkpoint
rejected the transaction and emitted no routed board.

The local evidence is in `outputs/compact-m4`:

- `baseline-verified-audit.json` and its layer review SVG.
- `001-launch-intent.json` and `001-launch-report.json`.

Proceeding with the approved geometry requires a side-aware placement
audit that still rejects same-side courtyard collisions and independently
preserves through-hole clearance checks.
