# Native net class integration: implementation gap and acceptance tests

This document records limitations observed in the source snapshot used to
prepare the workflow revision. It is not a claim that new engine features
have been implemented. Reinspect the actual installed version.

- `packages/authoring/schematic.mjs` exposes schematic wire/label primitives,
  but lacks dedicated native rule-area/directive primitives.
- `src/kicad_scene/constraints.py` `netclass_for` selects one class from
  project assignments or the first matching pattern. It does not implement
  KiCad 10 per-property priority aggregation across all memberships.
- `src/kicad_scene/constraint_bundle.py` exports per-net clearance and
  track-width minima plus global via minima. It is not a complete native
  class-specific nominal width/via/differential-property policy.
- Native membership extraction, area/directive rendering and synchronized
  roundtrip behavior must be demonstrated before claiming end-to-end support.

Proposed implementation sequence:

1. Add typed native rule-area, directive and label-field authoring with
   geometry validation, stable identity and a versioned project class API.
2. Parse/render these objects and resolve actual memberships from serialized
   schematic hierarchy and connectivity, or a verified native export.
3. Resolve all memberships with KiCad 10 class priority and per-property
   Default fallback; preserve provenance and explicit unsupported reports.
4. Extend the constraint bundle and route intent to carry class-specific
   nominal widths, clearance, via dimensions and relevant differential
   parameters independently of enforceable minima. Invalidate stale
   fingerprints and retain native class settings in export.
5. Test a real KiCad 10 roundtrip with four SPI wires through one area,
   an unrelated adjacent wire, a crossing supply outside the area, a bus
   directive, an unnamed net, hierarchical instances, overlapping classes
   and property fallback. Verify native load, class membership, visual
   output, unchanged connectivity, ERC, routing dimensions and strict DRC.
   Test independent bundles sharing one class and mixed-class bundles.
   Verify new native project settings survive export and regeneration.

Do not treat these future implementation tests as evidence already obtained.
See the workflow policy for supported alternatives while gaps remain.
