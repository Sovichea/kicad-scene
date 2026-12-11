---
name: kicad-engineering
description: Design, inspect, modify and verify KiCad schematics, PCB layouts, symbols and footprints. Use for electrical engineering, component placement, routing, RF, high-speed digital, differential and analog circuits, power integrity, EMI/EMC, vias, grounding and manufacturing review using kicad-scene and native KiCad. Coordinate PCB and enclosure, 3D printing, mechanical joints, material selection and electromechanical verification when relevant.
---

# KiCad engineering

Use actual host subagents whenever possible across independent electrical,
mechanical, research, simulation, SI/PI/EMC, manufacturing and verification tasks.
Dispatch concurrently with frozen shared requirements and isolated write scopes;
lead integration and final evidence remain mandatory. See
[parallel engineering execution](../../docs/AGENT-PARALLEL.md).

Start with [kicad-scene](../kicad-scene/SKILL.md) or `kicad-scene guide start`. Existing native files are the authority for imported projects; authored intent and frozen component definitions are authoritative during new design. kicad-scene review commands are non-destructive; explicit netlist, erc, parity, drc, fill, constraints and export-native commands provide standalone checks and generated artifacts. It is not an electrical, signal-integrity, thermal or electromagnetic solver. Never claim that passing ERC/DRC proves circuit function, signal integrity, thermal safety, EMC compliance or manufacturing readiness.

## Standalone capability map

- `netlist`, `erc`, `parity`, `drc`, `route`, `fill` and `export-native` run without KiCad.
- `constraints` writes the same resolved rules used by DRC; add `--check bundle.json` and treat exit code 3 as stale.
- `export-native` preserves recorded native footprints and schematic symbols, writes project-local libraries and tables, and fails when a definition is missing. Do not request `--allow-placeholder-footprints` for production work.
- `fill` enforces thermal, priority, minimum width, island and connectivity rules; `--require-current-zones` rejects missing or stale evidence.
- The reproducible end-to-end gate is `tools/validate_independent_workflow.py --author --catalog <catalog> --output <dir> --native <kicad-cli>`. Native execution errors, missing reports and unexpected native violations fail it.
- Native advisory silkscreen and copper-sliver warnings are reported separately. Do not turn them into a clean claim.

## Workflow

1. Establish requirements and obtain exact device datasheets, package land patterns, hardware design guides, interface specifications, reference designs and fabricator stackup/rules. Record missing evidence rather than inventing specifications.
2. Discover installed tools with `kicad-scene capabilities --format json` and command help. Use the compatible checkout's JavaScript authoring APIs and standalone Python engines. Obtain permission for system-wide installation. Native KiCad is an optional independent verification or explicit format-conversion tool, not required for supported standalone authoring. Use a separate working copy when the project is open or locked, and after a format-only conversion reopen the project and confirm that exported connectivity is unchanged.
3. Resolve the intended project; record baseline scene and native findings before edits. Read the index/findings and targeted zoom rather than dumping full scene JSON. Read raw native objects where required to understand actual connectivity, stackup, fills or settings.
4. For PCB work, read [design intent, stackup and placement](references/pcb/foundation.md) first. Classify nets and current loops before placement. Select applicable references below; multiple classes may apply to the same net.
5. Complete the [manual mechanical placement gate](../kicad-layout/references/placement/mechanical.md) before automated placement or routing. Require approved manual connector and mounting-hole positions/orientations, physical alignment datums and keepouts; freeze them. Do not self-approve an agent-generated proposal. Establish reference layers, power domains, keepouts, interface budgets and critical topology around these anchors. Place functional clusters by actual pins and return paths, not footprint centers. Route critical nets first. Evaluate candidate locations with nearest/distance/space and supported probe operations where useful. Check documented command arguments and limitations; don't assume a hypothetical move preserves connectivity.
6. Apply supported scoped edits or use kicad-scene authoring and routing APIs. During design use `route --audit --audit-review`, author and verify critical copper or explicitly select experimental `route --backend bounded --checkpoint` for scoped work. After internal M4 acceptance use default Freerouting with board intent and protected critical nets. Inspect the copper delta, ratsnest and future access before promoting candidates. Preserve unrelated objects and constraints; refill and rebuild the scene at the final verification stage.
7. Compare baseline and final scenes with review, inspect relevant geometry and use suggest only for supported geometric defects. Run standalone ERC, parity, DRC and current-zone checks; independently run native checks when available or required and record their separate status. Compare final anchor geometry against the approved manifest. Review electrical design, SI/PI/EMC, mechanical and assembly requirements separately. Use selective render/STEP inspection if geometric or physical uncertainty remains.
8. Report changes, design intent, sources, constraints, observed findings, calculations/simulations, pending checks and limitations. Never silently waive a requirement, change manufacturing rules to clear DRC, or fix unrelated baseline defects without scope justification.

## Electromechanical workflow

For an enclosure or product assembly, establish PCB/enclosure interface control before placement: board revision, outline, thickness, datums, mounting features, component/connector envelopes on both sides, plug/cable swept volumes, antenna keepouts, thermal paths, isolation and assembly access. Use populated KiCad STEP export with explicit coordinate transform and model-coverage audit; check native CAD solids and worst-case tolerances. Do not infer 3D fit from scene bounding boxes. Select exact production process/material and validate actual parts. Keep mechanical tools and optional solver dependencies separate from the scene engine.

## Reusable engineering knowledge

Before selecting components or repeating an engineering investigation, consult the [engineering knowledge index](references/knowledge/index.md). Load relevant records only, recheck their scope and primary sources, and recalculate for the actual design. Preserve new findings, equations, corrections, negative results and verification limits in the knowledge collection, even when a stage is blocked. Knowledge does not replace project-specific milestone approval.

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

This skill coordinates a suite of 19 independently discoverable specialist skills. Load only those applicable to the actual task, then read their linked references on demand. When all skills are installed side by side, use the following local paths; if a specialist is unavailable, use the compact references above and obtain authoritative device guidance.

- [kicad-optimizer](../kicad-optimizer/SKILL.md): Use experimental bounded routing and supported experimental optimizer operations with explicit intent and audited candidate negotiation.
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

## Mechanical specializations

- [mechanical-enclosure](../mechanical-enclosure/SKILL.md): Design electronic enclosures and integrated PCB assemblies; use for STEP integration, mounting, standoffs, connector cutouts, cable relief, lids, buttons, thermal airflow, sealing, RF, EMC, drop and serviceability.
- [mechanical-additive](../mechanical-additive/SKILL.md): Design functional parts and enclosures for FFF/FDM, SLA, SLS and other additive processes; use for print orientation, anisotropy, layer settings, wall thickness, supports, tolerances, inserts, calibration and slicer validation.
- [mechanical-fastening](../mechanical-fastening/SKILL.md): Design plastic and mechanical joints, snap fits, screws, inserts, bosses, captured nuts, press fits, adhesives, hinges and retention; use for force, strain, creep, fatigue and serviceable assemblies.
- [mechanical-materials](../mechanical-materials/SKILL.md): Select and evaluate engineering materials for enclosures and printed or molded parts; use for PLA, PETG, ABS, ASA, PA, PC, TPU, composites, temperature, creep and environmental compatibility.
- [mechanical-dfm](../mechanical-dfm/SKILL.md): Design mechanical products for manufacturing and assembly; use for injection molding, machining, sheet metal, tooling, draft, undercuts, tolerance stackups, drawings and production transition.
- [mechanical-simulation](../mechanical-simulation/SKILL.md): Plan, execute and interpret structural, contact, fatigue, thermal, modal and tolerance simulations for CAD and PCB enclosures; use for snap-fit force/strain, bosses, load paths and reproducible validation.

Select only the applicable mechanical skills; combine with RF, EMC, PCB layout, thermal and manufacturing as needed. For multi-domain changes, use the same PCB and CAD revisions and independently verify electrical, mechanical and product-level requirements.

## Experimental optimization workflow

When the experimental optimizer is available, load [kicad-optimizer](../kicad-optimizer/SKILL.md) if installed. Derive agent-owned design intent from the relevant specialists before requesting any placement or routing change. Record the baseline fingerprint, allowed object changes, hard constraints, preferences and acceptance evidence. Use bounded trials, independent geometry checks and rollback. Do not assume the experiment is part of the read-only core, a native PCB writer or a production autorouter. The agent owns electrical, EMC and manufacturing judgments; use external verification when required.
