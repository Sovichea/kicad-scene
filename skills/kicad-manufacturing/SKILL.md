---
name: kicad-manufacturing
description: Prepare and review KiCad PCB fabrication, assembly, test and release deliverables; use for DFM, DFA, DFT, drill, mask, paste, panel, BOM, placement, Gerbers, STEP and bring-up.
---

# kicad-manufacturing

## Workflow

Obtain actual fab and assembly constraints before routing. Verify native rules, parity, filled zones, manufacturing exports, part orientation and physical fit; plan test and bring-up from requirements. Do not issue manufacturing approval or place orders without authorization; record unsupported or pending checks.

Start with [kicad-scene](../kicad-scene/SKILL.md) and the relevant installed guide. Existing native files are the authority for imported projects; authored intent and exact catalog definitions are authoritative during new design. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run applicable standalone ERC/DRC/parity, including physical connectivity. Native KiCad is optional independent validation; record unavailable or not-run checks separately. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### manufacturing

- [assembly spacing](references/manufacturing/assembly-spacing.md)
- [bom and placement](references/manufacturing/bom-and-placement.md)
- [component orientation](references/manufacturing/component-orientation.md)
- [copper balance](references/manufacturing/copper-balance.md)
- [drill and via](references/manufacturing/drill-and-via.md)
- [fab rules](references/manufacturing/fab-rules.md)
- [panelization](references/manufacturing/panelization.md)
- [paste stencil](references/manufacturing/paste-stencil.md)
- [release artifacts](references/manufacturing/release-artifacts.md)
- [solder mask](references/manufacturing/solder-mask.md)

### testing

- [bring up](references/testing/bring-up.md)
- [debugging](references/testing/debugging.md)
- [oscilloscope probing](references/testing/oscilloscope-probing.md)
- [production dft](references/testing/production-dft.md)
- [regression and acceptance](references/testing/regression-and-acceptance.md)
- [test point placement](references/testing/test-point-placement.md)
- [test strategy](references/testing/test-strategy.md)
- [vna and tdr](references/testing/vna-and-tdr.md)

## Experimental geometry acceptance

Inspect actual copper shape, minimum neck, clearance, drill, annulus, edge keepout, reliefs, isolated islands, mask and assembly access. Straight-sided polygons must be checked as copper, not cosmetic outlines. An extracted pad envelope, solid-connect plane proxy or standalone JSON/HTML candidate is not a native PCB or manufacturing output. Native export, exact-rule verification, parity and release approval remain separate gates. Preserve footprint/net identities and reject unsupported object conversion.
