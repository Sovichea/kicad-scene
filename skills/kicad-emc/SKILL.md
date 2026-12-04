---
name: kicad-emc
description: Review electromagnetic interference, EMC, shielding, grounding, cable bonding, stitching, ESD, surge, protection and isolation in PCB designs.
---

# kicad-emc

## Workflow

Identify aggressor, victim and coupling path first. Control source loops, reference continuity, protection paths, filtering and enclosure/cable returns; use shields and fences only with a defined purpose. For insulation/safety obtain applicable product standard and qualified review. Keep simulated predictions separate from compliance measurements.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### emc

- [chassis bonding](references/emc/chassis-bonding.md)
- [common impedance](references/emc/common-impedance.md)
- [common mode radiation](references/emc/common-mode-radiation.md)
- [coupling mechanisms](references/emc/coupling-mechanisms.md)
- [edge stitching](references/emc/edge-stitching.md)
- [electric field coupling](references/emc/electric-field-coupling.md)
- [emc verification](references/emc/emc-verification.md)
- [filter placement](references/emc/filter-placement.md)
- [ground stitching](references/emc/ground-stitching.md)
- [magnetic field coupling](references/emc/magnetic-field-coupling.md)
- [shield cans](references/emc/shield-cans.md)
- [via fences](references/emc/via-fences.md)

### protection

- [creepage clearance](references/protection/creepage-clearance.md)
- [esd entry](references/protection/esd-entry.md)
- [fuses and fault current](references/protection/fuses-and-fault-current.md)
- [hot plug inrush](references/protection/hot-plug-inrush.md)
- [isolation barriers](references/protection/isolation-barriers.md)
- [reverse polarity](references/protection/reverse-polarity.md)
- [surge and eft](references/protection/surge-and-eft.md)
- [tvs selection](references/protection/tvs-selection.md)

## Agent-owned EMC assessment

EMC is outside the geometric optimizer's acceptance scope. Use optimizer evidence (actual geometry, widths, route lengths, layer transitions, polygon continuity and projected reference voids) as input to the agent's aggressor/victim/return-path analysis. Set justified constraints before optimization and review any tradeoffs afterward. Do not interpret a connected reference plane or zero clearance violations as low EMI or compliance; do not require the optimizer to predict radiation or embed universal EMC rules. Use external analysis and measurements as applicable.
