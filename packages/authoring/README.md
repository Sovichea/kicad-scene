# Native schematic authoring primitives

A dependency-light authoring layer outside the read-only scene engine. The agent supplies topology and functional intent; the layer handles library pin geometry, coordinate transforms, deterministic local drawing assistance, validation, native serialization and previews. See the complete working example in demo/uno-compatible/compose.mjs.

| Operation | Purpose |
|---|---|
| placeSymbol | Place and rotate a real library symbol at an explicit grid coordinate; options support mirror x/y and body style. |
| pin | Resolve a numbered pin endpoint after rotation. |
| pinGeometry | Return copied endpoint, outward vector, net, length and visibility. |
| placeFacing / connectFacing | Place one unplaced symbol facing an already placed pin; enforce matching nets and facing endpoints. |
| autoFields / readabilityReport / fitBlock / finalizeComposition | Use measured font metrics and primitive envelopes to place text, report conflicts and resize allocated blocks. |
| composeHierarchy (hierarchy.mjs) | Generate the root and distinct child sheets, explicit port mappings, SVGs and verified project files. |
| connect | Specify an orthogonal or 45-degree wire path belonging to an intended net. |
| connectPins | Draw one straight horizontal or vertical wire between two aligned pins of the same intended net. |
| junction | Explicit branch node. |
| powerSymbol | Place a stock power terminal. |
| powerFlag | Place a stock `PWR_FLAG` power-output marker on a named net. |
| label | Add a deliberately scoped label or hierarchical port. |
| noConnect | Mark an intentional open pin. |
| placeField / fieldPair | Explicit readable reference and value positions; placeField accepts 12.5 mil coordinates. |
| block | Name a functional circuit region. |
| note | Add editable non-electrical engineering text, optionally associated with a named block. |
| compositionReport | Report drawn wire lengths, simple pin-to-pin paths and block note coverage; advisory review evidence. |
| svg / native | Render and serialize the same authored geometry. Use `sheet.svg(renderLibraryObject,{crop:"content"})` to check implementation against the independently reviewed actual-catalog SVG plan; serialize and qualify the visually refined candidate. |
| pageLayout | Return the stored A4/A3/A2 frame, content area and title-block reservation. |
| projectFiles | Emit `.kicad_pro`, `sym-lib-table` and exact `libraries/symbols/` files from the serialized embedded definitions. |
| validate | Check terminal coverage, net continuity, grid, crossing geometry and page-layout reservations. |

## Composition contract

For new or substantially rearranged schematic blocks, plan visually before
using these primitives: render actual selected catalog symbol units with
`renderLibraryObject`, assemble and inspect a standalone SVG with real pin
positions at a common scale, and refine the drawing. Then implement that plan
using `Sheet`. The planning SVG is not the electrical source. Use the public
`AUTHORING.md` for the recipe; do not use speculative engine placement calls
as the planning loop.

Electrical coordinates are integer 50 mil grid units. Explicit field coordinates may be multiples of 0.25 grid unit (12.5 mil). Reference and value fields should sit close to the transformed visible body, with a compact aligned pair. Use explicit `placeField` calls when the default pair spacing or anchor is unsuitable. Keep local routes short and recognizable without reducing symbol size or replacing connections with labels. Resolve actual pin endpoints with `pin` and choose `placeSymbol` coordinates/orientations before `connect`; move components rather than accepting avoidable long paths. Prefer direct `connect` for local topology over `pinLabel` for each component. Use `block` for descriptive titles and dashed frames. Use `note` for reproducible native engineering annotations and `compositionReport()` to inspect local spans and block note coverage. Inspect the final native render and reverify connectivity. Do not substitute a title or external README for block notes. Functional block frames and hierarchical sheets are validated against the stored page layout: the 12 mm content frame and the bottom-right title block are reserved before serialization. Electrical endpoints, orthogonal wires and field anchors are also rejected inside the title block. The A4/A3/A2 data comes from the versioned `src/kicad_scene/data/page_layouts.json` contract used by both Python and JavaScript. See the schematic skill's readability reference for visual acceptance criteria.

### Compact local circuits and notes

Use `sheet.connectPins(['R1', 2], ['R2', 1])` after placing the two symbols so their intended endpoints align. The tuples are `[reference, pin, unit?]`; unit defaults to 1. The helper rejects different nets, no-connects, coincident endpoints and unaligned endpoints without inserting a wire. Use explicit `connect` for bends, branches and intentional diagonals. Neither helper moves symbols or optimizes placement.

Use `sheet.block('Reset', 20, 20, 65, 45)` and `sheet.note('SW2 pulls EN low.\nVerify the reset timing.', [23, 38], {block: 'Reset'})` (coordinates are in 50 mil units; note anchors may be quarter-grid). Options: `size` in mm (default 1.27), `anchor` = start/middle/end (default start), optional unique `block` title. The anchor is the center of the first text row. Multiline notes serialize as separate editable KiCad text rows spaced 1.5 times the text size, with the same row positions in the SVG. Without an explicit block title, coverage is inferred only when the estimated note bounds are fully inside a unique frame. Page/title-block bounds are approximate; actual text extents, collisions and useful note content still require visual review.

Call `sheet.compositionReport()` after completing the sheet and validating intended connections. It returns total physical drawn wire length in mm (unique edges), sorted simple unbranched pin-to-pin paths, `longLocalPaths` (paths between two-pin symbol units exceeding four grid intervals / 5.08 mm), `blocks`, `missingBlockNotes` and zero-based `unassignedNotes`, and the structured `readability` audit. Length follows the entire path, not just its longest segment. Paths with a branch, intermediate pin or label/power terminal are not simple paths; review those visually. Missing notes and long paths require G2a review but remain advisory to the API to preserve existing projects and allow justified exceptions. Do not use the report as an electrical or visual acceptance substitute.

## Model-independent composition and hierarchy

Use the [public authoring guide](../../docs/agent-context/AUTHORING.md) for the
new helper contracts and [multi-sheet example](../../examples/schematic-composition/multi-sheet.mjs).
Run `readabilityReport()` before native serialization to catch inward pin exits,
wire/body conflicts, overlapping fields, labels, pin text and block borders.
Report unresolved candidates; do not suppress findings. The installed
`kicad-scene lint` is a separate native-file geometry check. The hierarchy helper
creates one level of distinct child files, with directional sheet pins, matching
child hierarchical labels and real root signal wires. Shared global rails may
stay implicit in the root; their child power connectivity is independently
verified. Inspect the `rootInterconnect` report. It never silently flattens a
multi-function board or substitutes label stubs for failed connections.

## Catalog and native edits

`catalog-node.mjs` opens either an extracted V1 manifest directory (`api/v1`) or a compressed `kicad-scene-library-package/1` directory through `openCatalogSource`. The extracted reader verifies per-file SHA-256. The compressed reader in `compressed-catalog.mjs` verifies the package identity, descriptor hashes and sizes, decompresses only the selected library or shard, resolves inheritance, and bounds its decompressed-library cache. Both expose `symbol(id)`, `footprint(id)`, `object(kind,id)` and `pair(symbolId,footprintId)`; the compressed methods are asynchronous, so composed fixtures use `await`. `pair` reports numbered copper-pad parity, not electrical compatibility. Read the exact selected object; do not infer geometry from names. The manifest must come from a trusted verified build. The browser-compatible classes accept caller-provided read, digest and decompression functions.

`catalog-search.mjs` searches the metadata-only discovery index without loading geometry. It supports exact IDs and names, token, keyword and description matches, package-size ranking, library and kind filters, pin/pad limits, footprint filters and offset pagination. `createSearch(payload).page(query,options)` returns `{total,offset,limit,results}`; `search()` returns only the result array.

`placeSymbol(ref,x,y,angle,unit,{mirror:'x'|'y'|null,style:1})` supports cardinal rotations and pre-rotation reflections in the KiCad convention. Text in the SVG is compensated for reflection. Native SVG export is recorded for the fixtures; preview geometry is not a pixel-parity claim. `editNative(files, rootName, edits, intended, expectedNC)` performs explicit UUID-addressed top-level node replacements, rejects stale source nodes and verifies the resulting pin partitions. It returns new file strings; no automatic rerouting or file mutation. `moveField` provides a fine-grid field edit; `translateSymbol` shifts the native symbol and its field anchors. Wire endpoint changes are separate explicit edits in the same atomic transaction. The transaction preserves bytes outside replaced nodes, and symbol instance/pin UUIDs. Scope is the supported flat/one-level non-repeated hierarchy and grid-aligned native wire geometry; arbitrary legacy syntax, nested/repeated sheets, stacked physical pins and arbitrary semantic edits are not supported by this verifier. Source ERC and native netlist parity remain independent requirements.

Run the `Schematic authoring` workflow or reproduce its commands. The standalone sensor fixture exercises the compiled catalog and mirrored connector, and existing scene lint/zoom/nearest consume the emitted native schematic. Findings are evidence for visual refinement, not automatically waived. The Uno hierarchy and sensor fixture pass native KiCad load, ERC and netlist parity; see [historical native acceptance](https://github.com/Sovichea/kicad-scene/blob/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/README.md).

## Limits

- Deterministic local facing placement, field placement, frame fitting and root-sheet layout are available; a general schematic placer or autorouter is not. The agent owns topology, anchors, branches and engineering choices. Geometry envelopes and font metrics are not exact visual stroke collision tests. Run native-file lint and review actual renders.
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

## Native review and compose reproduction

After SVG planning, use KiCad 10 native plots to inspect and adjust the actual
schematic. Keep the original compose script and deterministic UUID generation.
`captureNativeCorrections(baselineFiles, finalizedFiles, rootName, intended,
expectedNC)` from `native-corrections.mjs` captures exact top-level native node
changes, additions, deletions, order and formatting while referencing unchanged
baseline nodes by hash. Persist its returned JSON alongside the compose source.
On reproduction, run the original composition, then
`replayNativeCorrections(result.files, corrections, intended, expectedNC)`.
The replay fails on a stale baseline, verifies unchanged intended pin
partitions and reproduces exact finalized sheet bytes. It discards stale SVGs
and the composition report; render the reproduced native project anew.
This is a lossless correction layer, not a reverse compiler into individual
`Sheet` calls. Changes to the child-file inventory, unsupported verifier
geometry or electrical intent require updating the underlying composition first.
Use the native `schematic-render` and `schematic-reproduction` CLI evidence
before M2. See docs/SCHEMATIC-REFERENCES.md.
