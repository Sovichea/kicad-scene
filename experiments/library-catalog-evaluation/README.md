# Library catalog evaluation

This directory contains the measured Task B evaluation of the installed KiCad
10.0.8 symbol and footprint corpus. The selected architecture is V1, the
existing expanded catalog, distributed with Brotli compression. V2 and V3 are
measured prototypes and are not production schemas.

## Corpus

- 223 packed symbol libraries, 22,911 symbols.
- 155 footprint libraries, 15,468 footprints.
- 411,514,564 input bytes.
- 12,326 derived symbols, 1,344 multi-unit symbols and 43 alternate-style symbols.
- No installed unpacked `.kicad_symdir` corpus was available; the constructed
  unpacked fixture is covered by `tests/test_library_compiler.py`.

## Results

| metric | V1 expanded | V2 geometry dedup | V3 native first |
| --- | ---: | ---: | ---: |
| Extracted bytes | 1,177,082,944 | 1,040,857,991 | 621,040,377 |
| gzip bytes | 77,016,299 | 69,400,720 | 36,446,987 |
| Brotli bytes | 27,695,902 | 27,799,361 | 17,984,294 |
| Build/verify | 160.3 s / 24.7 s | prototype | prototype |
| Peak build RSS | 195.7 MB | not measured | not measured |
| Renderer compatibility | existing | small ref resolver | new native parser |

V1 is 27.7 MB with Brotli and passes all integrity, fidelity, renderer and
native acceptance checks. V2 saves little and is slower. V3 is smaller but
requires a browser native geometry parser and has 154 to 549 ms cold symbol
retrieval, with about 5.6 s for 20 cold components. See [decision.md](decision.md).

## Search

The compact discovery index contains 38,379 records:

- 12,186,345 bytes uncompressed.
- 1,164,800 bytes Brotli.
- 0.31 s load, 49.3 MB peak load memory.
- Ten representative exact, prefix, keyword and filtered queries passed.
- Median query time 42.0 ms in the Python prototype.

## Fidelity

- 22,911 symbols checked, zero pin/metadata/native-hash errors.
- 15,468 footprints checked, zero pad/pad-number/native-hash errors.
- 2,027 custom pads and 431 slotted/oval drills represented.
- 18,160 symbol-footprint associations audited: 17,296 exact, 218 missing-pin,
  807 extra-pad, 1,184 duplicate-pad-number and 35 unresolved cases classified.
- Four symbols and four footprints round-tripped through KiCad 10 SVG export.
- Full renderer sweep: 38,379 objects, 0 errors, 25 warning categories.
- Native acceptance remains pass: Uno 54/54, sensor 3/3, zero ERC, zero scene findings.

## Reproduce

From the repository root on Windows, with KiCad 10 installed:

```powershell
$kicad = "C:/Program Files/KiCad/10.0/share/kicad"
$cli = "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"

python experiments/library-catalog-evaluation/scripts/run_corpus.py `
  --kicad-root $kicad --output outputs/library-v1 `
  --report-dir experiments/library-catalog-evaluation `
  --source-version kicad-10.0.8-installed --kicad-cli $cli --skip-render

python experiments/library-catalog-evaluation/scripts/measure_storage.py `
  --catalog outputs/library-v1 `
  --output experiments/library-catalog-evaluation/storage-breakdown.json

python experiments/library-catalog-evaluation/scripts/measure_compression.py `
  --catalog outputs/library-v1 `
  --output experiments/library-catalog-evaluation/compression.json

python experiments/library-catalog-evaluation/scripts/benchmark_variants.py `
  --catalog outputs/library-v1 `
  --output experiments/library-catalog-evaluation/variant-benchmark.json

python experiments/library-catalog-evaluation/scripts/retrieval_benchmark.py `
  --catalog outputs/library-v1 --kicad-root $kicad `
  --output experiments/library-catalog-evaluation/retrieval.json

python experiments/library-catalog-evaluation/scripts/build_search_index.py `
  --catalog outputs/library-v1 --index outputs/library-search-index.json `
  --output experiments/library-catalog-evaluation/search-report.json

python experiments/library-catalog-evaluation/scripts/verify_fidelity.py `
  --catalog outputs/library-v1 --kicad-cli $cli `
  --output experiments/library-catalog-evaluation/fidelity-report.json

node tools/check_library_rendering.mjs outputs/library-v1 outputs/library-v1-validation/render.json

python experiments/library-catalog-evaluation/scripts/build_reports.py
```

The raw V1 build report is `report.json`. The required deliverables are
`corpus-report.json`, `benchmark.json`, `storage-breakdown.json`,
`search-report.json`, `fidelity-report.json` and `decision.md`.

## Artifact map

```text
experiments/library-catalog-evaluation/
  README.md
  corpus-report.json
  benchmark.json
  storage-breakdown.json
  search-report.json
  fidelity-report.json
  decision.md
  report.json                  raw V1 build/verify measurement
  variant-benchmark.json       raw V1/V2/V3 stream measurement
  retrieval.json               raw retrieval workloads
  compression.json             raw gzip/Brotli archive measurement
  fixtures/
    representative-components.json
    search-queries.json
  scripts/
    run_corpus.py
    measure_storage.py
    measure_compression.py
    benchmark_variants.py
    retrieval_benchmark.py
    build_search_index.py
    verify_fidelity.py
    build_reports.py
```

Generated catalogs, the full search index and generated SVGs remain under
`outputs/` and are not committed.

## Boundaries

- Do not publish the complete catalog or create the separate public repository
  until licensing and distribution approval.
- Do not treat pin-pad parity as electrical or mechanical qualification.
- V1 extracted storage is 1.177 GB; distribution should use the Brotli archive
  or static per-file compression.
- V2/V3 are prototypes. Do not maintain three production implementations.
- No database, vector index, embedding pipeline, PCB routing or unified
  renderer was added.
