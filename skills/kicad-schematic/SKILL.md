---
name: kicad-schematic
description: Design electronic circuit architecture and native KiCad schematics; use for requirements, power tree, component selection, interfaces, symbols, netlists, ERC and schematic-to-PCB parity.
---

# kicad-schematic

## Workflow

Before schematic capture, specify requirements, rails, states, fault behavior, endpoint levels and exact MPNs. During capture, verify each pin map and intended net; make design intent explicit for layout. After capture, inspect scene readability and native netlist/ERC; preserve unresolved functional checks.

Use native KiCad design files as the authority; kicad-scene is read-only. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Native composition

When authoring a schematic, compose the circuit, not a packing of symbols. Where available, use the separate native schematic authoring layer (packages/authoring/schematic.mjs) to resolve actual pin endpoints after rotation, specify grid-aligned placement, draw orthogonal wire paths, place fields, and emit junctions and power symbols. Keep functional clusters recognizable: regulator capacitors beside their regulator, voltage dividers vertical, oscillator and reset circuitry near their MCU, and USB termination near its corresponding interface. Use direct wires within a cluster; reserve labels and hierarchical ports for meaningful interfaces and avoid blanket pin-stub labels. Keep connected components within each functional cluster compact, with spacing proportional to the actual symbol and field geometry. Prefer straight local wires, short rail branches, and only enough clearance for readable fields and junctions. Reserve larger whitespace for separation between blocks. Place each reference and value close to its actual drawn symbol body, not at a fixed offset from its origin. Use roughly one text-height of clearance or less where legible; keep reference/value pairs compact, aligned, and clear of wires and pin text. Field coordinates may use a finer grid than electrical endpoints. Do not scale symbol or text sizes to compensate for overly long wires. Inspect SVG and native KiCad renders at both sheet and block scale; revise collisions, field readability and confusing crossings. Independently verify the serialized connectivity against the intended pin map and run native ERC before acceptance. Do not introduce an optimizer merely to replace explicit agent composition.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### architecture

- [component selection](references/architecture/component-selection.md)
- [design budget](references/architecture/design-budget.md)
- [design review](references/architecture/design-review.md)
- [fault analysis](references/architecture/fault-analysis.md)
- [interface matrix](references/architecture/interface-matrix.md)
- [power tree](references/architecture/power-tree.md)
- [reference designs](references/architecture/reference-designs.md)
- [requirements](references/architecture/requirements.md)

### schematic

- [connectors](references/schematic/connectors.md)
- [decoupling documentation](references/schematic/decoupling-documentation.md)
- [hierarchy](references/schematic/hierarchy.md)
- [net labels](references/schematic/net-labels.md)
- [netlist verification](references/schematic/netlist-verification.md)
- [pin types](references/schematic/pin-types.md)
- [power symbols](references/schematic/power-symbols.md)
- [readability](references/schematic/readability.md)

## Optimizer design intent

Map each board footprint to its actual schematic sheet-instance path, including repeated instances and nested hierarchy. Identify unassigned footprints explicitly. Supply block membership, inter-sheet interfaces, actual pin roles and critical topology to the optimizer. Use native net and terminal identities, not component prefixes or sheet names alone. Sheet cohesion is a placement preference with explicit cross-group exceptions. Avoid inferring proximity requirements solely from connectivity.
