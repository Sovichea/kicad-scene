# Buck converter redesign intent (proposal)

Status: historical baseline reproduced; G1 electrical intent pending. No milestone approval or new board acceptance.
Baseline: uploaded repository with policy/render patch `2f70944`.
See the [engineering record](../../skills/kicad-engineering/references/knowledge/lmr33630-dda-buck.md)
for source, calculations and limits.

## Scope

Preserve 24 V nominal regulated input (18–30 V assumed), 3.3 V/2 A
output and 400 kHz LMR33630ADDA nominal circuit as a starting point.
Retain the 50×30 mm outline and historical connector poses as proposals,
not approved anchors: J1 (5,7), J2 (37,7), both 0° in source coordinates.
Do not change stackup, electrical interface or mechanics without approval.

## Planned placement and critical copper

Use TI Figure 10-2 for the power block. Rotate L1 to put SW toward U1.8
and VOUT toward C5–C8; group the output bank on the filtered side.
Bring CIN and HF bypass to VIN/PGND; bring CBOOT/CVCC and FB divider
to their corresponding pins. Provide a top ground heat-spreading region
and exposed-pad via array. Route the filtered-output sense on a quiet
layer with continuous nearby GND. Exact poses require actual footprint
geometry and unrouted review after M2 and anchor approval.

| Critical path | Intended geometry and check |
| --- | --- |
| J1.1 to C1.1/C2.1/U1.2 | Explicit shaped VIN copper; assess necks and high di/dt path separately from input connector average current |
| C1.2/C2.2 to U1.1/9 | Direct local PGND copper; short loop; adequate plane transitions |
| U1.8 to L1.1/C3.2 | Compact SW polygon, short and wide without excessive area |
| U1.7 to C3.1 | Short BOOT path |
| U1.6 to C4.1 and C4.2 to GND | Short VCC bypass and return |
| L1.2 to C5–C8.1/J2.1 | Deliberately shaped VOUT distribution; explicit necks; 2 A load and transient analysis |
| C5–C8.2/J2.2 to PGND | Low-impedance return and local heat spreading |
| U1.5/R1.2/R2.1 and R1.1 sense | Compact divider; quiet filtered sense; local ground |
| U1.9 thermal pad | Verify actual footprint via inventory and 4×3 array feasibility; assembly and thermal analysis |

No arbitrary uniform polygon width. Narrow sections may be accepted if
the actual source-to-load resistance, current density, thermal behavior
and transient performance meet defined budgets. No blanket power zone
as a substitute for authoring. In1.Cu protected GND, In2.Cu prefer GND,
F.Cu/B.Cu equal base cost under the existing four-layer policy.

## Open decisions and verification prerequisites

- Exact passive MPNs, input and output effective capacitance, inductor
  saturation and DCR, operating ambient, load step, ripple and voltage
  budgets remain unresolved. Retain nominal circuit only provisionally.
- Existing 1/0.5/0.5/1 oz stackup differs from TI's 2/1/1/2 oz
  recommendation; qualify or explicitly approve a supported alternative.
- Obtain connector/outline approval before G3. Obtain M1 and M2 approval
  before placement, and M3 approval before actual copper routing.

G0 toolchain recovery: the two supplied 7z volumes extracted the complete
316531475-byte AppImage; its extracted CLI reports 10.0.8. The supplied
library snapshot contains the exact pinned compressed package
`2775124082b4807012d6111788fac5283e4b1179f059afcdbffa5057322c3810`.
The buck generator accepted the package locally. Node v22.16.0, Python
and CairoSVG were used. The historical layout reproduced through the
complete `tools/build_demo.py buck-converter --manufacturing` pipeline
without publication: 36/36 required links, zero standalone findings,
native ERC/DRC/parity clean, manufacturing files and all renders generated.
The baseline PCB SHA-256 is
`1b0956f6d72bf76f3f43854760677bf3a44d27a8c00b1024f97b21e0a7cf91a5`.
The render manifest records top-view orientation for every 2D layer.
3D previews show bare board/pads rather than populated models; model
coverage and mechanical fit remain unverified. This is historical baseline
evidence, not electrical qualification, manufacturing release or approval
to advance the redesign.

G1: nominal topology and historical pin/net intent reviewed; calculations
recorded. Exact passive selection and applicable performance budgets
remain PENDING. No M1 approval requested as if complete.

Do not publish historical renders as new evidence. Compose source,
placement, routes, existing export and manufacturing selection unchanged.

## Routed candidate update

The reviewed layout is now authored in `source/compose.mjs`. The final candidate retains the original circuit and connector locations, uses shaped VIN/SW/VOUT and local PGND copper, two inner ground references, and B.Cu feedback sensing. C1 has two near-pad ground vias; the C2-to-PGND loop remains local. L1 and connector legends are visible outside the component bodies. The generated export records 36/36 connected links and clean standalone/native checks on the exact serialized board. The earlier G0/G1 records above describe the historical baseline, not the current geometry. Electrical and thermal qualification and manufacturing release remain pending.
