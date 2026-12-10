# Development

> Historical evidence: measurements and commands referring to the retired original radio or experiments apply to the [archived revision](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef), not the current demo layouts. Use `kicad-scene generate all demo/<name>` for current demo generation; `tools/build_demo.py` remains the shared builder.

`kicad-scene` turns KiCad schematics, boards, symbols and footprints into
reviewable text geometry and deterministic findings. The implementation brief
for the current cycle is saved at
[DEVELOPMENT-INSTRUCTIONS.md](DEVELOPMENT-INSTRUCTIONS.md). Live
status is in [CHECKPOINT.md](CHECKPOINT.md).

## Developer installation and release

Normal users install from PyPI. Contributors use an editable checkout:

```sh
git clone https://github.com/Sovichea/kicad-scene.git
cd kicad-scene
python -m pip install -e '.[dev]'
python -m pytest -q
python -m build
python -m twine check dist/*
```

The wheel embeds public runtime assets; the source distribution includes the
inputs needed to reproduce that wheel. `tools/smoke_installed.py` must run with
an installed distribution (not an editable install). The release workflow builds
from the sdist, tests outside the checkout and publishes only after validation.
Keep `pyproject.toml` and `src/kicad_scene/version.py` in sync with the release
tag. Configure PyPI Trusted Publishing for `.github/workflows/publish.yml` and
the `pypi` environment before publishing a GitHub release.

## Architecture

| module | responsibility |
| --- | --- |
| `sexpr.py` | dependency-free KiCad s-expression parser |
| `geom.py` | boxes, segments, polygons, distances and intersections |
| `sch.py` | schematic hierarchy, symbols, pins, labels and text |
| `pcb.py` | board outline, footprints, pads, tracks, vias, zones and text |
| `libsym.py` / `libfp.py` | symbol and footprint libraries |
| `project.py` | `.kicad_pro`, schematic-only and board-only resolution |
| `rules.py` / `rules_lib.py` | schematic, board and library lint rules |
| `scene.py` | shared scene model, stable finding identity, semantic fingerprints and versioned snapshots |
| `review.py` | changed-area classification and scoped review |
| `spatial.py` | nearest, distance and available-space queries |
| `probe.py` | read-only hypothetical translation/rotation evaluation |
| `suggestion.py` | probe-validated text correction candidates |
| `connectivity.py` | standalone instance-scoped schematic graph and net resolution |
| `erc.py` | standalone ERC profile, project matrix/severity/exclusion policy |
| `native.py` | optional `kicad-cli` ERC/DRC integration |
| `version.py` | tool and snapshot version identifiers |
| `select.py` | item lookup, zoom and ASCII map selection |
| `report.py` | compact index, findings and Markdown reports |
| `cli.py` | `build`, `lint`, `lib`, `part`, `zoom`, `map`, `nearest`, `distance`, `space`, `tokens`, `diff`, `review`, `probe`, `suggest`, `erc`, `verify` |

## Constraints

- KiCad files are the source of truth; the engine is read-only.
- Runtime supports Python 3.10–3.13 with Shapely, NumPy and SciPy; Node 22 is required for authoring and catalogs. KiCad is optional for core work.
- Standalone schematic ERC is an independent profile for agent workflows;
  native KiCad remains an optional differential oracle and full-parity target,
  not a runtime dependency. Standalone DRC is also available; native validation and rendering require KiCad.
- Geometry is deterministic. Approximations and unsupported objects must be
  identifiable.
- Agent-facing output is compact by default. Full scene JSON is a cache.
- Preserve existing CLI compatibility unless a change is documented.
- No MCP server, daemon, native extension or Rust rewrite during this cycle.

## Baseline (V0)

Measured on the current workstation:

| item | value |
| --- | --- |
| repository revision | `ea5da01` before the baseline docs |
| Python | 3.12.10 |
| KiCad / `kicad-cli` / `pcbnew` | 10.0.8 |
| unit tests | **61 passed** |
| BRD4270B | ERC 0, DRC 0/0, 0 lint findings (1 known overhang info) |
| KiCad demos | 89/89 loaded; 663,753 items; 17,416 findings; 1 parse error |
| Stock symbols | 223/223 loaded; 1,251,569 items; 50,036 findings; 0 errors |
| Stock footprints | 155/155 loaded; 1,121,990 items; 29,954 findings; 0 errors |

The public demo and library corpus form the reproducible baseline.

Representative token surfaces:

| surface | BRD4270B schematic | BRD4270B board |
| --- | ---: | ---: |
| index | 43 | 48 |
| findings | 3 | 51 |
| scene DSL | 21,003 | 22,411 |
| scene JSON | 105,110 | 153,518 |

Reproduce with:

```powershell
python -m pytest -q
python tools/baseline.py
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/validate_project.py `
    --project demo/brd4270b/brd4270b.kicad_pro `
    --output outputs/baseline/validation-demo
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos" --output outputs/baseline/stress-demos
```

## Working rules

1. Complete one phase at a time.
2. Define acceptance fixtures before changing behavior.
3. Reuse `geom`, `scene`, `select`, `rules` and `review`; no parallel engines.
4. Run targeted tests, then the full suite.
5. Record measured results and limitations in `CHECKPOINT.md` /
   `VALIDATION.md`.
6. Commit one focused change per verified checkpoint.

## Stabilization decisions

- Object identity is defined by the scene graph. Parent equality and
  bounding-box containment are not identity; children and unrelated
  overlapping items may still be neighbours. `space --exclude-uid` omits a
  relocated group explicitly.
- Native verification keeps ERC, DRC, unconnected and parity collections
  separate. Each check reports a status plus a `completed` flag. Timeouts and
  unsupported options are failures/unsupported, not empty clean runs.
- `scene.analysis_policy()` is the single strict-mode policy. Queries may run
  with declared approximations; coverage-sensitive commands block. Exit codes
  are 0 clean, 1 findings, 2 execution/configuration, 3 incomplete, 4
  regressions.
- Probe parity is evidence-based. `tools/probe_parity.py --matrix` compares the
  probe with native reloads for every supported transformation. Schematic
  symbol rotation is rejected because native pin-text re-layout does not match
  the rigid transform.
- Suggestions are movement-only. Rules whose defects cannot be changed by
  movement are not in `SUPPORTED_RULES`. Outcomes distinguish validated,
  no-candidate, unsupported, budget-exhausted and incomplete analysis.
- The S6 benchmark separates untraced timing from traced memory. The S7
  decision is to keep the current implementation: the only material changes are
  the correctness-driven extra comparisons in `nearest` and `space`. See
  `BENCHMARK.md`.
- Release checks: MIT license, Windows/Linux CI for Python 3.10–3.13, wheel
  install without KiCad, packaged font metrics and skills, sdist and wheel
  metadata, and PyPI trusted publishing from a versioned GitHub release.



- Project rules are read from `.kicad_pro` with CLI > project > defaults
  precedence. Only the default netclass and supported board constraints are
  mapped; custom netclasses and `.kicad_dru` are reported as unsupported.
- Project resolution is deterministic; multiple unrelated candidates raise an
  explicit ambiguity error.
- Analysis completeness is reported by `scene.analysis()` and `verify`.
- Snapshot schema `kicad-scene/2` records rules, fingerprints, coordinates and
  analysis state; legacy snapshots load with a warning.
- Spatial queries, probe, suggestions and optional native verification are
  implemented. `nearest` preserves zero-distance neighbours; `space` includes
  the target's own pads and standalone silk as obstacles.
- Probe supports footprint translate/rotate, board text translate/rotate,
  schematic text translate/rotate, symbol translate, and field translate/rotate.
  Symbol rotation is explicitly unsupported.
- Suggestion outcomes are explicit; movement-invariant rules are excluded.
- Strict exit codes: 0 clean, 1 violations, 2 execution/configuration,
  3 incomplete analysis, 4 regressions.
- The S6 benchmark times real probe/suggest evaluation. The S7 decision keeps
  the current code; the nearest/space cost is correctness-driven and recorded
  in `BENCHMARK.md`.
- Still approximate/unsupported: open or non-closed outlines fall back to a
  bounding box; curved edges are tessellated; arbitrary custom DRC rules are
  delegated to KiCad; connectivity/zone refill are not modelled.
- No full connectivity solver, routing, automatic schematic generation or
  placement optimization.

## Engineering toolchain

Use `kicad-scene setup` for normal installation; see [toolchain management](TOOLCHAIN.md). The legacy `tools/em_toolchain.py` helper discovers and optionally installs the external tools
used by the engineering skills. It uses the pinned archives in
`tools/em_toolchain.lock.json`, plans project-local installs and manages the
skill manifest. Freerouting is installed by the routing and electronics
profiles; review does not need an external router. The lock pins each supported
platform asset by SHA-256. See [routing setup](ROUTING.md#default-freerouting-backend).
