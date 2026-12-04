---
name: kicad-optimizer
description: Control the experimental geometric PCB placement and routing optimizer using explicit engineering intent, hierarchy, locked anchors, authorized local negotiation, power polygons, differential routing and audited rollback.
---

# kicad-optimizer

Use this skill only when the optional experimental optimizer is actually available. kicad-scene review commands are non-destructive; explicit verification and export commands produce separate artifacts. Native KiCad files are the source of truth. The optimizer proposes geometry, not electrical, EMC or manufacturing acceptance. Resolve constraints through the same kicad-scene resolver used by DRC and load the relevant engineering specialists; do not guess electrical limits.

## Workflow

1. Discover actual installed capabilities, baseline revision, input schema, help and version reports. Read the specific experiment documentation and intent configuration. Never assume an operation or unified intent schema exists.
2. Extract sheet membership and electrical terminal identity; classify component mobility, protected copper, critical topology, per-net permissions and optimization objectives. Make every proposed exception explicit.
3. Plan coherent groups, reserve legal escapes and route critical blocks before inter-group signals. Compare alternatives using actual geometry. Protect unrelated routes.
4. For a blocked local route, authorize only specific affected nets, spur segments and permissible poses. Use a copy of the fingerprinted baseline and restore every displaced connection before acceptance. Current negotiation uses explicit trial lists and bounded corridor searches.
5. Independently audit the candidate, compare per-net connectivity and geometry, preserve baseline objects outside scope, report unsuccessful trials and roll back regressions. Treat an exhausted search as blocked, not proof of impossibility.
6. Have the engineering agent review the electrical tradeoffs, including SI, PI and EMC, and use appropriate independent tools. Native design authoring/export and final native ERC/DRC/parity remain separate. Do not claim fabrication readiness.

## Select references

- [intent](references/optimizer/intent.md)
- [hierarchy and placement](references/optimizer/hierarchy-and-placement.md)
- [routing negotiation](references/optimizer/routing-negotiation.md)
- [power regions](references/optimizer/power-regions.md)
- [differential geometry](references/optimizer/differential-geometry.md)
- [acceptance and rollback](references/optimizer/acceptance-and-rollback.md)

## Current capability boundary

Bounded routing is a supported production capability at `kicad_scene.routing` and `kicad-scene route`. Use explicit routing intent and the authoritative constraint bundle; accepted candidates are checked by standalone DRC. The historical experiment remains under `experiments/routing-aware-layout/` for evidence only. Automatic blocker selection, generic hierarchical floorplanning, arbitrary topology rerouting, differential-pair-aware routing and unrestricted component relocation are not implemented.

## Native candidate export

The production native exporter is `kicad-scene export-native`; it preserves complete footprints and project-local symbol libraries. The older template-backed exporter in `experiments/routing-aware-layout/native_export.mjs` remains historical and is not the normal workflow. Always export to a separate candidate path, then require native load, fill, DRC/unconnected and schematic parity before accepting interoperability. Electrical and EMC assessment remain agent-owned.
