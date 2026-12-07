# Changelog

## Unreleased

### Added

- Read-only `route --prepare` for supported native PCB/project geometry and portable project-rule context.
- Single-file project review generation via `viewer --export`, with embedded
  board, component, schematic, routing, PDN, 3D and verification artifacts.
- Project-level DC PDN analysis with versioned intent and result schemas,
  actual filled-copper extraction, multilayer via barrels, ground returns,
  convergence and freshness checks, and interactive viewer heatmaps.
- Standalone demo project manifests and `generate.py` entry points with
  `project`, `render`, `pdn`, `preview` and `all` stages for all four demos.
  Generated projects and artifacts stay under each ignored `build/` directory.

- Standalone `scene-erc-v2` schematic connectivity and ERC: buses, aliases,
  hierarchical and repeated sheets, multi-unit and stacked pins, jumper
  semantics, power symbols, no-connects, configurable pin matrix, project
  severities and exclusions.
- Native differential validation, deterministic defect injection and a
  representative KiCad demo corpus with measured connectivity and timing.
- Optional `verify --erc` standalone result, kept separate from native checks.
- Optional engineering toolchain doctor/plan/install/uninstall commands
  with project-local downloads, pinned hashes and portable skill installation.
- Benchmark fixtures and scoring schema for the four agent workflows; actual
  model trials remain deferred.

### Fixed

- Preserve effective project rules and pad mask metadata in independent routing verification.
- Exclude isolated PDN copper from voltage maps and reject disconnected source or load terminals.
- Normalize PDN material defaults for freshness checks, use common per-net
  scales across scenarios, clip heatmaps to actual copper, and serve exact
  float32 mesh samples instead of averaged readouts.
- Keep same-net zone fills within their own outlines and preserve shared-net connectivity during island filtering. Minimum-width operations cannot expand the legal fill region.

- Schematic pin transforms now match KiCad's rotation-then-mirror matrix for
  every orientation, including mirrored rotated symbols.
- Bus group membership merges by member identity across different display
  prefixes, and project-wide aliases are preloaded before hierarchy resolution.
- Embedded symbols referenced through `lib_name` resolve correctly.
- `on_board no` symbols remain in schematic checks but are excluded from
  native netlist parity.

### Changed

- Publish the Uno Rev3e routed preview and add a one-command replay build that
  reconstructs the placement parent, fills the zones and writes the viewer;
  generated KiCad projects remain under ignored `outputs/`.
- Focus the root README on users with viewer and PDN screenshots, move
  developer records under `docs/`, and document the provisional skill coverage.
- Engineering skill installation guidance now uses the toolchain manager, and
  the KiCad library skills require stock symbol/footprint reuse before custom
  objects, visible pin names and numbers on custom ICs, a 100 mil symbol grid,
  and millimetre footprint geometry.
- The lightweight CI job validates skill structure and the review toolchain
  profile without optional solvers.

### Added (earlier cycle)

- Deterministic `.kicad_pro` resolution with explicit ambiguity and missing
  sheet diagnostics.
- Project rule extraction with CLI > project > defaults precedence; unsupported
  custom netclasses and `.kicad_dru` are reported.
- Shape-aware board outline loops, cutouts, concave boundaries, keepouts and
  rotated-text collision checks.
- Analysis completeness and strict exit codes.
- Versioned `kicad-scene/2` snapshots with source fingerprints and rule
  metadata; legacy snapshots load with a warning.
- Semantic item fingerprints and requirement-aware review classification.
- `nearest`, `distance` and `space` spatial queries.
- `probe` read-only hypothetical placement/rotation evaluation.
- `suggest` probe-validated text correction candidates with explicit
  `validated`, `no_candidate`, `unsupported_operation`, `budget_exhausted`
  and `incomplete_analysis` outcomes.
- `verify --native` optional `kicad-cli` ERC/DRC integration with UUID
  association, schematic parity, per-check statuses and configurable timeouts.
- Native reload parity for every supported probe transformation and a
  suggestion validator that applies candidates to temporary KiCad files.
- Regression tests and validation fixtures for the above.
- MIT license, Windows/Linux CI and a clean wheel-install check without KiCad.

### Changed

- Stable finding IDs no longer include the measurement message; movement and
  measurement changes retain the finding identity.
- `diff` reports measurement-aware finding counts and points to `review`.
- Board footprint overhang checks use pads/courtyards instead of text fields.
- `verify --format json` emits a single JSON document.
- The benchmark separates untraced engine timing from traced peak memory and
  includes real probe and suggestion evaluation.

### Fixed

- Tracks crossing keepouts with endpoints outside are detected.
- Copper inside board cutouts and outside concave outlines is detected.
- Blind/buried via layer applicability is respected.
- Text fields no longer cause false footprint-boundary findings.
- Spatial identity comes from the scene graph rather than equal parents or
  bounding-box containment; zero-distance neighbours are preserved.
- Available-space candidates keep clearance from the target's own pads and
  from standalone silk artwork.
- Standalone board silk is classified as silk, so text-over-silk and
  silk-over-pad checks run on board-level graphics.
- Native ERC/DRC parsing keeps violations, unconnected items and parity
  findings separate and distinguishes completed, unsupported and failed
  checks.
- Probe transforms keep footprint/symbol angles and pin endpoint metadata in
  sync with a native reload.
