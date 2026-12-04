# Library distribution packaging (Task B+)

## Result

The stabilized V1 catalog is distributed as **`kicad-scene-library-package/1`**:
one independent Brotli stream per original KiCad library, a package manifest,
two library indexes, one metadata-only search index, and a provenance stream.
The catalog keeps the original 378 library names and all 38,379 canonical
`Library:Name` records.

Selected settings:

| setting | value |
| --- | --- |
| Brotli quality | 9 |
| Brotli window | `lgwin=22` |
| Independent streams | one per library or shard |
| Shard threshold | 8,388,608 uncompressed bytes per library |
| Shard size | 4,194,304 uncompressed bytes |
| Package size | 26,099,246 bytes |
| Package files | 527 |
| Catalog ID | `f057384abc6dd7526a3b84edc27645fd60c4169f3021938c3ffa9619831f4208` |
| Package ID | `2775124082b4807012d6111788fac5283e4b1179f059afcdbffa5057322c3810` |

The package is 26.1 MB versus 23.3 MB without sharding. The 2.76 MB (11.8%)
increase buys a 12x reduction in largest-library cold retrieval and a 91%
reduction in peak memory for that retrieval.

## Why quality 9

Four deterministic full builds were measured on the same corpus with no
sharding. Each build was independently verified against the source catalog.

| quality | package bytes | build seconds | verify seconds |
| ---: | ---: | ---: | ---: |
| 4 | 30,090,447 | 38.6 | 27.0 |
| 6 | 24,968,918 | 42.9 | 1.9 |
| 9 | 23,341,390 | 57.7 | 32.5 |
| 11 | 20,248,969 | 909.7 | 40.0 |

Quality 11 is the smallest but takes 15.7 times longer than quality 9. It saves
3.09 MB. Quality 6 is 1.63 MB larger than quality 9 and takes 25% less time.
Quality 9 is the practical balance for a catalog rebuilt from a KiCad release.

The support artifacts are `package-q4.json`, `package-q6.json`,
`package-q9.json` and `package-q11.json`, with matching build and verify logs.

## Why 4 MB shards

Quality 9 was rebuilt with four shard sizes. Sharding only applies to libraries
whose uncompressed object bytes exceed 8 MB.

| shard size | package bytes | files | largest library cold | peak RSS |
| ---: | ---: | ---: | ---: | ---: |
| none | 23,341,390 | 383 | 1,628.8 ms | 250.9 MB |
| 4 MB | 26,099,246 | 527 | 133.7 ms | 22.6 MB |
| 1 MB | 31,873,186 | 1,051 | not separately measured | not separately measured |
| 512 KB | 36,520,058 | 1,707 | not separately measured | not separately measured |
| 256 KB | 42,934,833 | 2,937 | not separately measured | not separately measured |

The largest library, `MCU_ST_STM32H7`, is 43,290,845 uncompressed bytes. Without
sharding, reading one object decompresses the whole 43.3 MB library. With 4 MB
shards, the selected shard is 4 MB or less.

Additional quality-9 retrieval comparisons:

| workload | no shards | 4 MB shards |
| --- | ---: | ---: |
| complex footprint | 1,216.9 ms / 153.8 MB | 179.9 ms / 23.0 MB |
| complex MCU symbol + footprint | 832.9 ms / 87.9 MB | 464.6 ms / 50.3 MB |
| 20 repeated resistors | 277.7 ms / 45.8 MB | 283.0 ms / 45.8 MB |
| six Uno components | 1,275.5 ms / 118.2 MB | 801.8 ms / 80.7 MB |
| eight distinct components | 1,626.1 ms / 137.9 MB | 985.3 ms / 80.1 MB |

Sharding does not help libraries below 8 MB, which are already cheap to
decompress. It adds a small per-stream overhead, visible in the package-size
increase.

Raw measurements are in `retrieval-q9.json` and
`retrieval-q9-shard4096.json`. The shard benchmark packages are
`package-q9-shard256.json`, `package-q9-shard512.json`,
`package-q9-shard1024.json` and `package-q9-shard4096.json`.

## Package contract

```text
manifest.json
search.json.br
provenance.json.br
symbols/index.json.br
symbols/<Library>.json.br            # libraries at or below 8 MB
symbols/<Library>/000.json.br        # shards of larger libraries
footprints/index.json.br
footprints/<Library>.json.br
footprints/<Library>/000.json.br
```

- `manifest.json` carries the catalog ID, source and compiler versions, counts,
  compression settings, descriptors, and the computed `package_id`.
- Each library stream is a `kicad-scene-library-package-library/1` payload with
  exact `kicad-scene-library-object/1` records.
- Each index stream maps every canonical ID to the exact compressed file that
  contains it.
- The search payload is `kicad-scene-library-package-search/1` with compact
  metadata rows. It contains no geometry and no native definitions.
- Every descriptor carries path, compressed and uncompressed byte counts, and
  SHA-256 values for both forms.
- `package_id` is the SHA-256 of the canonical manifest with `package_id`
  removed. Changing any descriptor or count changes the identity.

The Python builder rejects unsafe output paths, non-canonical source objects,
identity mismatches and unsupported source schemas. The verifier checks package
identity, every descriptor hash and size, every object identity, every native
definition hash, and, when `--original` is supplied, byte-equivalent canonical
object records and exact search metadata compared with the source catalog.

## Catalog reader

`packages/authoring/compressed-catalog.mjs` is the dependency-free browser
reader. It is injected with a byte source, a Brotli decompressor and optionally
a SHA-256 function. It validates:

- package and payload schemas
- package ID and every descriptor hash
- compressed and uncompressed sizes
- descriptor paths (absolute paths, backslashes and `..` are rejected)
- declared payload size limits before decompression
- native-definition hashes
- library, kind and canonical ID identity
- symbol inheritance cycles

It decompresses only the selected library or shard, caches at most eight
decompressed libraries by default, and deduplicates concurrent reads of the same
descriptor. `createHttpSource` adds a checked relative HTTP fetcher. A Node file
source and Brotli adapter are in `compressed-catalog-node.mjs`.

`catalog-search.mjs` scans the metadata rows without loading geometry. It
supports exact IDs, exact and prefix names, token matching, keyword and
description matches, package-size hints, library and kind filters, minimum pin
or pad counts, and footprint name filters.

## Verification evidence

`package-q9-shard4096.identity-verify.log` is the full source comparison:

```text
status: verified
symbols: 22,911
footprints: 15,468
libraries: 378
files: 527
```

The verifier now also compares every one of the 38,379 search rows against the
source library index metadata, including the exact locator.

`renderer-sweep.json` records the full renderer pass through the compressed
reader: 38,379 objects, 28,355 symbol unit/style views and 15,468 footprint
views, 0 errors, 0 malformed SVGs, 0 bounds failures and 25 warning categories
(309 occurrences) in 26.1 s. It checks SVG structure, finite bounds, identity
counts and unsafe markup.

`sensor-authoring-identity.json` records the five generated sensor files from
the compressed package and the extracted V1 catalog. All five are byte-identical.
`sensor-native-compressed.json` records KiCad 10.0.8 loading the
compressed-package schematic with zero ERC violations and 3/3 net partitions.
The existing authoring suite also passes against both catalog forms: 10/10 tests
in each run.

`packages/authoring/compressed-catalog.test.mjs` adds Node tests for lazy reads,
inheritance resolution, search, integrity failures, unsafe paths, size limits,
in-flight deduplication, bounded caching and, when
`KICAD_SCENE_TEST_PACKAGE` is set, retrieval of every packaged object.

## Browser validation

The static site is assembled by:

```powershell
node packages/catalog-browser/build.mjs `
  --package outputs/package-q9-shard4096 `
  --out outputs/catalog-site/public `
  --catalog-version kicad-10.0.8
```

It copies the browser reader, search, renderer, Brotli WASM fallback and license
files, then writes the catalog and `catalog/latest.json`.

Headless Chrome evidence is in `deployment/`:

- `browser-desktop.png` and `browser-mobile.png`
- `network-report.json`
- `browser_test.mjs`

Initial load transfers about 0.92 MB: `latest.json` (418 bytes), manifest
(226,924 bytes) and the compressed search index (694,514 bytes). Selecting the
resistor footprint and then `ATmega328P-P` adds only the two library indexes and
the required shards, reaching 1.26 MB total transfer. The page never downloads
the full 26 MB catalog.

The result list is paginated at 25, 50, 100 or 200 rows per page. The browser
test advances from page 1 to page 2 and verifies `51-100 of 22,911`, then
returns to page 1. Desktop and mobile runs have zero console or page errors.

The test also copies a canonical ID and downloads native files. Footprints
export as `.kicad_mod`; symbols export as `.kicad_sym`. A derived symbol exports
its exact base definition in the same file, so `74xx:7400` includes `74LS00`.
KiCad 10.0.8 exports the two test symbol files with exit code 0 and writes 20 and
2 SVGs respectively (`native-export-validation.json`).

The browser uses `brotli-dec-wasm` 2.3.2 only when native
`DecompressionStream('brotli')` is unavailable. The WASM binary is 208,439
bytes and is vendored with its MIT and Apache-2.0 license files.

## Public deployment

- Site: <https://sovichea.github.io/kicad-scene-library/>
- Catalog entry point:
  <https://sovichea.github.io/kicad-scene-library/catalog/latest.json>
- Release:
  <https://github.com/Sovichea/kicad-scene-library/releases/tag/v1.0.0-kicad-10.0.8>
- Release ZIP: 25,943,948 bytes, SHA-256
  `4862c1ba6e13aac22e2f47f016668129ddfb8a272c35f006e818fab84413b7cb`
- Distribution source: `Sovichea/kicad-scene-library`, branch `main`,
  deployed by `.github/workflows/pages.yml`.

Public Chrome validation is in `deployment-public/`. Initial transfer is 746,335
bytes after GitHub Pages compression: `latest.json` 579 bytes, manifest 62,004
bytes and search index 683,752 bytes. Selecting the resistor footprint and
`ATmega328P-P` reaches 1,078,757 bytes total transfer. Search, pagination,
preview rendering and mobile layout pass with zero console errors.

The release ZIP was downloaded again from the public release, its SHA-256 matched
`SHA256SUMS`, and all 527 entries in the catalog's internal `SHA256SUMS` verified
after extraction. The extracted package opens with
`assets/compressed-catalog-node.js`, returns the expected package and catalog
IDs, and resolves `ATmega328P-P` and `Device:R` without the extracted 1.177 GB
V1 catalog.

## Reproduction

```powershell
python -m kicad_scene library package outputs/library-v1 `
  --output outputs/package-q9-shard4096 `
  --quality 9 --lgwin 22 `
  --shard-bytes 4194304 --shard-min-bytes 8388608 `
  --source-revision source-v1

python -m kicad_scene library package-verify `
  outputs/package-q9-shard4096 --original outputs/library-v1

node experiments/library-packaging/scripts/renderer_sweep.mjs `
  outputs/package-q9-shard4096 `
  experiments/library-packaging/renderer-sweep.json

$env:KICAD_SCENE_TEST_PACKAGE = (Resolve-Path outputs/package-q9-shard4096).Path
node --test packages/authoring/compressed-catalog.test.mjs
```

The full 1.177 GB catalog is generated output and is not committed.

## Licensing

The catalog data is CC BY-SA 4.0 with the KiCad Libraries Exception. The
distribution repository must include `ATTRIBUTION.md`,
`KICAD-LIBRARIES-LICENSE.md` and the third-party decoder notices. The
`kicad-scene` application source remains MIT. Using library data in a design
does not by itself place the design under CC BY-SA.

## Maintenance status

This directory is historical packaging evidence. The selected V1 catalog
architecture remains the production contract, but the release archive, browser
sweep, renderer sweep and retrieval benchmarks are not part of the active
kicad-scene release workflow. Release publication is managed in the separate
`kicad-scene-library` distribution repository. Do not maintain a second release
procedure here.

## Limits

- Brotli quality 11 was measured but rejected on build time.
- Sharding below 1 MB adds substantial package size and file count without a
  measured retrieval need.
- Search ranking is lexical and deterministic, not semantic or fuzzy.
- Browser timings are local static-host measurements, not real-device or
  mobile-network measurements.
- The catalog is a preview and retrieval product. It is not native KiCad visual
  parity, electrical validation or manufacturing approval.
