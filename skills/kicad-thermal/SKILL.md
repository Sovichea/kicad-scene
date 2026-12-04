---
name: kicad-thermal
description: Evaluate thermal design of PCB electronics; use for power loss, thermal resistance, exposed pads, thermal vias, copper spreading, heatsinks and enclosure airflow.
---

# kicad-thermal

## Workflow

Compute loss at actual operating conditions, use package-specific exposed-pad and assembly requirements, and model conduction/spreading/airflow with actual boundary conditions. Verify junction and local temperature estimates against appropriate measurement; do not use datasheet theta-JA as a universal board model.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### thermal

- [copper spreading](references/thermal/copper-spreading.md)
- [enclosure and airflow](references/thermal/enclosure-and-airflow.md)
- [exposed pads](references/thermal/exposed-pads.md)
- [loss budget](references/thermal/loss-budget.md)
- [thermal resistance](references/thermal/thermal-resistance.md)
- [thermal vias](references/thermal/thermal-vias.md)
