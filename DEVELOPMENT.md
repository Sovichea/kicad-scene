# Development

`kicad-scene` turns KiCad schematics, boards, symbols and footprints into
reviewable text geometry and deterministic findings. The implementation brief
for the current cycle is saved at
[docs/DEVELOPMENT-INSTRUCTIONS.md](docs/DEVELOPMENT-INSTRUCTIONS.md). Live
status is in [CHECKPOINT.md](CHECKPOINT.md).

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
| `native.py` | optional `kicad-cli` ERC/DRC integration |
| `version.py` | tool and snapshot version identifiers |
| `select.py` | item lookup, zoom and ASCII map selection |
| `report.py` | compact index, findings and Markdown reports |
| `cli.py` | `build`, `lint`, `lib`, `part`, `zoom`, `map`, `nearest`, `distance`, `space`, `tokens`, `diff`, `review`, `probe`, `suggest`, `verify` |

## Constraints

- KiCad files are the source of truth; the engine is read-only.
- Runtime is dependency-free Python 3.10–3.13; KiCad is optional for core work.
- The engine does not duplicate ERC/DRC; native KiCad remains the authority.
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
| CT200h working tree | 8 documents, 5,103 items, 0 parse errors |
| CT200h geometry | 374/374 visible pins; 352 pads at 0.000 mm; 47 refs at 0.003947 mm |
| CT200h DRC agreement | **6/6** |
| CT200h text overlaps | **3/3**, no extras or misses |
| BRD4270B | ERC 0, DRC 0/0, 0 lint findings (1 known overhang info) |
| KiCad demos | 89/89 loaded; 663,753 items; 17,416 findings; 1 parse error |
| Stock symbols | 223/223 loaded; 1,251,569 items; 50,036 findings; 0 errors |
| Stock footprints | 155/155 loaded; 1,121,990 items; 29,954 findings; 0 errors |

The CT200h source tree has a pre-existing uncommitted PCB change. The baseline
records the working tree as measured; historical `VALIDATION.md` numbers refer
to an earlier design revision. The one demo-corpus parse error is the known
corrupt `RoyalBlue54L-Feather-Connector_FFC-FPC.pretty` fixture.

Representative token surfaces:

| surface | CT200h | BRD4270B schematic | BRD4270B board |
| --- | ---: | ---: | ---: |
| index | 414 | 43 | 48 |
| findings | 8,398 | 3 | 51 |
| scene DSL | 81,189 | 21,003 | 22,411 |
| scene JSON | 493,287 | 105,110 | 153,518 |

Reproduce with:

```powershell
python -m pytest -q
python tools/baseline.py
& "C:/Program Files/KiCad/10.0/bin/python.exe" tools/validate_project.py `
    --project C:/Users/Sovichea/Documents/esp32h2-obd2-ct200h/kicad/ct200h-dongle.kicad_pro `
    --output outputs/baseline/validation-ct200h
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
  install without KiCad, and packaged font metrics.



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

## Electromechanical proof of concept

The electromechanical work stays outside `src/kicad_scene` and keeps the core
runtime dependency-free. The optional tools are discovered and installed by
`tools/em_toolchain.py`; the pattern library lives under
`electromechanical/`.

| component | responsibility |
| --- | --- |
| `tools/em_toolchain.py` | tool discovery, profile planning, pinned local installs, skill install/update/uninstall |
| `tools/em_patterns.py` | pattern metadata validation and compact index |
| `tools/em_retrieve.py` | deterministic retrieval by mechanism, signal, material, process, joint, stage and constraint |
| `tools/em_smoke.py` | RC, CAD solid and cantilever smoke checks |
| `electromechanical/generators/` | shared KiCad schematic/board helpers that reuse stock symbols and footprints |
| `electromechanical/lib/` | dependency-free board geometry extraction and SVG evidence helpers |
| pattern `generate*.py` | native KiCad or FreeCAD geometry generators |
| pattern `evidence*.py` | ngspice, openEMS, CalculiX, assembly and slicer evidence |

Native KiCad files, FreeCAD BRep solids and the actual solver inputs are the
geometry authorities. STEP, STL and G-code are derivatives. Pattern JSON keeps
geometry, assumptions, simulation inputs, numerical evidence and limitations
separate. Large solver caches and field dumps are ignored.

The P03 and P05 full-wave models use PEC metal and a single FR4 loss tangent.
M01 and M02 use a bulk isotropic PETG estimate and do not model printed-layer
orthotropy. M02 lateral loading and insert retention remain pending. M03 does
not claim ingress protection, EMC, drop or thermal certification. The agent
benchmark remains deferred until a pinned model harness and independent grader
are available.
