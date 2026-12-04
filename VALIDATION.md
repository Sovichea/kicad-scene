# Validation

This page separates **measured validation** from the design claims. Every check
here is reproducible from the repository; generated artifacts stay under
`outputs/` and are ignored by Git.

## Environment

| item | value |
| --- | --- |
| OS | Windows |
| Python | 3.12.10 (runtime); package supports 3.10 to 3.13; KiCad 10.0.8 bundled Python (oracle) |
| Shapely | 2.2.0 |
| KiCad | 10.0.8 |
| pcbnew | 10.0.8 |

All geometry checks are headless. The only images used during validation are
the SVG exports that provide an independent text-box oracle; the review tool
itself never rasterises a design.

## Standalone ERC v2

`scene-erc-v2` was measured on 2026-12-04 with Python 3.12.10 and KiCad
10.0.8 on Windows. The implementation is in `connectivity.py` and `erc.py`;
the reproducible tools are `tools/validate_erc_demos.py`,
`tools/validate_erc_defects.py` and `tools/validate_erc_corpus.py`. Detailed
scope and policy differences are in [docs/STANDALONE-ERC.md](docs/STANDALONE-ERC.md).

### Generated demos and native differential

Every comparison below has zero missing or extra physical pins and zero
missing or extra normalized pin partitions.

| design | physical pins | nets | findings | native ERC categories | time |
| --- | ---: | ---: | ---: | --- | ---: |
| BRD4270B | 207 | 69 | 0 | none | 262 ms |
| buck converter | 35 | 8 | 0 | none | 52 ms |
| compact radio | 206 | 65 | 0 | none | 248 ms |

The native runs also produced library mismatch warnings for the generated
buck and radio demos; those are out of standalone scope and are excluded from
the electrical comparison.

### Selected KiCad demo corpus

All seven designs below have exact native connectivity agreement. No
conservative corpus filtering was used: each project is resolved from its
`.kicad_pro` top-level schematic.

| demo | sheets | physical pins | nets | standalone findings | native supported categories | time |
| --- | ---: | ---: | ---: | --- | --- | ---: |
| complex_hierarchy | 3 | 165 | 53 | clean | none | 0.13 s |
| ecc83-pp | 1 | 33 | 13 | clean | none | 0.04 s |
| video | 8 | 2033 | 588 | clean | none | 2.94 s |
| kit-dev-coldfire | 3 | 803 | 278 | clean | none | 1.58 s |
| RoyalBlue54L-Feather | 5 | 313 | 95 | 5 power undriven | 5 power undriven | 0.55 s |
| multichannel_mixer | 5 | 280 | 80 | 1 unconnected, 3 power undriven | same | 0.55 s |
| CM5_MINIMA_3 | 8 | 603 | 221 | clean | none | 0.90 s |

Totals: 4230 physical pins, 1328 nets, zero unsupported constructs and zero
connectivity discrepancies. The largest selected design executes in under 3 s;
the demos execute in under 0.4 s each.

### Defect injection

The injection tool creates temporary corruptions only; checked-in demos are
never modified. It covers 27 deterministic cases across three surfaces:
generated demos and focused synthetic schematics.

| result | value |
| --- | ---: |
| cases | 27 |
| standalone detected | 27 |
| standalone false negatives | 0 |
| standalone false positives | 0 |
| native compared | 27 |
| native detected | 19 |

The six native false negatives are documented policy differences: unresolved
label variables, duplicate reference designators, direct bus-to-pin
connections and one no-connect marker connected only through a remote label.
Secondary findings caused by a mutation, such as multiple net names after an
accidental merge, are recorded separately rather than counted as false
positives.

### Unsupported and excluded corpus

The large `vme-wren` demo is not in the selected acceptance corpus. It uses
legacy per-sheet symbol-name aliases and custom library references that the
resolver reports as unsupported, so its result is explicitly incomplete.
This is a scope limit, not a clean result.

## Standalone PCB verification and DRC

The standalone model, physical connectivity, parity and DRC were measured on
2026-12-04 with Python 3.12.10, Shapely 2.2.0 and KiCad 10.0.8 on Windows.
The implementation is in `pcb_model.py`, `pcb_connectivity.py`, `parity.py`,
`constraints.py`, `manufacturer.py` and `drc.py`. Detailed scope and policy
differences are in [docs/STANDALONE-DRC.md](docs/STANDALONE-DRC.md), with
manufacturer data in
[docs/MANUFACTURER-PROFILES.md](docs/MANUFACTURER-PROFILES.md).

### Parity and physical copper

Every comparison below has zero missing pads, missing connections, merged nets
or unsupported constructs.

| design | components | pins | nets | partitions | status |
| --- | ---: | ---: | ---: | --- | --- |
| BRD4270B | 61 | 204 | 69 | exact | clean |
| buck converter | 14 | 35 | 8 | exact | clean |
| compact radio | 56 | 206 | 65 | exact | clean |

Physical connectivity found zero opens and zero shorts on the BRD4270B board,
the buck board and the radio board. The BRD4270B check used the explicit
`demo/brd4270b/kicad-scene.json` pin mapping for connector shell pads; no
engine exception was added.

### DRC and native differential

Project DRC on the BRD4270B demo is clean: 212 pads, 463 tracks, 80 vias,
0 open nets, 0 shorts and 0 findings. The same board is clean with the
built-in conservative JLCPCB four-layer profile. The buck converter is clean
with that profile at 44 pads, 41 tracks and 9 vias. Runtime was about 19 s for
BRD4270B and 1.4 s for the buck converter.

Threshold and defect injection:

| result | value |
| --- | ---: |
| cases | 28 |
| expected detections | 28 |
| false negatives | 0 |
| false positives | 0 |

The tool is `tools/validate_drc_defects.py`. It covers below, at and above the
limit for track width, clearance, via diameter, via drill, via annular ring,
hole size, hole spacing and edge clearance, plus keepout, open and short cases.

Native differential on BRD4270B:

| case | standalone | native KiCad |
| --- | --- | --- |
| baseline | 0 findings | 0 findings |
| narrowed track | `track_width` | `track_width` |
| reduced via drill | `drill_out_of_range` | `drill_out_of_range` |
| reduced via annular ring | `annular_width` | `annular_width` |

The tool is `tools/validate_drc_native.py`. It copies the board and project to
a temporary directory before each mutation.

Zone filling was compared with the stored native fills on BRD4270B. The filler
uses solid same-net connections, subtracts foreign copper, holes, keepouts and
edge clearance, and removes islands without same-net copper.

| layer | stored area mm² | generated area mm² | IoU | islands |
| --- | ---: | ---: | ---: | ---: |
| F.Cu | 4356.0 | 4420.2 | 0.9854 | 1 |
| B.Cu | 4615.0 | 4629.8 | 0.9968 | 1 |
| In1.Cu | 4452.1 | 4528.3 | 0.9832 | 1 |
| In2.Cu | 4360.7 | 4475.1 | 0.9744 | 1 |

`kicad-scene drc demo/brd4270b/brd4270b.kicad_pro --refill-zones` is clean
with 0 findings. Thermal spokes, zone priority and minimum-thickness erosion
are explicit limitations; stored fills remain the default DRC input.

The selected corpus tool runs the routed BRD4270B and buck boards with the
built-in four-layer profile and returns pass with 0 findings. The full suite
after this milestone was 246 passed and 12 subtests.

The full local JLCPCB archive imported with 115 profiles, 49 stackups,
0 structural errors and 0 warnings. The four-layer standard profile parsed
33 conditional rules. Applying that strict profile to BRD4270B produced 226
silkscreen warnings because the archive requires a 0.15 mm silk line and
silk-to-mask clearance; the project and built-in conservative profile do not
add those stricter checks. The archive is not redistributed in this repository.

```powershell
python tools/validate_drc_defects.py --output outputs/drc-defects.json
python tools/validate_drc_native.py demo/brd4270b/brd4270b.kicad_pro `
  --output outputs/drc-native.json
```

## Stabilization cycle (S0–S8)

Baseline revision `3223263`. The cycle fixed correctness gaps found by
inspection, added native round-trip evidence, corrected the benchmark timing
and prepared the package for an experimental release.

| check | result |
| --- | --- |
| baseline unit suite | **128 passed** |
| final unit suite | **160 passed, 8 subtests passed** |
| BRD4270B native ERC/DRC | **0 / 0**, `native.clean = true` |
| BRD4270B native parity | clean DRC, 260 separate parity findings (library-prefix and net-name mismatches in the generated demo) |
| probe parity matrix | **9 / 9 transformations pass** |
| suggestion native validation | **33 / 33 candidates validate**, 9 rules |
| wheel install | clean venv, no `pcbnew`, font metrics packaged |
| CI | Windows and Linux, Python 3.10–3.13 |

### S0 baseline

- Full suite at `3223263`: **128 passed**.
- BRD4270B `sch erc` and `pcb drc` reproduced **0 violations / 0 unconnected**.
- The demo board and suggestion fixture are fingerprinted by the benchmark;
  generated artifacts stay in `outputs/`.
- Inspection confirmed the reported identity, native-collection, strict-mode,
  parity, suggestion and benchmark gaps against the implementation.

### S1 spatial identity

- `_same_object` was replaced by scene-graph parentage. Equal parents and
  bounding-box containment no longer mean “same object”.
- Distinct objects at zero distance are preserved by `nearest`.
- `space` keeps clearance from the target's own pads and standalone silk.
  `--exclude-uid` omits a relocated group and its descendants.
- Regression fixtures cover unrelated objects inside a footprint box,
  zero-distance neighbours, identical coordinates, siblings, descendant
  inclusion and exclusion.

Tests: `tests/test_spatial.py`.

### S2 native result parsing

- ERC violations, DRC violations, unconnected items and schematic parity are
  parsed into separate collections.
- Every check reports `clean`, `violations`, `not_run`, `not_applicable`,
  `unsupported` or `failed`, plus a `completed` flag, return code and the
  collection names found in the report.
- `--native-timeout` bounds each invocation; timeouts, missing reports,
  malformed JSON and unexpected exit codes are failures.
- An unsupported `--schematic-parity` option falls back to plain DRC and marks
  parity `unsupported`.
- `verify --format json` emits one JSON document.

Tests: `tests/test_native.py`, `tests/test_native_results.py`.

### S3 strict analysis and exit codes

- One `scene.analysis_policy()` supplies the status for `build`, `lint`,
  `lib`, `zoom`, `tokens`, `nearest`, `distance`, `space`, `probe`, `suggest`
  and `verify`.
- Parse errors block every operation; declared approximations or unsupported
  rules block coverage-sensitive operations (`build`, `lint`, `verify`,
  `review`, `probe`, `suggest`) but not pure geometry queries.
- Exit codes: 0 clean, 1 findings, 2 execution/configuration, 3 incomplete
  analysis, 4 regressions.

Tests: `tests/test_analysis.py` covers every command that accepts `--strict`.

### S4 probe parity

`tools/probe_parity.py --matrix` applies the same change to a temporary KiCad
file, reloads it, and compares geometry, metadata, findings, severity,
measurements and review classification:

| transformation | result |
| --- | --- |
| PCB footprint translate / rotate | pass |
| PCB footprint text translate / rotate | pass |
| schematic free text translate / rotate | pass |
| schematic symbol translate | pass |
| schematic symbol field translate / rotate | pass |

The matrix found and fixed three probe issues: footprint/symbol angles were
not stored, pin endpoint metadata was not transformed, and the aggregate
footprint box included text fields that the parser excludes. Schematic symbol
rotation is now rejected explicitly because KiCad re-lays out pin text from the
rotated pin direction.

### S5 suggestion validation

`tools/suggest_validation.py` applies every returned candidate to a temporary
native file, reloads and lints it, and checks target resolution, regressions,
finding measurements and classification. All 33 candidates across the board
and schematic fixtures validated. Movement-invariant rules (`PCB-TEXT-SIZE`,
`PCB-SILK-PAD`, `FP-TEXT-TEXT`, `FP-TEXT-PAD`) were removed from the set.

Outcomes are explicit: `validated`, `no_candidate`, `unsupported_operation`,
`budget_exhausted`, `incomplete_analysis`. `--max-checks` exposes the search
budget. JSON output includes the status and every candidate.

### S6 benchmark

`tools/benchmark_queries.py` now times the actual probe and suggestion
evaluation, separates untraced timing from traced peak memory, and records
median, p95, output size, estimated tokens, item/candidate counts and input
fingerprints. See [BENCHMARK.md](BENCHMARK.md).

### S7 performance decision

Baseline versus current, ten repetitions on the same input:

| surface | baseline | current | change |
| --- | ---: | ---: | ---: |
| lint | 0.544 s | 0.535 s | −1.7% |
| zoom | 0.0019 s | 0.0021 s | +10% (0.2 ms) |
| nearest | 0.0071 s | 0.0225 s | +216% |
| distance | 0.000018 s | 0.000018 s | 0% |
| space | 0.870 s | 3.824 s | +339% |
| probe | 0.920 s | 0.885 s | −3.8% |

The nearest/space increase is the cost of the S1 correctness fix: the old
identity rule hid the target's own pads and real zero-distance neighbours. The
review workflow is unchanged within noise. **Decision: no optimization in this
cycle**; a future `dist_poly_poly` limit/early-reject change is deferred until
it has its own parity evidence.

### S8 release preparation

- MIT `LICENSE`; `pyproject.toml` declares the license and license file.
- CI runs the suite on Windows and Linux for Python 3.10–3.13.
- A wheel job builds the package, checks the packaged font metrics and license,
  installs into a clean venv without KiCad, and runs the CLI smoke tests.
- Supported Python: 3.10–3.13. Local runs passed on 3.10, 3.12 and 3.13;
  the CI matrix covers 3.10–3.13 on Windows and Linux.
- The wheel was verified locally with `pcbnew` absent; `font_metrics.json` is
  packaged under `kicad_scene/data/`.



## Review cost and changed-area checks

See the public demo's [token measurements](demo/brd4270b/README.md) and the deterministic query benchmark in [BENCHMARK.md](BENCHMARK.md). Changed-area behavior is covered by `tests/test_review.py`.

## Development cycle V1–V6

The current cycle is tracked in `CHECKPOINT.md`; the saved brief is
`docs/DEVELOPMENT-INSTRUCTIONS.md`.

```powershell
python -m pytest -q
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/validate_project.py `
    --project demo/brd4270b/brd4270b.kicad_pro `
    --output outputs/checkpoint-final/validation-demo
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py `
    --project demo/brd4270b/brd4270b.kicad_pro --matrix
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/suggest_validation.py `
    --input tests/fixtures/suggest/suggest.kicad_pcb
python tools/suggest_validation.py `
    --input tests/fixtures/suggest/suggest.kicad_sch
python tools/benchmark_queries.py
```

| checkpoint | result |
| --- | --- |
| unit suite | **160 passed, 8 subtests passed** |
| project resolution | stem match, explicit sheet, schematic-only, board-only, ambiguity and missing-sheet tests |
| project rules | CLI > netclass/board rules > defaults; unsupported custom netclasses/`.kicad_dru` reported |
| geometry regressions | track crossing keepout, copper in cutout, concave outline, rotated text, incompatible layers, blind via |
| analysis/strict | incomplete scene reported; exit codes 3 and 4 tested |
| snapshot schema | `kicad-scene/2`, source fingerprints, rules, coordinates, legacy warning, schema rejection |
| semantic changes | net, layer, primitive-with-same-box and movement detection |
| spatial queries | analytical nearest/distance fixtures; valid space candidates; no-candidate and determinism tests |
| probe | translation/rotation and child transforms; source unchanged; 9/9 native parity transformations pass; symbol rotation rejected explicitly |
| suggestions | candidates resolve target and add no regressions; deterministic; source unchanged; 33/33 native reloads validate |
| native verification | demo ERC/DRC **0/0**; all collections and statuses covered; timeouts and unsupported parity tested; missing-tool diagnostic |

Deterministic query benchmark, probe-native parity and the S7 decision are
recorded in [BENCHMARK.md](BENCHMARK.md). The benchmark now times real probe
and suggestion evaluation, separates traced memory from untraced timing, and
stores medians, p95, item/candidate counts, output size and input fingerprints.



`V7` AI-agent trials are not available in this environment; the deterministic
query benchmark is recorded in `BENCHMARK.md`. The 30% iteration/context
targets remain unverified rather than being presented as measured results.

## Demo: BRD4270B-inspired radio board

A complete generated design lives in `demo/brd4270b`: EFR32FG25 915 MHz radio,
label-driven schematic, 0402 passives, 4-layer JLCPCB stackup, routed board,
zones and 3D models. The demo README records the scope and deviations.

```powershell
python demo/brd4270b/gen_schematic.py
& "C:/Program Files/KiCad/10.0/bin/python.exe" demo/brd4270b/gen_pcb.py --route --passes 30
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" sch erc --format json -o demo/brd4270b/outputs/erc.json demo/brd4270b/brd4270b.kicad_sch
& "C:/Program Files/KiCad/10.0/bin/kicad-cli.exe" pcb drc --format json -o demo/brd4270b/outputs/drc.json demo/brd4270b/brd4270b.kicad_pcb
```

| check | result |
| --- | --- |
| ERC | **0** violations |
| DRC | **0** violations, **0** unconnected items |
| `kicad-scene lint` schematic | no findings |
| `kicad-scene lint` board | 0 errors/warnings, 2 info (intentional SMA/USB edge-connector overhangs) |
| Schematic ↔ PCB parity | **172** connected pins, no missing or wrong pads |
| 3D models | **61 / 61** present; STEP export resolves every model |
| Board | 80 × 60 mm, 4 layers, 1.6 mm, 61 footprints, 216 pads, 35 nets, 463 tracks, 80 vias, 4 zones |

The board uses a 0.1 mm clearance and a 0.2 mm hole rule (0.2 mm drill,
0.45 mm via). The tool's default PCB clearance is wider, so the demo is
reviewed with:

```powershell
python -m kicad_scene lint demo/brd4270b/brd4270b.kicad_pcb `
    --clearance 0.1 --copper-edge 0.3 --hole-clearance 0.2 `
    --hole-to-hole 0.2 --min-drill 0.2
```

Measured review cost:

| surface | schematic | board |
| --- | ---: | ---: |
| index | 43 | 48 |
| findings | 3 | 102 (2 info) |
| report | 351 | 471 |
| scene DSL | 21,003 | 22,571 |
| scene JSON | 105,582 | 154,747 |

The authoring estimate in `demo/brd4270b/README.md` is ~25–35k tokens for the
schematic and ~30–45k for the board, assuming the generated files stay out of
context and the agent works from `parts.py`, the generators and the tool's
findings/zooms.

## Stress corpus

### KiCad demos

Command:

```powershell
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos" --output outputs/stress-demos-final
```

| metric | result |
| --- | ---: |
| targets | 89 (36 projects, 23 footprint libraries, 28 symbol libraries, 2 loose footprints) |
| loaded without exception | **89 / 89** |
| scene items | 663,320 |
| findings | 14,541 |
| per-file parse errors | 9 before the final parser fixes (see below) |
| slowest project | 379,470 items, 31 s |
| typical project | under 2 s |

The corpus includes legacy 5.x `(module ...)` footprints, nested hierarchies,
huge BGA boards, PCB-only projects and art footprints.

### KiCad stock libraries

Command:

```powershell
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/symbols" `
    --output outputs/stress-stock-final
```

| metric | result |
| --- | ---: |
| targets | 1,591 |
| loaded without exception | **1,591 / 1,591** |
| scene items | 194,473 |
| per-file parse errors | 0 |
| slowest | 2.4 s (1,926-pad Xilinx BGA footprints) |

The stock run is a parser stress test, not a defect count: stock libraries
deliberately leave fields at the symbol origin, use unnumbered mechanical
pads, and include board-only graphics. Those are reported as `info`/`warn`
and are documented as a known noise class.

### Parser fixes found by the stress runs

| issue | example | fix |
| --- | --- | --- |
| Legacy 5.x footprint modules | `(module ...)` | accepted alongside `(footprint ...)` |
| Locked-state token in a position | `(at 10.8 7.1 unlocked)` | tolerant numeric reader |
| PCB-only project | `microwave.kicad_pro` | project loader falls back to the board |
| Missing UUIDs in stock footprints | all pads/text had `uid=""` | deterministic fallback IDs |
| Zones with singular layer | `(layer "B.Cu")` | read both `layer` and `layers` |
| Keepout permissions | `(keepout (tracks allowed) ...)` | only disallowed item types are checked |
| Absolute pad orientation | rotated USB-C pads | pad shape angle is the stored angle |

## Known limitations and noise

- **Standalone ERC has a documented profile.** Scalar schematic connectivity
  and the supported ERC rules are independent of KiCad; full native parity,
  library/footprint checks, PCB copper connectivity and DRC remain out of
  scope. See [docs/STANDALONE-ERC.md](docs/STANDALONE-ERC.md).
- **Schematic symbol rotation is not probed.** KiCad re-lays out pin text from
  the rotated pin direction; the rigid transform is rejected explicitly.
- **Suggestions only move text/fields.** Movement-invariant rules and library
  footprint rules are not in the suggestion set.
- **Space is a bounded exhaustive search.** The measured cost on the demo is in
  `BENCHMARK.md`; the S7 decision keeps the current code.
- **Stable finding IDs rely on item UUIDs.** A moved item keeps its identity,
  but an item whose UUID is regenerated (for example, a fallback ID in a
  malformed file) can appear as resolved plus new rather than moved.
- **Changed-area review compares snapshots.** Rebuild both `scene.json` files
  after an edit; the review does not read the KiCad files directly.
- **No zone fill or return-path analysis.** Keepout permissions are honoured,
  but filled copper is not modelled.
- **Vertical pin names in library symbols** use the same placement rule as
  horizontal pins; a small number can be offset by a few tenths of a
  millimetre. Schematic pin names and numbers are validated against the SVG
  overlap oracle.
- **Stock-library defaults.** Fields stored at `(0, 0)` are autoplaced by the
  KiCad symbol editor. They are reported, but are not necessarily defects in a
  stock library.
- **Board-only art footprints** (logos, fiducials) skip component-specific
  rules.
- **Text below a minimum height** is disabled by default; pass
  `--min-silk-text 0.8` to enable the project rule.
- **Track clearance** includes the track half-width. Track-to-via and
  track-to-pad results on the demo boards are therefore slightly more
  conservative than a centreline comparison.

## Reproduce the full validation

Stable, self-contained commands:

```powershell
python -m pytest -q
python tools/benchmark_queries.py --repeat 10 --output outputs/benchmark
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/probe_parity.py `
    --project demo/brd4270b/brd4270b.kicad_pro --matrix `
    --output outputs/probe-parity.json
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/suggest_validation.py `
    --input tests/fixtures/suggest/suggest.kicad_pcb `
    --output outputs/suggest-validation-pcb.json
python tools/suggest_validation.py `
    --input tests/fixtures/suggest/suggest.kicad_sch `
    --output outputs/suggest-validation-sch.json
python -m build --wheel
```

Public corpus checks:

```powershell
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos" --output outputs/stress-demos-final
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/symbols" --output outputs/stress-stock-final
```

Generated artifacts stay under `outputs/`, which is ignored by Git.
