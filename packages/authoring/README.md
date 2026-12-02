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
| placeField / fieldPair | Explicit readable reference and value positions. |
| block | Name a functional circuit region. |
| svg / native | Render and serialize the authored geometry. |
| validate | Check terminal coverage, net continuity, grid and crossing geometry. |

This initial implementation supports cardinal rotations; mirroring and general symbol editing are not implemented. Its native KiCad serialization and renderer overlay have not yet been exercised in native KiCad. The separate verify.mjs module independently checks net partitions in serialized schematics. See the experiment for regeneration and verification.
