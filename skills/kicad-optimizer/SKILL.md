---
name: kicad-optimizer
description: Control experimental bounded PCB routing and supported experimental placement optimization using explicit engineering intent, hierarchy, locked anchors, authorized local negotiation, power polygons, differential routing and audited rollback.
---

# kicad-optimizer

Freerouting is the default general router. Select the experimental bounded router explicitly with `--backend bounded` for these scoped operations; discover both with `kicad-scene capabilities --format json`. Other experimental optimizer operations require separate demonstrated availability. kicad-scene review commands are non-destructive; explicit verification and export commands produce separate artifacts. Native KiCad files are the source of truth. The optimizer proposes geometry, not electrical, EMC or manufacturing acceptance. Resolve constraints through the same kicad-scene resolver used by DRC and load the relevant engineering specialists; do not guess electrical limits.

## Workflow

1. Discover actual installed capabilities, baseline revision, input schema, help and version reports. Read `kicad-scene guide routing` and the production routing documentation and intent configuration. Never assume an operation or unified intent schema exists.
2. Verify the [manual mechanical placement gate](../kicad-layout/references/placement/mechanical.md). Connectors and mounting holes require approved manual poses and immutable anchor constraints before optimization. Extract sheet membership and electrical terminal identity; classify critical and flexible mobility, protected copper, critical topology, per-net permissions and objectives. Changes to anchors need new manual approval, never a routing exception.
3. Plan coherent groups, reserve legal escapes and route critical blocks before inter-group signals. Use `route --backend bounded --checkpoint` for one branch, two-terminal rebuild or atomic group, not an unattended whole-board run. Read the report and review SVG; assess actual geometry, remaining ratsnest crossings and future access. Reject poor legal routes and retry from the same parent. Promote only reviewed candidates and dynamically choose the next transaction. Protect unrelated routes.
4. For a blocked local route, authorize only specific affected nets, spur segments and permissible flexible poses. Exclude connectors and mounting holes from all movable/search/trial lists and rip-up displacement. Use a copy of the fingerprinted baseline and restore every displaced connection before acceptance. Current negotiation uses explicit trial lists and bounded corridor searches.
5. Independently audit the candidate, compare per-net connectivity and geometry, verify approved anchor poses and keepouts, preserve baseline objects outside scope, report unsuccessful trials and roll back regressions. Treat an exhausted search as blocked, not proof of impossibility.
   For power-region trials, apply the [power-region policy](references/optimizer/power-regions.md) and reject avoidable constrictions or boundary oscillations even when DRC and PDN limits pass. Inspect actual free space and compare a simpler local candidate where feasible.
6. Have the engineering agent review the electrical tradeoffs, including SI, PI and EMC, and use appropriate independent tools. Standalone authoring, export and final ERC/DRC/parity remain separate; native verification is optional independent evidence. Do not claim fabrication readiness.

## Select references

- [intent](references/optimizer/intent.md)
- [hierarchy and placement](references/optimizer/hierarchy-and-placement.md)
- [routing negotiation](references/optimizer/routing-negotiation.md)
- [power regions](references/optimizer/power-regions.md)
- [differential geometry](references/optimizer/differential-geometry.md)
- [acceptance and rollback](references/optimizer/acceptance-and-rollback.md)

## Current capability boundary

Bounded routing is an experimental opt-in capability at `kicad_scene.routing` and `kicad-scene route --backend bounded`. Freerouting remains the default for general routing. Use explicit routing intent and the authoritative constraint bundle; accepted candidates are checked by standalone DRC. Historical experiments are retired from the active tree; production interfaces are authoritative. The bounded production placement-optimize command compares authorized SMD poses using actual route trials and preserves existing copper/connectivity. Differential group routing and explicit outer-layer transitions are supported within documented limits. Discover installed capabilities and see [routing documentation](../../docs/ROUTING.md). Do not assume global floorplanning, unrestricted movement or a built-in mechanical approval validator.

## Native candidate export

The production native exporter is `kicad-scene export-native`; it preserves complete footprints and project-local symbol libraries. The historical template-backed exporter is not the production workflow. Always export to a separate candidate path, use standalone fill and verify final DRC/unconnected and parity. For native interoperability acceptance, run native load and verification when available; report not run separately. Electrical and EMC assessment remain agent-owned.
