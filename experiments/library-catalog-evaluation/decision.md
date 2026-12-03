# Library catalog architecture decision

## Decision

Select **V1, the existing expanded catalog**, with **Brotli-compressed distribution packaging**. Do not change the catalog schema in Task B.

The generated catalog keeps exact native definitions and precompiled normalized geometry. It is distributed as a Brotli archive or served by static hosting with per-file Brotli compression. No database, backend, vector index or KiCad runtime is required.

## Measured corpus

| item | value |
| --- | ---: |
| Symbol libraries | 223 |
| Footprint libraries | 155 |
| Symbols | 22,911 |
| Footprints | 15,468 |
| Derived symbols | 12,326 |
| Multi-unit symbols | 1,344 |
| Alternate-style symbols | 43 |
| Input library size | 411,514,564 bytes |
| V1 extracted size | 1,177,082,944 bytes |
| V1 files | 38,761 |
| Build time | 160.3 s |
| Peak build RSS | 195,702,784 bytes |
| Verify time | 24.7 s |
| Build failures | 0 |
| Integrity failures | 0 |

## Variant comparison

| metric | V1 expanded | V2 geometry-deduplicated | V3 native-first |
| --- | ---: | ---: | ---: |
| Uncompressed bytes | 1,177,082,944 | 1,040,857,991 | 621,040,377 |
| Ratio to input | 2.86 | 2.53 | 1.51 |
| gzip stream bytes | 77,016,299 | 69,400,720 | 36,446,987 |
| Brotli stream bytes | 27,695,902 | 27,799,361 | 17,984,294 |
| Brotli ratio to input | 0.067 | 0.068 | 0.044 |
| Duplicate geometry bytes | 0 | 142,270,235 | 556,004,188 removed |
| Build time | 160.3 s | not separately built | not separately built |
| Cold representative symbol | 0.2 to 1.8 ms | 0.4 to 1.0 ms | 154 to 549 ms |
| Warm representative symbol | 0.1 to 0.4 ms | 0.3 to 0.9 ms | near 0 ms cached |
| Browser renderer | existing object contract | small geometry-ref resolver | new native geometry parser required |

V1's tar archive measured 81,566,148 bytes with gzip and 29,978,260 bytes with Brotli. The stream figures above are used for like-for-like variant comparison.

## Why V2 was rejected

V2 content-addresses each geometry subfield. It removes 142.3 MB of duplicate geometry, but adds reference and blob-index overhead, leaving 1.041 GB extracted. Its Brotli size is slightly **worse** than V1 at 27.8 MB. Retrieval is slower because a duplicate component requires additional blob reads. The schema and verifier changes are not justified by the measured result.

## Why V3 was rejected for now

V3 removes 556.0 MB of normalized geometry and is the storage leader at 621 MB extracted and 18.0 MB Brotli. However:

- Cold symbol retrieval parses a packed library and takes 154 to 549 ms; cold 20-component retrieval took about 5.6 s.
- The browser renderer consumes normalized geometry. A browser V3 implementation would need a native symbol and footprint geometry parser, duplicating substantial Python parser logic.
- The existing authoring, renderer and native acceptance consumers would require a schema/retrieval migration with no demonstrated workflow benefit.
- The compressed transfer difference is 9.7 MB compared with V1.

V3 remains a valid future option if a browser-compatible native geometry parser is built and cold retrieval is amortized by a persistent cache. It is not the correct choice for Task B.

## Stabilized V1 contract

- Schema: `kicad-scene-library/1`; object schema `kicad-scene-library-object/1`.
- Identity: original `Library:Name` identity, unchanged.
- Coordinates: symbol local coordinates in millimetres, y up; footprint local coordinates in millimetres, y down. Scene consumers retain their existing coordinate conventions.
- Inheritance: derived symbols retain exact native text, link to `base_scene`, and contain resolved normalized geometry. The verifier checks base links and native hashes.
- Geometry: normalized pins, pads, graphics and properties are precompiled. The renderer consumes these records directly.
- Native fidelity: exact native text, source path and SHA-256 are retained. Unknown native syntax remains in the authoritative text.
- Integrity: manifest and hierarchical indexes carry SHA-256/size descriptors. Every object and native definition is verified.
- Provenance: `sources.json` records every input file path, size and SHA-256.
- Search: a separate compact discovery index contains identity, description, keywords, pin count, declared footprint and object path. It contains no geometry or native definitions.
- Retrieval: fetch manifest, category index, library index and selected object. Cache by catalog ID and descriptor hash. No full-catalog load is required.
- Migration: no schema change in Task B. Existing V1 consumers remain compatible.

## Search result

The discovery index contains 38,379 records and is 12,186,345 bytes uncompressed, 1,164,800 bytes Brotli. Loading takes 0.31 s and peak load memory is 49.3 MB. The ten representative exact, prefix, keyword and filtered queries all returned the expected component. Median query time was 42.0 ms in the Python prototype; the browser can use the same compact records with an inverted or prefix table if measured UI latency requires it.

## Fidelity and integration

- 22,911 symbols checked: zero pin, metadata or native-hash errors; all 12,326 derived symbols resolved.
- 15,468 footprints checked: zero pad, pad-number or native-hash errors; 2,027 custom pads and 431 slotted/oval drills represented.
- 18,160 symbol-footprint associations audited: 17,296 exact numbered-pad parity; 218 missing-pin, 807 extra-pad and 1,184 duplicate-pad-number cases classified; 35 unresolved associations. A match is not an electrical or mechanical qualification.
- Native round trip: four representative symbols produced 11 KiCad SVGs; four representative footprints produced 4 KiCad SVGs with exit code 0.
- Full renderer sweep: 38,379 objects, 0 errors, 25 warning categories, 20.4 s.
- Authoring representative retrieval: `Device:R`, `ATmega328P-P` and `Conn_01x06` resolve and render; `ATmega328P-P` to `DIP-28_W7.62mm` parity is clean.
- Native acceptance remains pass: Uno 54/54 partitions, sensor 3/3, zero ERC violations, zero scene-lint findings.

## Licensing

The installed libraries are the KiCad 10.0.8 official symbols and footprints. Upstream repositories publish them under CC BY-SA 4.0 with the KiCad Libraries Exception. Redistributing the library collection requires retaining the license/attribution documents and the same license; using library data in a design does not by itself force the design under CC BY-SA. The installed distribution did not contain local license files, so the distribution repository must add the upstream license and attribution documents before publishing a catalog. No private or locally modified libraries were included.

## Remaining limitations

- V1 extracted storage is 1.177 GB. Distribution should use the Brotli archive or static per-file compression; local offline use should account for the extracted size.
- The V2 and V3 prototypes are evaluation adapters, not production formats.
- Pin-pad parity remains a diagnostic, not electrical or mechanical validation.
- Renderer warnings remain for zones, some text/arc cases and other preview limitations.
- No complete catalog or generated SVG collection is committed.
- The catalog contract is stable for V1 use, but the distribution repository and public publication remain separate approval steps.

## Distribution packaging selection

Task B+ packages V1 as `kicad-scene-library-package/1`: one independent Brotli
stream per original library, a separate manifest, two library indexes, a
metadata-only search index and a provenance stream. The package preserves the
378 library names and all 38,379 canonical IDs.

Selected settings: **Brotli quality 9, `lgwin=22`, and 4 MB shards only for
libraries above 8 MB uncompressed**. The resulting package is 26,099,246 bytes
in 527 files.

| variant | package bytes | build seconds | largest-library cold retrieval | peak RSS |
| --- | ---: | ---: | ---: | ---: |
| q4, no shards | 30,090,447 | 38.6 | not measured | not measured |
| q6, no shards | 24,968,918 | 42.9 | not measured | not measured |
| q9, no shards | 23,341,390 | 57.7 | 1,628.8 ms | 250.9 MB |
| q11, no shards | 20,248,969 | 909.7 | not measured | not measured |
| q9, 4 MB shards | 26,099,246 | 96.8 | 133.7 ms | 22.6 MB |
| q9, 1 MB shards | 31,873,186 | 115.9 | not measured | not measured |
| q9, 512 KB shards | 36,520,058 | 115.7 | not measured | not measured |
| q9, 256 KB shards | 42,934,833 | 102.4 | not measured | not measured |

Quality 11 saves 3.09 MB over quality 9 but takes 15.7 times longer to package.
Quality 6 is 1.63 MB larger and 25% faster than quality 9, so quality 9 is the
practical rebuild balance. Sharding costs 2.76 MB (11.8%) but reduces the
largest-library read from 1.63 s and 250.9 MB to 134 ms and 22.6 MB. Smaller
shards add 5.8 MB to 19.6 MB with no measured need.

The compressed catalogue is served as static files. Initial browser load needs
only `latest.json`, the manifest and the compressed search index, about 0.92 MB
uncompressed or 0.75 MB over GitHub Pages compression. Selecting a component
downloads only its library or shard. The full report and retrieval tables are in
[`experiments/library-packaging/README.md`](../library-packaging/README.md).

The catalog is deployed at <https://sovichea.github.io/kicad-scene-library/> from
the separate `Sovichea/kicad-scene-library` repository. Release
`v1.0.0-kicad-10.0.8` carries the 25,943,948-byte offline ZIP and its
`SHA256SUMS`. Public Chrome tests, all 38,379 package objects, the full renderer
sweep, the compressed authoring suite and native KiCad sensor acceptance pass.

## Status

Task B selection: **V1 stabilized with compressed distribution**. Task B+ adds
the deterministic `kicad-scene-library-package/1` transport, lazy browser
retrieval, metadata search and a static catalog site. The catalog contract is
ready for the current authoring/rendering consumers and for the separate static
distribution repository. Do not freeze a V2/V3 schema without a measured
workflow that requires it.
