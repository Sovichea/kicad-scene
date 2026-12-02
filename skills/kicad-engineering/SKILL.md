---
name: kicad-engineering
description: Design, inspect, modify and verify KiCad schematics, PCB layouts, symbols and footprints. Use for electrical engineering, component placement, routing, RF, high-speed digital, differential and analog circuits, power integrity, EMI/EMC, vias, grounding and manufacturing review using kicad-scene and native KiCad.
---

# KiCad engineering

Use native KiCad files as the authority. kicad-scene is a read-only geometric inspection and prediction tool, not an electrical or electromagnetic solver. Never claim that passing ERC/DRC proves circuit function, signal integrity, thermal safety, EMC compliance or manufacturing readiness.

## Workflow

1. Establish requirements and obtain exact device datasheets, package land patterns, hardware design guides, interface specifications, reference designs and fabricator stackup/rules. Record missing evidence rather than inventing specifications.
2. Discover available Python, kicad-scene and KiCad CLI/authoring capabilities. Run installed tools' help/version commands; do not assume a setup manager exists. Reuse compatible tools; obtain permission for system-wide installation. Core scene review works without KiCad; native verification needs KiCad.
3. Resolve the intended project; record baseline scene and native findings before edits. Read the index/findings and targeted zoom rather than dumping full scene JSON. Read raw native objects where required to understand actual connectivity, stackup, fills or settings.
4. For PCB work, read [design intent, stackup and placement](references/pcb/foundation.md) first. Classify nets and current loops before placement. Select applicable references below; multiple classes may apply to the same net.
5. Establish fixed mechanical positions, reference layers, power domains, keepouts, interface budgets and critical topology. Place functional clusters by actual pins and return paths, not footprint centers. Route critical nets first. Evaluate candidate locations with nearest/distance/space and supported probe operations where useful. Check documented command arguments and limitations; don't assume a hypothetical move preserves connectivity.
6. Apply targeted native edits or use appropriate KiCad authoring APIs. Preserve unrelated objects and constraints. Refill zones and rebuild the scene after actual edits.
7. Compare baseline and final scenes with review, inspect relevant geometry and use suggest only for supported geometric defects. Independently run applicable native ERC/DRC including unconnected and schematic-parity findings. Review electrical design, SI/PI/EMC, mechanical and assembly requirements separately. Use selective render/STEP inspection if geometric or physical uncertainty remains.
8. Report changes, design intent, sources, constraints, observed findings, calculations/simulations, pending checks and limitations. Never silently waive a requirement, change manufacturing rules to clear DRC, or fix unrelated baseline defects without scope justification.

## Reference routing

- [Foundation](references/pcb/foundation.md): stackup, return paths, functional placement, routing order, copper, geometry and validation.
- [Signal integrity](references/pcb/signals.md): RF, antennas, digital edges, differential pairs, DDR, clocks, CAN/RS-485, vias and transitions.
- [Power and analog](references/pcb/power-analog.md): decoupling, PDN, switch-mode power, high current, ADC/DAC, precision and high-speed analog, sensing and thermal.
- [EMC and manufacturing](references/pcb/emc-manufacturing.md): shielding, stitching, cable interfaces, ESD, isolation, fabrication/assembly and final review.
- [Source registry](references/pcb/sources.md): reference guidance and applicability. Consult exact device/interface documents for numerical limits.

## Mandatory engineering discipline

Record each electrical requirement with source, applicability, units and acceptance method. Distinguish mandatory limits from recommended practice, calculated targets and provisional heuristics. Do not invent stackups, impedance, skew, clearance, via spacing, current capacity, guard potentials, antenna clearances or safety margins. There is no universal 3W separation, 50-ohm impedance, ground-split rule, via pitch or bypass value.

Do not treat a pattern from another device or stackup as copy-ready. If a validated pattern library becomes available, load only relevant reference scenes and intent/evidence, adapt to the actual design, and independently verify. Do not claim unavailable patterns or simulations exist.

A geometric proxy (distance, loop area, route length) is not a measurement of impedance, loss, radiation, coupling, inductance, temperature or electrical continuity. Label what is observed, calculated, simulated, unverified, or not applicable. If a required check cannot be done, keep its status open.

## Specialist skill suite

This skill coordinates a suite of 12 independently discoverable specialist skills. Load only those applicable to the actual task, then read their linked references on demand. When all skills are installed side by side, use the following local paths; if a specialist is unavailable, use the compact references above and obtain authoritative device guidance.

- [kicad-schematic](../kicad-schematic/SKILL.md): Design electronic circuit architecture and native KiCad schematics; use for requirements, power tree, component selection, interfaces, symbols, netlists, ERC and schematic-to-PCB parity.
- [kicad-library](../kicad-library/SKILL.md): Create, inspect and validate KiCad symbols, footprints and project libraries; use for pin maps, package land patterns, pad numbering, paste, mask, courtyard and 3D fit.
- [kicad-layout](../kicad-layout/SKILL.md): Plan and review PCB stackup, component placement, copper routing, reference planes, fanout, vias and autorouting; use for actual KiCad board geometry and physical placement changes.
- [kicad-si](../kicad-si/SKILL.md): Analyze signal integrity and interface layout for fast digital, differential pairs, clocks, DDR, USB, Ethernet, PCIe, MIPI, CAN, RS485, SPI and other buses.
- [kicad-pi](../kicad-pi/SKILL.md): Design PCB power distribution and power integrity; use for rail budgets, decoupling, PDN impedance, bulk capacitance, antiresonance, IR drop, power vias and reference transfer.
- [kicad-rf](../kicad-rf/SKILL.md): Design or review RF and microwave PCB layout, antennas, matching networks, microstrip, stripline, grounded coplanar waveguide, launches, fences, shielding and RF measurement.
- [kicad-analog](../kicad-analog/SKILL.md): Design and review precision analog, mixed-signal and high-speed analog PCBs, ADC/DAC, voltage references, guard rings, Kelvin sensing, feedback and noise.
- [kicad-emc](../kicad-emc/SKILL.md): Review electromagnetic interference, EMC, shielding, grounding, cable bonding, stitching, ESD, surge, protection and isolation in PCB designs.
- [kicad-power](../kicad-power/SKILL.md): Design and review power electronics PCB layouts for buck, boost, buck-boost, flyback, switch nodes, gate drive, feedback, current sensing and filter stability.
- [kicad-thermal](../kicad-thermal/SKILL.md): Evaluate thermal design of PCB electronics; use for power loss, thermal resistance, exposed pads, thermal vias, copper spreading, heatsinks and enclosure airflow.
- [kicad-manufacturing](../kicad-manufacturing/SKILL.md): Prepare and review KiCad PCB fabrication, assembly, test and release deliverables; use for DFM, DFA, DFT, drill, mask, paste, panel, BOM, placement, Gerbers, STEP and bring-up.
- [kicad-simulation](../kicad-simulation/SKILL.md): Plan, run and interpret circuit, parasitic, transmission-line, full-wave EM and thermal simulations for KiCad designs and engineering pattern validation.

A net can require multiple specialties: for example, a USB-C interface may need schematic, SI, EMC, layout, power and manufacturing review. Resolve conflicts using the actual constraint and physical mechanism, not a majority of general guidelines. No specialist instruction overrides authoritative safety, device, interface or fabrication requirements.
