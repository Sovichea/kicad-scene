---
name: kicad-rf
description: Design or review RF and microwave PCB layout, antennas, matching networks, microstrip, stripline, grounded coplanar waveguide, launches, fences, shielding and RF measurement.
---

# kicad-rf

## Workflow

Use exact device/package/band and antenna reference layout, actual stackup and impedance/matching requirements. Treat feed as a confined line and antenna as a radiator with explicit keepout and counterpoise. Inspect matching pad orientation, shunt returns, fences and launches. Verify S-parameters and antenna performance separately; use calibrated measurement where required.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### rf

- [antenna placement](references/rf/antenna-placement.md)
- [antenna tuning](references/rf/antenna-tuning.md)
- [grounded coplanar waveguide](references/rf/grounded-coplanar-waveguide.md)
- [impedance matching](references/rf/impedance-matching.md)
- [matching network placement](references/rf/matching-network-placement.md)
- [microstrip](references/rf/microstrip.md)
- [rf connectors and launches](references/rf/rf-connectors-and-launches.md)
- [rf grounding](references/rf/rf-grounding.md)
- [rf isolation and shielding](references/rf/rf-isolation-and-shielding.md)
- [rf measurement and validation](references/rf/rf-measurement-and-validation.md)
- [stripline](references/rf/stripline.md)
- [transmission line fundamentals](references/rf/transmission-line-fundamentals.md)

## Optimizer RF intent

Provide the exact matching circuit sequence and orientation, constrained antenna anchors, feed-layer and geometry budgets, shunt ground attachments and protected keepout/return regions. Include crystal and bias topology and reserve neighboring pin escape space; close placement must not trap adjacent signals. Supply allowable changes from exact device and stackup requirements. Protect RF paths from generic negotiation unless explicitly included. Evaluate RF performance with the appropriate external evidence, not a routing score.
