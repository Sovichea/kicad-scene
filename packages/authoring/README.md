# Native schematic authoring primitives

A dependency-light authoring layer outside the read-only scene engine. An agent supplies the composition; the layer handles library pin geometry, coordinate transforms, validation, native serialization and previews. See the complete working example in demo/uno-compatible/compose.mjs.

| Operation | Purpose |
|---|---|
| placeSymbol | Place and rotate a real library symbol at an explicit grid coordinate; options support mirror x/y and body style. |
| pin | Resolve a numbered pin endpoint after rotation. |
| connect | Specify an orthogonal wire path belonging to an intended net. |
| junction | Explicit branch node. |
| powerSymbol | Place a stock power terminal. |
| powerFlag | Place a stock `PWR_FLAG` power-output marker on a named net. |
| label | Add a deliberately scoped label or hierarchical port. |
| noConnect | Mark an intentional open pin. |
| placeField / fieldPair | Explicit readable reference and value positions; placeField accepts 12.5 mil coordinates. |
| block | Name a functional circuit region. |
| svg / native | Render and serialize the authored geometry. |
| pageLayout | Return the stored A4/A3/A2 frame, content area and title-block reservation. |
| projectFiles | Emit `.kicad_pro`, `sym-lib-table` and exact `libraries/symbols/` files from the serialized embedded definitions. |
| validate | Check terminal coverage, net continuity, grid, crossing geometry and page-layout reservations. |

## Composition contract

Electrical coordinates are integer 50 mil grid units. Explicit field coordinates may be multiples of 0.25 grid unit (12.5 mil). Reference and value fields should sit close to the transformed visible body, with a compact aligned pair. Use explicit `placeField` calls when the default pair spacing or anchor is unsuitable. Keep local routes short and recognizable without reducing symbol size or replacing connections with labels. Resolve actual pin endpoints with `pin` and choose `placeSymbol` coordinates/orientations before `connect`; move components rather than accepting avoidable long paths. Prefer direct `connect` for local topology over `pinLabel` for each component. Use `block` for descriptive titles and dashed frames. This version of the API has no general free-text note primitive: add the required notes through a supported native non-electrical text operation or scoped edit, record reproducible steps, and inspect the final native render and reverify connectivity. Do not substitute a title or external README for block notes. Functional block frames and hierarchical sheets are validated against the stored page layout: the 12 mm content frame and the bottom-right title block are reserved before serialization. Electrical endpoints, orthogonal wires and field anchors are also rejected inside the title block. The A4/A3/A2 data comes from the versioned `src/kicad_scene/data/page_layouts.json` contract used by both Python and JavaScript. See the schematic skill's readability reference for visual acceptance criteria.

## Catalog and native edits

`catalog-node.mjs` opens either an extracted V1 manifest directory (`api/v1`) or a compressed `kicad-scene-library-package/1` directory through `openCatalogSource`. The extracted reader verifies per-file SHA-256. The compressed reader in `compressed-catalog.mjs` verifies the package identity, descriptor hashes and sizes, decompresses only the selected library or shard, resolves inheritance, and bounds its decompressed-library cache. Both expose `symbol(id)`, `footprint(id)`, `object(kind,id)` and `pair(symbolId,footprintId)`; the compressed methods are asynchronous, so composed fixtures use `await`. `pair` reports numbered copper-pad parity, not electrical compatibility. Read the exact selected object; do not infer geometry from names. The manifest must come from a trusted verified build. The browser-compatible classes accept caller-provided read, digest and decompression functions.

`catalog-search.mjs` searches the metadata-only discovery index without loading geometry. It supports exact IDs and names, token, keyword and description matches, package-size ranking, library and kind filters, pin/pad limits, footprint filters and offset pagination. `createSearch(payload).page(query,options)` returns `{total,offset,limit,results}`; `search()` returns only the result array.

`placeSymbol(ref,x,y,angle,unit,{mirror:'x'|'y'|null,style:1})` supports cardinal rotations and pre-rotation reflections in the KiCad convention. Text in the SVG is compensated for reflection. Native SVG export is recorded for the fixtures; preview geometry is not a pixel-parity claim. `editNative(files, rootName, edits, intended, expectedNC)` performs explicit UUID-addressed top-level node replacements, rejects stale source nodes and verifies the resulting pin partitions. It returns new file strings; no automatic rerouting or file mutation. `moveField` provides a fine-grid field edit; `translateSymbol` shifts the native symbol and its field anchors. Wire endpoint changes are separate explicit edits in the same atomic transaction. The transaction preserves bytes outside replaced nodes, and symbol instance/pin UUIDs. Scope is the supported flat/one-level non-repeated hierarchy and grid-aligned native wire geometry; arbitrary legacy syntax, nested/repeated sheets, stacked physical pins and arbitrary semantic edits are not supported by this verifier. Source ERC and native netlist parity remain independent requirements.

Run the `Schematic authoring` workflow or reproduce its commands. The standalone sensor fixture exercises the compiled catalog and mirrored connector, and existing scene lint/zoom/nearest consume the emitted native schematic. Findings are evidence for visual refinement, not automatically waived. The Uno hierarchy and sensor fixture pass native KiCad load, ERC and netlist parity; see [historical native acceptance](https://github.com/Sovichea/kicad-scene/blob/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/README.md).

## Limits

- The layer does not place, route or optimize a design automatically. The agent owns topology, placement and every wire coordinate.
- The supported hierarchy is one level of non-repeated sheets. Arbitrary nested or repeated sheets and arbitrary topology-changing edits are outside the native-edit contract.
- Page-layout defaults cover A4, A3 and A2. Custom `.kicad_wks` support covers setup margins, rectangle, line, `tbtext` position, repeat, incrx and incry. Bitmap, polygon, image and full text styling are recorded as unsupported, not rendered.
- The schematic serializer targets KiCad 10 native files. It does not claim pixel parity with eeschema plots.
- Validation covers the declared page frame, title-block reservation, physical pin partitions, intentional no-connects, sheet-pin orientation and embedded definitions. It is not a general KiCad DRC or ERC replacement.

## SVG-first PCB composition (Task D increment)

`pcb.mjs` exposes `Board` and `boardToScene`: verified catalog footprint placement, numbered pad coverage, cardinal rotation, explicit tracks/vias/regions and a `pcb-geometry/1` to `kicad-scene/2` adapter. Roundrect/oval copper pad envelopes are conservative. Single circular
courtyards retain a circular envelope, and mixed supported courtyard
primitives use conservative bounding boxes. Plated and non-plated oval
drills preserve both axis dimensions and board rotation in drill_slot.
The scalar drill_mm is the smaller dimension. Offset drills and other
unsupported geometry fail explicitly. Slot export requires the original
native footprint. The independent geometry audit is required. No automatic routing or native PCB export is provided.
