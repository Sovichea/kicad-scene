# Changelog

## Unreleased

### Added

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
- `suggest` probe-validated text correction candidates.
- `verify --native` optional `kicad-cli` ERC/DRC integration with UUID
  association.
- Regression tests and validation fixtures for the above.

### Changed

- Stable finding IDs no longer include the measurement message; movement and
  measurement changes retain the finding identity.
- `diff` reports measurement-aware finding counts and points to `review`.
- Board footprint overhang checks use pads/courtyards instead of text fields.

### Fixed

- Tracks crossing keepouts with endpoints outside are detected.
- Copper inside board cutouts and outside concave outlines is detected.
- Blind/buried via layer applicability is respected.
- Text fields no longer cause false footprint-boundary findings.
