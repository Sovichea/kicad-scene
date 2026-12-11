---
name: kicad-library
description: Create, inspect and validate KiCad symbols, footprints and project libraries; use for pin maps, package land patterns, pad numbering, paste, mask, courtyard and 3D fit.
---

# kicad-library

## Workflow

Use actual host subagents whenever possible for independent exact part,
symbol, footprint and pair searches, manufacturer pin/package research,
custom library objects and independent validation. Assign disjoint objects or
read-only scopes; the lead confirms exact catalog matches and integrates
verified definitions. See
[parallel engineering execution](../../docs/AGENT-PARALLEL.md).

Reuse before create: use `kicad-scene catalog library search`, `symbol`, `footprint` and `pair` against the pinned catalog (see `.kicad-scene/CATALOGS.md`) for the exact device, package and pin map first. Use the stock library object when it matches the datasheet; do not redraw a generic block or look-alike footprint. Inspect raw KiCad libraries only after catalog search cannot resolve the required part, or to inspect a specific unsupported native feature. Create a project-local symbol only when no suitable stock symbol exists, and then keep the KiCad 100 mil pin grid, preserve every datasheet pin name and number, set electrical types, and show pin names/numbers unless a documented convention justifies hiding them. Create a custom footprint only when no suitable stock land pattern exists; author footprint geometry in millimetres from the manufacturer drawing and verify pad numbering against the symbol. Use exact manufacturer part/package drawing and assembler requirements. Create native symbols/footprints, verify pin-pad parity and actual dimensions, then run library lint and native project verification. Inspect 3D orientation and assembly geometry when relevant.

Start with [kicad-scene](../kicad-scene/SKILL.md) and the relevant installed guide. Existing native files are the authority for imported projects; authored intent and exact catalog definitions are authoritative during new design. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run applicable standalone ERC/DRC/parity, including physical connectivity. Native KiCad is optional independent validation; record unavailable or not-run checks separately. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

For custom MCU, SoC and other multiplexed-pin symbols, follow the
[functional pin naming rules](references/library/symbol-pins.md) and
[symbol typography rules](references/library/symbol-geometry.md).
Assigned peripheral functions must be readable on the actual symbol
alongside canonical pin identity and physical number; do not invent
pin-mux assignments. Check every unit before accepting the symbol. For custom rectangular symbols,
require at least one full 100 mil pin-grid interval from each corner to the
nearest pin root along the edge, and enlarge the body further for actual
adjacent-side, opposing and neighboring pin-text clearance.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### library

- [courtyard fab](references/library/courtyard-fab.md)
- [land pattern](references/library/land-pattern.md)
- [library provenance](references/library/library-provenance.md)
- [multi unit](references/library/multi-unit.md)
- [pad numbering](references/library/pad-numbering.md)
- [paste mask](references/library/paste-mask.md)
- [symbol geometry](references/library/symbol-geometry.md)
- [symbol pins](references/library/symbol-pins.md)

## Static library catalog (agent-native development branch)

Discover `kicad-scene library --help`. Where supported, compile a local catalog from explicit symbol and footprint roots with `library build` and validate it with `library verify`. Use installed stock libraries or a validated catalog, not guessed component definitions. The data contract is `kicad-scene-library/1` with manifest-relative paths: retrieve the manifest, the relevant symbols/footprints category index, then the selected library index, shortlist exact identities, and fetch only the necessary object records. Use source revision/hash and catalog ID in design provenance. An absent manifest or failed hash/count check blocks catalog use. Do not fetch the whole collection into agent context. A declared footprint association is not pin-pad compatibility: inspect the actual pin and pad records against the device datasheet. Check multi-unit/style geometry, inheritance and native source; the authoring object format is not the old review snapshot. Use the published pinned catalog or a verified local one. Discover actual supported commands and catalog access; no dynamic search service is required. Public distribution requires separate explicit approval and licensing review.

## Catalog-backed symbol preview

Prefer the lightweight catalog renderer for inspecting selected symbol units before schematic placement. For custom symbols, use actual structured pin/body geometry with a supported renderer before embedding; do not hand-draw an independent SVG. Reuse the verified definition for native serialization. Reserve native render checks for the composed candidate; use native inspection sooner only when the preview cannot faithfully represent the feature.

If `packages/renderer/dist/index.js` is available, render individual compiled `kicad-scene-library-object/1` records with `renderLibraryObject`. Retrieve only selected or visible components; do not bulk render the catalog. Select symbol unit/body style and footprint layers explicitly as needed. Review warnings and remember text, complex padstack, zone and other native plotting details may be approximate or unsupported. SVG is a derived preview, not source geometry, parity or manufacturing verification. The core compiler and existing read-only CLI need no Node or browser runtime.
