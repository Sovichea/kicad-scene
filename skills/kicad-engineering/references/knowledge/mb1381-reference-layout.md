# MB1381 reference layout and placement extraction

## Scope and provenance

ST MB1381B, STM32H745XI variant of the STM32H750B-DK platform. User-supplied
manufacturing and Altium project archives:
- https://www.st.com/resource/en/board_manufacturing_specification/mb1381-manufacturing.zip
- https://www.st.com/resource/en/board_manufacturing_specification/mb1381-bdp.zip

ODB++ matrix, PCB component layers, EDA net associations, drill and copper
features and assembly pick-and-place file are the evidence. The extraction
experiment is at [extract.py](../../../../experiments/reference-corpus/mb1381/extract.py).
Keep vendor archives and generated geometry local unless redistribution
permissions are established.

## Reproducible placement evidence

Run from repository root:

    python experiments/reference-corpus/mb1381/extract.py /path/to/mb1381-manufacturing.zip build/reference/mb1381

Python standard library only. Reproduced the previous placement JSON byte-for-byte.
Expected: 583 component records (542 top, 41 bottom), 2292 pin records,
2289 matching EDA SNT associations, three missing, zero conflicting,
542 parsed assembly entries of which 540 match CAD references.
All 38 named SDRAM nets at U7 connect to MCU U6 through observed 33R
two-pad resistor components. The extractor records straight-line pad distances,
not routed lengths. No population status or component function is inferred
from presence alone.

Preserve both CAD origins and assembly centroids; they can differ.
Coordinates remain in source board axes (+Y up), with raw rotations and mirror
flags. U6-relative offsets are translated but not anchor-local normalized.
The output schema placement-reference-poc/1 is experimental, not a canonical scene.
Body/courtyard geometry, normalized pose transforms, population variants,
board contour and full copper connectivity remain to be implemented.

## Prior routing benchmark findings (reported from project review)

The original MB1381B manufacturing archive has six copper layers, in order:
top signal, ground, power, inner signal, ground, bottom signal.
Conventional through vias only. Observed BGA pitch 0.8 mm, pad diameter
0.300 mm, typical escape via 0.4064/0.2032 mm, local trace width about 0.102 mm.
The proposed 0.102 mm clearance was not independently established as an ST rule.
The reference uses nonuniform via positions and component-specific routing.

The separate STM32H750 design experiment (local archive
stm32h750-revd1-six-layer.zip) achieved native KiCad 10.0.8 connectivity
closure on six layers, with 740 through vias, 5328 track segments, no
microvias, no open items and no reported DRC or parity violations under
recorded rules (five inherited ignored checks). It failed layout-quality
review: excessive vias, jogs and poor route organization. Preserve as a
connectivity benchmark, not an approved professional design. Earlier ten-layer
HDI trial was unnecessary for connectivity. Allow previously routed signal and
power branches to be negotiated; explore alternate paths and restoration order.
Do not treat this result as SI/PI, timing, EMC or manufacturing qualification.
These routing results are historical project reports, not rerun by this extractor.

## Reference corpus direction

Create a separate reference corpus repository when appropriate, with
reproducible importers, provenance, licenses, validation and searchable
functional-block patterns. Preserve original sources privately as required;
reuse existing native scene extraction, do not equate review projections
with lossless CAD conversion. Prioritize board-level mechanical placement,
anchor-relative component and pad poses, electrical graph (including series
components), escape geometry, routing, planes and stackup. Adapt patterns to
actual footprints and pin mappings; do not blindly copy coordinates.
Compare professional boards and the failed layout benchmark by functional
group: route stretch, transitions, bends, bundle ordering, escape efficiency,
decoupling geometry, return path and power copper. Validate actual visual
layout alongside metrics. Freeze the proof of concept after representative
conversion fidelity is established before deciding on production integration.
