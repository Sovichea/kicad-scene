# Changelog

## Unreleased

### Added

- Optional electromechanical toolchain doctor/plan/install/uninstall commands
  with project-local downloads, pinned hashes and portable skill installation.
- Seven-pattern electromechanical proof of concept: P01, P03, P05, P11, M01,
  M02 and M03, with native KiCad/FreeCAD geometry and compact evidence.
- ngspice PDN and Kelvin-sense evidence, openEMS full-wave reference-plane
  evidence, a blocked differential-transition model, CalculiX beam/contact and boss models,
  exact BRep enclosure interference checks, and PrusaSlicer G-code.
- Deterministic pattern index and compact `em_retrieve.py` queries.
- Benchmark fixtures and scoring schema for the four agent workflows; actual
  model trials remain deferred.

### Changed

- Engineering skill installation guidance now uses the toolchain manager, and
  the KiCad library skills require stock symbol/footprint reuse before custom
  objects, visible pin names and numbers on custom ICs, a 100 mil symbol grid,
  and millimetre footprint geometry.
- The lightweight CI job validates skill structure, pattern metadata, the review
  profile and pattern retrieval without optional solvers.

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
