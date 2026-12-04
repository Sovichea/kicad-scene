---
name: kicad-pi
description: Design PCB power distribution and power integrity; use for rail budgets, decoupling, PDN impedance, bulk capacitance, antiresonance, IR drop, power vias and reference transfer.
---

# kicad-pi

## Workflow

Allocate DC and transient rail error before choosing bypass/PDN topology. Optimize actual power and return connections, including via pairs and common impedance; model capacitor effective values and mounting parasitics. Verify filled connectivity, DC drop, impedance and transient response at applicable corners.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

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

Declare supply source pins, actual consumers, rail topology, startup/inrush, simultaneous activity, radio TX/RX, peak and RMS scenarios, temperature and stackup copper thickness. Give current and voltage-drop budgets provenance, distinguish provisional loads from verified worst cases, and account for common upstream current after branching. Request narrow legal pad exits followed by straight-sided tapered copper regions and suitably sized vias. Check necks, islands and actual connected copper. Treat the experimental DC mesh as a provisional supply-side model when ground is ideal; evaluate return resistance, transient impedance, capacitor ESR/ESL and regulator response independently. Do not enlarge every power net indiscriminately.
