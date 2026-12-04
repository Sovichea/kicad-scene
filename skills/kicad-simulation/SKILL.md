---
name: kicad-simulation
description: Plan, run and interpret circuit, parasitic, transmission-line, full-wave EM and thermal simulations for KiCad designs and engineering pattern validation.
---

# kicad-simulation

## Workflow

Select solver for physical mechanism, extract actual geometry and material data when needed, verify model provenance, ports and boundaries, then run analytical checks and convergence/tolerance studies. Store reproducible inputs and numeric evidence tied to design revision. Missing solver or invalid model means not evaluated, not pass.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### simulation

- [em ports boundaries](references/simulation/em-ports-boundaries.md)
- [evidence and reproduction](references/simulation/evidence-and-reproduction.md)
- [geometry extraction](references/simulation/geometry-extraction.md)
- [mesh convergence](references/simulation/mesh-convergence.md)
- [model selection](references/simulation/model-selection.md)
- [network analysis](references/simulation/network-analysis.md)
- [parameter sweeps](references/simulation/parameter-sweeps.md)
- [parasitic extraction](references/simulation/parasitic-extraction.md)
- [spice models](references/simulation/spice-models.md)
- [transmission line models](references/simulation/transmission-line-models.md)
