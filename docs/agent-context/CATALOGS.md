# Catalogs: find first, retrieve second

Use actual host subagents whenever possible to search independent device groups,
manufacturer/reference designs, MPNs and catalog symbol/footprint pairs. Return
exact IDs, revisions and applicability to the lead; retain reference-first
sequencing and do not treat catalog matches as approval.

The two public catalogs are the standard discovery path, not optional source
code examples. Use the installed CLI from the project root. No repository
checkout, KiCad library directory, catalog client installation or catalog
compilation is needed for the default public packages. Node 22 and network
access to the selected public data host are needed for uncached remote data.
The catalog requests do not upload your design.

## Which catalog comes first?

For a new PCB or substantial redesign, start with the **engineering reference
catalog** (section 2), not the component catalog. Look for similar whole boards
by product function, interface and form factor; inspect their outlines and
placement. If none is suitable or retrieval fails, research real comparable
boards on the internet before the initial G0/M1 proposal. Follow the
[reference-first workflow](skills/kicad-schematic/references/architecture/reference-designs.md).
Use component lookup after this architectural research; keep it as the first
lookup method for exact symbols and footprints. For a scoped repair, preserve
the approved design and use applicable prior research instead of restarting.

## 1. Component catalog: exact symbol and footprint data

KiCad 10.0.8 official library, 22,911 symbols and 15,468 footprints in the
pinned package. Browser: <https://sovichea.github.io/kicad-scene-library/>.
Search the metadata index, then retrieve only selected definitions and verify
against the actual datasheet and land pattern.

```sh
kicad-scene catalog status
kicad-scene catalog library search STM32F103 --kind symbol --limit 5
kicad-scene catalog library search 0603 --kind footprint --library Resistor_SMD --limit 5
kicad-scene catalog library symbol Device:R
kicad-scene catalog library footprint Resistor_SMD:R_0603_1608Metric
kicad-scene catalog library pair Device:R Resistor_SMD:R_0603_1608Metric
```

Search returns exact IDs, metadata, declared footprint, pin count and a
locator. Search results and reference patterns support `--limit` and `--offset`.
Symbol and footprint lookup return pin/pad records and metadata; `--full`
adds exact geometry/native definitions (for a symbol, its resolved definition
and inheritance chain). Use `-o outputs/part.json` to save results rather
than dumping full records into the agent context. Output refuses to replace
an existing file. `pair` reports numbered copper-pad parity only; matching
numbers do not establish electrical suitability, correct pad dimensions or
assembly orientation. Record selected IDs, catalog/package IDs and native hashes.

For an authoring script under `source/`, use the same public data interface:

```js
import {openLibraryCatalog, searchLibrary} from '../.kicad-scene/packages/authoring/catalog-access.mjs';
const catalog = await openLibraryCatalog();
const matches = await searchLibrary(catalog, 'STM32F103', {kind:'symbol', limit:5});
const resistor = await catalog.symbol('Device:R'); // {object, definition, chain}
const footprint = await catalog.footprint('Resistor_SMD:R_0603_1608Metric');
const pair = await catalog.pair(resistor.object.id, footprint.id);
```

Pass `resistor.object` and `resistor.definition` to the schematic authoring
API; pass `footprint` to the board authoring API. Use `await` for every lookup.
See [AUTHORING.md](AUTHORING.md) for the exact composition contracts.
Direct `.kicad_sym` or `.kicad_mod` inspection is a fallback only when no
suitable catalog entry exists, a custom component is required, or a specific
native feature must be examined. Do not scan raw KiCad libraries first.
For imported designs, the project's embedded/native definitions remain authoritative.

## 2. Engineering reference catalog: real PCB evidence

`kicad-scene-reference` provides searchable derived evidence from real open
hardware boards. The pinned expanded-2026-12-r2 public package contains 86
boards and 1,096 patterns. It is not a component library or an autorouter.
Use it first for overall board inspiration (product function, outline, anchors,
architecture and layout), then again before committing placement and critical
routing for nontrivial blocks such as BGA decoupling, oscillators, memory buses,
RF interfaces, USB and power conversion. Search by product/family, topology,
package, interface, layer count and via technology. Search results are keyword
candidates, not proof of a match; inspect the selected board and placement data.
If no suitable whole-board reference exists, use available internet research
before proposing a new design; partial catalog patterns remain useful.

```sh
kicad-scene catalog reference search "DDR5 BGA" --limit 5
kicad-scene catalog reference board antmicro-ddr5-testbed
kicad-scene catalog reference patterns antmicro-ddr5-testbed --kind bga_backside_decoupling --limit 3
kicad-scene catalog reference placement antmicro-ddr5-testbed -o outputs/reference-placement.json
kicad-scene catalog reference routing antmicro-ddr5-testbed -o outputs/reference-routing.json
kicad-scene catalog reference metrics antmicro-ddr5-testbed -o outputs/reference-metrics.json
```

Use exact returned board IDs; the above example is a published reference, not
a recommended layout for an arbitrary board. Query actual data, don't invent
results from the demo or from a similar part number. The source contains
observed placements, native pads/nets, tracks/vias/zones, local patterns and
metrics. Retain board/pattern IDs, source revision/license, catalog/package IDs
and applicability in project review notes. Map electrical roles, real target
pin positions and pad geometry; validate side/mirror transforms, stackup,
via technology, mechanical constraints and return paths. Source coordinates,
copper and performance claims do not transfer automatically. Keep target
geometry authoring, routing and independent verification separate.

## 3. Offline or alternate sources

The defaults are version-pinned public package URLs with checked manifest
identities. Only manifests, metadata indexes and requested data shards are
retrieved. Downloaded shards are cached under `outputs/catalog-cache/` and
verified each time they are decoded. A cache is not verification of device
function. Set `KICAD_SCENE_CATALOG_CACHE` to a trusted directory to reuse the
cache across projects. If a cached shard fails integrity checks, remove the
corresponding cache directory and retry, never waive hashes.

For an offline package, give `--source /path/to/catalog` on a lookup or set
`KICAD_SCENE_LIBRARY_CATALOG` and `KICAD_SCENE_REFERENCE_CATALOG` to the
corresponding directories before launching the agent. Local directories may
contain `manifest.json` or `latest.json` (or `catalog/latest.json` in a public
catalog checkout). A library's unpacked compiler output supports exact
lookups; indexed search requires its compressed package. The reference reader
supports compressed and unpacked catalog manifests. Remote sources must be
HTTPS package directories or manifest URLs. Alternate sources can be pinned
with `--package-id` and `--catalog-id`. For JS use `openLibraryCatalog({source,
expectedPackageId, expectedCatalogId})` or `openReferenceCatalog` with the same
options. `catalog status` reports configured sources without network access;
it does not claim availability until a query succeeds.

If the default data host or cache is unavailable, record the query and error.
For reference-board research, try available approved internet search as the
fallback; if that is also unavailable, disclose the gap and mark unsupported
proposals provisional. For exact component definitions, request catalog data
access or an offline package only when needed. Do not ask for the framework's
source repository, silently substitute approximate stock parts, or treat a
failed request as a valid empty search. Existing native projects may still be
inspected with their actual definitions.
