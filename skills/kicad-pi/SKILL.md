---
name: kicad-pi
description: Design PCB power distribution and power integrity; use for rail budgets, decoupling, PDN impedance, bulk capacitance, antiresonance, IR drop, power vias and reference transfer.
---

# kicad-pi

## Workflow

Allocate DC and transient rail error before choosing bypass/PDN topology. Optimize actual power and return connections, including via pairs and common impedance; model capacitor effective values and mounting parasitics. Verify filled connectivity, DC drop, impedance and transient response at applicable corners.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## DC PDN analysis

For supported native boards, define `simulation/pdn/intent.json` with physical
source and load terminals, ground returns, simultaneous currents, provenance
and voltage-drop budgets. Run `kicad-scene pdn solve <project>`, check
`kicad-scene pdn status <project>`, and inspect the viewer PDN stage. The
solver consumes actual filled copper and reports convergence, isolated copper,
terminal voltages, via currents, current density and power loss. Treat a
provisional current as provisional. A converged DC solve does not establish
AC impedance, transient response, thermal performance or hardware
qualification. See [PDN analysis](../../docs/PDN.md).

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### power integrity

- [antiresonance](references/power-integrity/antiresonance.md)
- [bulk capacitance](references/power-integrity/bulk-capacitance.md)
- [capacitor selection](references/power-integrity/capacitor-selection.md)
- [local decoupling](references/power-integrity/local-decoupling.md)
- [pdn validation](references/power-integrity/pdn-validation.md)
- [power plane neckdowns](references/power-integrity/power-plane-neckdowns.md)
- [power vias](references/power-integrity/power-vias.md)
- [rail budget](references/power-integrity/rail-budget.md)
- [reference transfer](references/power-integrity/reference-transfer.md)
- [target impedance](references/power-integrity/target-impedance.md)

## Optimizer power intent

Declare supply source pins, actual consumers, rail topology, startup/inrush, simultaneous activity, radio TX/RX, peak and RMS scenarios, temperature and stackup copper thickness. Give current and voltage-drop budgets provenance, distinguish provisional loads from verified worst cases, and account for common upstream current after branching. Use the widest practical pad connections consistent with assembly, clearances and electrical requirements. Expand promptly after genuinely constrained escapes. Follow [intentional power copper geometry](../kicad-layout/references/routing/power-polygons.md): plan coherent current-sized regions, retain useful cross-section along open corridors, and remove avoidable necks even when electrically legal. Check actual filled copper, islands, constrictions and suitably sized vias. Treat the DC mesh as a conduction model with explicit return copper; evaluate AC impedance, transient response, capacitor ESR/ESL, regulator behavior and thermal coupling separately. Do not enlarge every power net indiscriminately.
