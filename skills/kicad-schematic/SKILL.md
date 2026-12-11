---
name: kicad-schematic
description: Design electronic circuit architecture and native KiCad schematics; use for requirements, power tree, component selection, interfaces, symbols, netlists, ERC and schematic-to-PCB parity.
---

# kicad-schematic

## Workflow

Use actual host subagents whenever possible for independent datasheet/part/catalog
research, subsystem design, catalog SVG planning and native child-sheet or
functional-block work. Freeze interfaces and reference allocations; isolate
block artifacts and assign a single owner to each shared sheet. The lead
integrates the hierarchy and verifies the exact native candidate. See
[parallel engineering execution](../../docs/AGENT-PARALLEL.md).

Before schematic capture, specify requirements, rails, states, fault behavior, endpoint levels and exact MPNs. During capture, verify each pin map and intended net; make design intent explicit for layout. After capture, inspect scene readability and standalone netlist/ERC; preserve unresolved functional checks.

Start with [kicad-scene](../kicad-scene/SKILL.md) and the relevant installed guide. Existing native files are the authority for imported projects; authored intent and exact catalog definitions are authoritative during new design. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run applicable standalone ERC/DRC/parity, including physical connectivity. Native KiCad is optional independent validation; record unavailable or not-run checks separately. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## SVG-first composition

**Plan in SVG first, materialize native geometry second.** Prefer the installed
Python `kicad_scene.schematic_plan.SchematicPlan` where supported (see
AUTHORING.md). For unported hierarchy or other features use the legacy
`SchematicPlan` API (`packages/authoring/schematic-plan.mjs`) with the approved
M1 part/pin/net mapping and pinned catalog definitions. It shares the `Sheet`
geometry model; do not write a separate SVG drawing script or manually
translate reviewed coordinates. Compose and visually inspect compact local
circuits first with `renderSVG()` and `inspectGeometry()`. Prefer relative
pin alignment, facing placement, deliberate wire paths and measured fields;
use diagnostic overlays to refine, not to chase microscopic imperfections.
Save each resolved `snapshot()` in tracked compose inputs under `source/`;
keep draft SVGs in `outputs/`. Subagents return independent block snapshots
with frozen interfaces and identical M1/catalog revision identities; the lead
assembles them with `appendBlock`, then reviews the entire sheet. Use
`planHierarchy` for root layout and port ordering before native serialization.
Materialize the reviewed plan with `toSheet()` and pass the reviewed root
geometry to `composeHierarchy`. Do not rerun field placement over reviewed
geometry. The SVG is a review artifact, not an electrical source. See the
public AUTHORING.md and schematic planning guide for the API and limits.
Small targeted corrections to existing schematics need not recreate a complete plan. Reserve full native
plotting, audit and ERC for the completed candidate, not each planning edit. Once the sheet
composition is satisfactory, serialize the native candidate and render every
root/child sheet using actual KiCad 10 plotting. Inspect all native plots at
page and block scale. From this point, correct residual drawing defects directly
in the authoritative native KiCad sheets (GUI or targeted native edit), NOT by
returning to SVG composition or regenerating over human edits. Replot and
inspect after each adjustment. Reconcile finalized native changes into the
original reproducible compose workflow using explicit source updates or
`captureNativeCorrections` / `replayNativeCorrections`. Regenerate into a
separate directory and require exact native sheet reproduction, not visual
similarity. Run `schematic-render`, complete per-sheet review observations,
and run `schematic-reproduction` with persistent compose inputs. Then run
independent native audit, lint, strict ERC and connectivity/parity checks.
M2 requires current native plot/review and reproduction evidence; no authoring
SVG fallback or stale composition report can substitute. If actual native
plotting or reproduction is unavailable, report the blocker, not approval.

## Native composition

**Start from the exact manufacturer application schematic and PCB/layout reference for each major device.** Preserve functional symbol units, pin order/sides, local component orientation and direct wiring; adapt only when requirements or constraints require it. Follow the [manufacturer-led composition guide](../../docs/SCHEMATIC-REFERENCES.md) and record applicability/deviations. At M2 require the native `schematic-audit` to pass before requesting human approval. A label-connected component grid fails even when ERC passes. Check report freshness with `schematic-audit --check-report` and use `schematic-diagnose --sheet ... --ref ... --local` for actionable geometry before inspecting framework source; load the [diagnostic guide](../../docs/SCHEMATIC-DIAGNOSTICS.md) on demand. Escalate only after checking native geometry and record verified reusable lessons.

For new projects use the [native schematic drawing defaults](references/schematic/readability.md#native-schematic-drawing-defaults): 6 mil wires, 12 mil buses, 40 mil junction diameter. Keep preview and native geometry consistent; preserve existing approved settings.

Compose the electrical circuit as a visual explanation, not a packing of symbols. Read [readability](references/schematic/readability.md) before placing components. Where available, use the separate native schematic authoring layer (`packages/authoring/schematic.mjs`); read the public `.kicad-scene/AUTHORING.md` contract first. The agent owns topology, functional partition, anchor positions and engineering intent. During SVG planning, prefer deterministic local helpers (`pinGeometry`, `placeFacing`, `connectFacing`, `autoFields`, `fitBlock`, `readabilityReport`) to mental coordinate calculation. For multi-function boards use a root and functional child sheets via `composeHierarchy` and review the full hierarchy. Follow [hierarchy](references/schematic/hierarchy.md): actual root signal wires between directional subsystem ports, with verified shared global power omitted for clarity where appropriate. Use verified catalog objects and resolved native definitions. For existing files use stale-safe UUID-targeted edits where the transaction verifier supports the hierarchy, and preserve unrelated bytes; never regenerate an existing design merely to move a field. Use an optimizer only for demonstrated geometric needs, not as a substitute for composition.

1. Retrieve and render exact library units and pin identities. Open and refine a `SchematicPlan` of recognizable functional circuits before allocating sheet space.
2. Compose local topology first. Resolve transformed pin endpoints, choose symbol orientations and place directly connected parts close together before wiring. Prefer a single straight connection when aligned, then the simplest necessary elbow or branch. Move or rotate parts rather than accepting avoidable detours. Draw short local wires using the [preferred wiring conventions](references/schematic/readability.md#preferred-wire-topology-and-junction-style): orthogonal staggered T-junctions; only short unjoined TX/RX crossovers may use diagonals. A horizontal rectangular resistor Value may be centered inside its own body when readable; minor outline overlap is permitted (0.15 mm fit tolerance); keep Reference outside. Prefer descriptive local net labels between distinct same-sheet functional subsystems whenever continuous wiring would make the sheet less readable. Each subsystem may be a separate drawing island with its own coherent direct wiring; no requirement exists to physically wire all blocks together. Use hierarchical ports for cross-sheet interfaces. Never default to a label on every pin. Reject a collection of individually labelled symbols when the local circuit can be drawn directly. Complete and review each functional circuit before integration; independent child sheets and isolated blocks should proceed concurrently when actual host subagents are available.
3. Compact the circuit before allocating its page region. Keep local spacing proportional to symbol and field sizes; reserve larger whitespace between blocks. Keep at least one 50 mil grid interval of clear space between unrelated visible objects as the default, increasing it for dense wiring and text. Align series passives, parallel branches and associated supply/ground symbols wherever practical; avoid unrelated wires through bodies, fields or power glyphs. Do not stretch a small circuit to fill a sheet, shrink symbols/text, or replace direct intra-subsystem connections with labels merely to improve length metrics. Legitimate inter-subsystem labels are encouraged for clarity; the native audit checks fragmentation within declared functional blocks. Give every functional block a descriptive title and concise engineering notes in the native schematic, using a separate fitted unfilled dashed rectangle for every functional block on a multi-block sheet. Keep its title and notes inside and leave whitespace between frames. A single-purpose sheet may omit a redundant outer frame. Follow the Custom OBD2 dongle examples and exception rules in the readability reference. Complete, inspect and correct each block before integrating; independent blocks need not wait for one another.
4. Place references and values immediately beside their actual symbol bodies, with compact aligned pairs and enough clearance to avoid ambiguity or collisions.
5. Resolve automatic field-placement failures and review `inspectGeometry()` in the plan; materialize the reviewed geometry using `toSheet()` without rearranging fields. Render its SVG after substantive composition changes and inspect each changed block and the assembled sheet before serialization. Once visually satisfactory, serialize and independently run `kicad-scene lint` and `schematic-audit` against the exact native candidate. Inspect actual native KiCad plots, correct residual defects directly in native sheets, replot, reconcile the compose source and independently verify reproduction and final evidence. Fix visible defects before claiming visual acceptance. Present actual rendered SVG previews inline when the client supports it (a rasterization of the same SVG is acceptable); provide original SVG links as supplementary access. Do not substitute an illustrative redraw or link-only response for visual review.
6. Independently compare serialized connectivity and intentional no-connects against the baseline or approved intent; run native KiCad load, ERC and netlist parity when available. Report any unverified checks explicitly.


## Native net class assignment

Follow [native net classes and rule areas](references/schematic/net-classes.md).
Design reusable class properties at M1, author native rule areas/directives
on coherent signal groups at M2 when supported, and verify actual project
class definitions, effective membership and connectivity. Use precise native
label/pattern assignments where more suitable. Preserve compact composition.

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
