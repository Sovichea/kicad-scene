---
name: kicad-optimizer
description: Control the experimental geometric PCB placement and routing optimizer using explicit engineering intent, hierarchy, locked anchors, authorized local negotiation, power polygons, differential routing and audited rollback.
---

# kicad-optimizer

Use this skill only when the optional experimental optimizer is actually available. The kicad-scene core remains read-only and dependency-free. Native KiCad files are the source of truth. The optimizer proposes geometry, not electrical, EMC or manufacturing acceptance. Load the relevant engineering specialists to derive the constraints; do not guess electrical limits.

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

The experimental branch contains versioned CT200h reports V3–V12. V9 demonstrates explicit scoped rip-up and restoration with actual-board paired-via routing. It does not yet implement automatic blocker selection, generic hierarchical floorplanning, arbitrary topology rerouting or unrestricted component relocation. Locate `experiments/routing-aware-layout/V9.md` and `negotiation_intent.json` in the repository if available. Do not mistake an installed skill for installed experimental code.

## Native candidate export

V12 provides a narrow optional template-backed native exporter. Check `experiments/routing-aware-layout/V12.md` and the supported source format. Verify source fingerprint and preserve native footprint, net and schematic identities. Export only to a separate candidate path; do not modify the user's native project. Generated zones are unfilled. Require actual native load, refill, DRC/unconnected and schematic parity before declaring native acceptance. Electrical and EMC assessment remain agent-owned.
