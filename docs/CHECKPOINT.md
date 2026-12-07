# Checkpoint

> Historical evidence: measurements and commands referring to the retired original radio or experiments apply to the [archived revision](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef), not the current demo layouts. Use `kicad-scene generate all demo/<name>` for current demo generation; `tools/build_demo.py` remains the shared builder.

## Native schematic acceptance

Tested source commit `38964790402c58f394758709627d328092bb3a50` on branch `develop/agent-native-schematic` with KiCad 10.0.8 on Windows 11 x64. Evidence is in [`experiments/native-schematic-acceptance/`](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/README.md) with the structured result in [`report.json`](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/report.json) and input hashes in [`input-hashes.json`](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/input-hashes.json).

- Native loading, ERC, netlist parity and SVG export pass for both the Uno-compatible hierarchy and the passive sensor filter. Uno netlist parity is 54/54; sensor netlist parity is 3/3.
- Both native ERC runs report 0 violations. The earlier Uno run had 282 violations and the earlier sensor run had 7.
- Root cause fixed: right-edge root sheet pins now serialize with angle 0, and the structural verifier rejects wrong sheet-pin orientation. The angle diagnostic is retained.
- `PWR_FLAG` now drives `VIN`, `USBVCC` and the sensor `GND` reference. `SW1` uses the installed `Button_Switch_SMD:SW_Push_1TS009xxxx-xxxx-xxxx_6x6x5mm` footprint.
- The generator emits `.kicad_pro`, `sym-lib-table` and an exact `symbol-cache/`. This clears the `lib_symbol_mismatch` warnings by resolving the authored definitions rather than the installed libraries.
- Scene lint reports 0 findings for both fixtures. The former 20 dangling-wire false positives were hidden power pins excluded from connectivity; the rule now counts them as anchors. The 10 text overlaps and border crossings were fixed in the composition.
- The scene stores the default KiCad A4, A3 and A2 drawing-sheet layouts. Each reserves the 12 mm content frame and the 110 x 34 mm bottom-right title block. `SCH-PAGE-FRAME` and `SCH-PAGE-TITLE` enforce those regions.
- The authoring layer uses the same reservation. The tall headers sheet moved to the root's bottom-left, the block frames were pulled inside the page margin, and the MCU bypass capacitors moved clear of the block title.
- The final Uno layout adds a two-grid (100 mil) inset to every child-sheet drawing and root sheet slot on both axes.
- Custom `.kicad_wks` sheets are converted with `kicad-scene layout FILE --paper A4`; `build` and `lint` accept `--page-layout FILE`.
- The failed run is preserved under `before-fix/` paths plus `report-before-fix.json` and `README-before-fix.md`.
- Verification: full Python suite 213 passed with 12 subtests; authoring suite 10 passed.
- Native schematic acceptance complete.

## Library catalog evaluation (Task B)

**Task B evaluation complete; V1 stabilized.** The installed KiCad 10.0.8 corpus was compiled and measured on Windows 11 x64. Evidence is in [`experiments/library-catalog-evaluation/`](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef/experiments/library-catalog-evaluation/README.md), with the selection in [`decision.md`](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef/experiments/library-catalog-evaluation/decision.md).

- Corpus: 223 packed symbol libraries, 22,911 symbols, 155 footprint libraries and 15,468 footprints. Input size 411,514,564 bytes.
- V1 expanded catalog: 1,177,082,944 bytes, 38,761 files, 160.3 s build, 195,702,784 bytes peak RSS, 24.7 s verify, zero failures and zero integrity errors.
- V2 geometry dedup: 1,040,857,991 bytes, 142,270,235 duplicate geometry bytes removed, but 27,799,361 bytes Brotli versus V1's 27,695,902, and slower retrieval. Rejected.
- V3 native first: 621,040,377 bytes and 17,984,294 bytes Brotli, but requires new browser native geometry parsers and cold symbol retrieval of 154 to 549 ms, with 5.6 s for 20 cold components. Deferred.
- Selected: V1 expanded catalog with Brotli-compressed distribution. No schema change was made.
- Search index: 38,379 records, 12,186,345 bytes uncompressed, 1,164,800 bytes Brotli, 0.31 s load, ten representative queries passed, median query 42.0 ms.
- Fidelity: 22,911 symbols and 15,468 footprints checked with zero pin, pad, metadata or native-hash errors; 12,326 derived symbols resolved; 2,027 custom pads and 431 slotted/oval drills represented; 18,160 symbol-footprint associations audited and classified; four symbols and four footprints round-tripped through KiCad 10 SVG export.
- Integration: full renderer sweep 38,379 objects with 0 errors; representative authoring retrieval and pin-pad parity pass; native acceptance remains Uno 54/54, sensor 3/3, zero ERC and zero scene findings.
- Licensing: KiCad official libraries are CC BY-SA 4.0 with the KiCad Libraries Exception. The installed distribution has no local license files; the separate distribution repository must add the upstream license and attribution documents.
- Next: commit the evaluation, keep the complete catalog out of Git, and wait for distribution and licensing approval before creating the separate public catalog repository.

## Library distribution packaging (Task B+)

**Task B+ complete and deployed.** The stabilized V1 catalog is packaged as
`kicad-scene-library-package/1` with one independent Brotli stream per original
library. Evidence is in
[`experiments/library-packaging/`](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef/experiments/library-packaging/README.md).

- Selected Brotli quality 9 and 4 MB shards for libraries above 8 MB. Package:
  26,099,246 bytes in 527 files; package ID
  `2775124082b4807012d6111788fac5283e4b1179f059afcdbffa5057322c3810`.
- Compression benchmark: q4 30,090,447 bytes, q6 24,968,918, q9 23,341,390,
  q11 20,248,969. Quality 11 takes 909.7 s versus 57.7 s for quality 9.
- Sharding benchmark: no shards 23,341,390 bytes; 4 MB 26,099,246; 1 MB
  31,873,186; 512 KB 36,520,058; 256 KB 42,934,833. Largest-library cold
  retrieval drops from 1,628.8 ms and 250.9 MB to 133.7 ms and 22.6 MB with
  4 MB shards.
- Reader: lazy per-library or per-shard Brotli decompression, package and
  descriptor SHA-256 checks, size limits, safe paths, in-flight deduplication,
  bounded cache and symbol inheritance resolution. Search covers all 38,379
  metadata rows with exact, prefix, token, keyword, description, library, kind,
  pin/pad and footprint filters plus pagination.
- Full source comparison: 22,911 symbols, 15,468 footprints, 378 libraries and
  all 38,379 search rows verified. The Node reader retrieved every packaged
  object in 26.7 s.
- Renderer sweep through the compressed reader: 28,355 symbol unit/style views
  plus 15,468 footprint views, 0 errors, 0 malformed SVGs, 25 warning categories
  (309 occurrences) in 26.1 s.
- Authoring suite passes against extracted and compressed catalogs (10/10 each).
  The five compressed-package sensor outputs are byte-identical to the extracted
  V1 outputs. KiCad 10.0.8 native acceptance passes with 0 ERC violations and
  3/3 net partitions.
- Static browser: <https://sovichea.github.io/kicad-scene-library/>. Initial
  compressed transfer is 746,335 bytes; two component selections reach
  1,078,757 bytes. Desktop and mobile Chrome runs have zero errors and exercise
  search, pagination, SVG preview, copyable IDs and native export.
- Release `v1.0.0-kicad-10.0.8`: offline ZIP 25,943,948 bytes, SHA-256
  `4862c1ba6e13aac22e2f47f016668129ddfb8a272c35f006e818fab84413b7cb`.
  The downloaded ZIP hash matches, all 527 catalog entries verify and the
  extracted package retrieves objects without the 1.177 GB extracted catalog.
- Licensing: CC BY-SA 4.0 with the KiCad Libraries Exception, attribution,
  upstream license text and Brotli decoder notices are included in the
  distribution repository.
- Implementation commit `7754498`; distribution commits `3c74884`,
  `c5e020d` and `2cf3370`.
- Task B+ frozen; subsequent work is tracked below.

## Status

| checkpoint | state | evidence |
| --- | --- | --- |
| S0 baseline | **complete** | 128 tests at `3223263`; BRD4270B ERC/DRC 0/0 |
| S1 spatial correctness | **complete** | `spatial.py`, `tests/test_spatial.py` |
| S2 native results | **complete** | `native.py`, `tests/test_native_results.py` |
| S3 strict analysis | **complete** | `scene.analysis_policy()`, `tests/test_analysis.py` |
| S4 probe parity | **complete** | `tools/probe_parity.py`, 9/9 matrix cases |
| S5 suggestion validation | **complete** | `tools/suggest_validation.py`, 33/33 candidates |
| S6 benchmark | **complete** | `tools/benchmark_queries.py`, `BENCHMARK.md` |
| S7 performance decision | **complete** | no optimization; evidence in `BENCHMARK.md` |
| S8 release preparation | **complete** | `LICENSE`, CI, wheel, docs |

## Current revision

- Base revision: `3223263`.
- Stabilization commits: `148cebf` (spatial identity), `9c3d848` (native
  collections), `2bf0189` (strict analysis), `d3c8772` (board silk),
  `1850170` (probe metadata), `3614f6c` (suggestions), `14d5ab5` (probe
  parity), `d63e585` (benchmark), `1263493` (license and CI), `ed9481d`,
  `15bf997`, `af74f58`, `acc69d4` and `0d1cb97` (release documentation and
  strict-verify follow-up).
- Branch `main`; KiCad 10.0.8; Python 3.12.10; package supports 3.10–3.13.

## Test and validation evidence

| check | result |
| --- | --- |
| full unit suite | **160 passed, 8 subtests passed** |
| BRD4270B internal findings | 2 intentional edge-connector overhang infos |
| BRD4270B native ERC/DRC | **0 / 0**, `native.clean = true` |
| BRD4270B native parity | clean DRC; 260 parity warnings kept separate |
| probe parity matrix | **9 / 9** transformations pass |
| suggestion native validation | **33 / 33** candidates; 9 rules |
| benchmark | lint 0.558 s, nearest 0.023 s, space 4.003 s, probe 0.524 s, suggest 0.040 s (medians; space 3.27–4.00 s across runs) |
| wheel install | clean venv without `pcbnew`; font metrics present |
| CI | Windows/Linux, Python 3.10–3.13 |

## Stabilization work

### S1 spatial

- Identity comes from the scene graph, not equal parents or box containment.
- Zero-distance neighbours remain visible.
- `space` respects the target's own pads and standalone silk; `--exclude-uid`
  removes a relocated group and its descendants.
- `nearest --include-descendants` exposes the target's children.

### S2 native

- Parses ERC violations, DRC violations, unconnected items and schematic
  parity separately.
- Per-check statuses: `clean`, `violations`, `not_run`, `not_applicable`,
  `unsupported`, `failed`, with a `completed` flag.
- Configurable `--native-timeout`; timeouts, malformed JSON and missing
  reports fail explicitly.
- Unsupported `--schematic-parity` falls back to plain DRC.
- `verify --format json` is one JSON document.

### S3 strict

- One `analysis_policy()` drives `build`, `lint`, `lib`, `zoom`, `tokens`,
  `nearest`, `distance`, `space`, `probe`, `suggest` and `verify`.
- Parse errors block all operations; approximations/unsupported rules block
  coverage-sensitive operations.
- Exit codes: 0 clean, 1 findings, 2 execution/configuration, 3 incomplete,
  4 regressions.

### S4 probe

- Footprint/symbol angles and symbol origins are stored and transformed.
- Pin endpoint metadata, text metadata and aggregate boxes match native
  reloads.
- Symbol rotation is rejected because native pin-text re-layout does not match
  the rigid transform.
- Parity compares geometry, metadata, findings, severity, measurements and
  classification.

### S5 suggestions

- Outcomes: `validated`, `no_candidate`, `unsupported_operation`,
  `budget_exhausted`, `incomplete_analysis`.
- `--max-checks` exposes the search budget; JSON includes status and
  candidates.
- Movement-invariant rules removed: `PCB-TEXT-SIZE`, `PCB-SILK-PAD`,
  `FP-TEXT-TEXT`, `FP-TEXT-PAD`.
- All remaining rules validated against native reloads.

### S6/S7 benchmark

- Actual probe/suggest evaluation is timed; timing is untraced and peak memory
  is measured separately.
- Records medians, p95, item/candidate counts, output size and SHA-256 input
  fingerprints.
- S7 decision: no optimization. Lint/zoom/distance/probe are unchanged within
  noise; nearest/space extra time is the cost of the S1 correctness fix.

### S8 release

- MIT `LICENSE`.
- Windows/Linux CI for Python 3.10–3.13.
- Wheel job verifies `font_metrics.json` and `LICENSE`, installs without KiCad
  and runs the CLI.
- README, VALIDATION, BENCHMARK, DEVELOPMENT and CHANGELOG updated.

## Next actionable step

Continue active development on `main`: mature scene rendering, PCB composition and native editing using reproducible public fixtures. Keep electrical and manufacturing acceptance separate from geometric checks.

## Blockers and scope decisions

- No full connectivity solver, routing, zone refill, MCP server, persistent
  session, automatic placement, new visualization or new query command.
- Schematic symbol rotation is explicitly unsupported.
- Native verification needs `kicad-cli`; core commands do not.
- V7 AI-agent trials remain deferred; actual model token usage is not
  available and is not fabricated.
- The package is not published and the repository is not public.

## Schematic authoring checkpoint (Task A)

**Task A complete.** explicit topology-first authoring, catalog retrieval, cardinal rotation and mirror, compact Uno sheets, scoped native edit transactions with UUID preservation, and an unrelated catalog-backed sensor filter fixture.

Supported API: symbol placement, pin lookup, orthogonal wiring, junctions, labels and hierarchical ports, power symbols, `PWR_FLAG`, no-connects, explicit reference/value fields, functional blocks, native and SVG serialization, page-layout validation, project/symbol-cache emission, and scoped native field/symbol edits. The independent structural verifier checks physical net partitions, intentional open pins, sheet-pin orientation and embedded definitions. Native KiCad 10.0.8 acceptance passes: Uno 54/54 partitions and sensor 3/3, with zero ERC violations and zero scene-lint findings. CI compiles the selected library fixture, runs the authoring regression suite, verifies generated Uno files, builds scene reports and uploads SVG previews.

Limitations: no automatic placement or topology optimizer; no arbitrary nested/repeated hierarchy; no general topology-changing edit transaction; no full worksheet rendering engine. Custom worksheet support covers setup margins, rectangle, line, `tbtext` position, repeat, incrx and incry. Bitmap, polygon, image, full text styling and unresolved worksheet tags are recorded as unsupported, not rendered. Page-layout defaults are A4, A3 and A2 only. See packages/authoring/README.md and the two experiments.

## Task C/D: SVG-first greenfield increment

Added scene/2 primitive preview and explicit PCB authoring adapter using the pinned public catalog. The buck-converter fixture shares electrical intent across schematic and PCB. Independent modeled geometry acceptance passed at `e70a319`: seven nets, 36/36 pad links, zero findings, 14 components, 44 physical pad records, 41 tracks, nine added vias and one explicit ground region. The schematic uses the same intent and has 34 connected pins, one NC and zero crossings. Full renderer/native parity, general routing and native PCB generation remain pending. No native project generated. See `experiments/buck-converter/README.md` and `report.json`.

## Mainline integration

The agent-native development work is integrated into `main`. Retain the historical branches. The active tree uses standalone public fixtures and generic geometry contracts. The buck-converter benchmark is the next shared authoring acceptance case; native verification and full production coverage remain separate gates.

## Compact radio redesign and demo promotion

The buck converter is now a canonical demo under `demo/buck-converter/`. The compact radio revision uses a 21.4 × 53 mm outline, two underside headers on a 17.78 mm span, 0201 RF matching and 0402 other passives. Added a bounded branch-routing transaction and opt-in stricter authored-pad geometry checks. Full radio acceptance is pending measured CI; do not treat an incomplete candidate as a validated PCB.
