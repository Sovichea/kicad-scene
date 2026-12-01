# Checkpoint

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
- The CT200h checkout is externally owned and dirty; it is not used as a
  stable benchmark or release fixture.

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

1. Run the full suite and the final evidence commands after the documentation
   commit.
2. Review the release-preparation commit and confirm the working tree is
   clean.
3. Freeze scope. Do **not** publish the package or make the repository public
   without explicit authorization.

## Blockers and scope decisions

- No full connectivity solver, routing, zone refill, MCP server, persistent
  session, automatic placement, new visualization or new query command.
- Schematic symbol rotation is explicitly unsupported.
- Native verification needs `kicad-cli`; core commands do not.
- The CT200h source is external and dirty; measurements are labelled but not
  used as a release baseline.
- V7 AI-agent trials remain deferred; actual model token usage is not
  available and is not fabricated.
- The package is not published and the repository is not public.
