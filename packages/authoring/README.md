# Native schematic authoring primitives

A dependency-light authoring layer outside the read-only scene engine. An agent supplies the composition; the layer handles library pin geometry, coordinate transforms, validation, native serialization and previews. See the complete working example in experiments/uno-synthesis/compose.mjs.

| Operation | Purpose |
|---|---|
| placeSymbol | Place and rotate a real library symbol at an explicit grid coordinate. |
| pin | Resolve a numbered pin endpoint after rotation. |
| connect | Specify an orthogonal wire path belonging to an intended net. |
| junction | Explicit branch node. |
| powerSymbol | Place a stock power terminal. |
| label | Add a deliberately scoped label or hierarchical port. |
| noConnect | Mark an intentional open pin. |
| placeField / fieldPair | Explicit readable reference and value positions; placeField accepts 12.5 mil coordinates. |
| block | Name a functional circuit region. |
| svg / native | Render and serialize the authored geometry. |
| validate | Check terminal coverage, net continuity, grid and crossing geometry. |

## Composition contract

Electrical coordinates are integer 50 mil grid units. Explicit field coordinates may be multiples of 0.25 grid unit (12.5 mil). Reference and value fields should sit close to the transformed visible body, with a compact aligned pair. Use explicit `placeField` calls when the default pair spacing or anchor is unsuitable. Keep local routes short and recognizable without reducing symbol size or replacing connections with labels. See the schematic skill's readability reference for visual acceptance criteria.

This initial implementation supports cardinal rotations; mirroring and general symbol editing are not implemented. Its native KiCad serialization and renderer overlay have not yet been exercised in native KiCad. The separate verify.mjs module independently checks net partitions in serialized schematics. See the experiment for regeneration and verification.
