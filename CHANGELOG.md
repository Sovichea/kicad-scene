# Changelog

## 0.2.0

### Distribution

- Self-contained wheel and source distribution with the public authoring runtime, renderer, tool installer, documentation, schemas and examples. New projects and context refresh no longer require a framework checkout. Managed tools use a writable user-level data directory.
- Portable workspace configuration; refresh removes the obsolete absolute checkout reference.

### Added

- Manufacturer-led subsystem reference records, targeted native reference geometry extraction, and mandatory independent schematic composition audit before M2. Detect labelled circuit islands, missing functional context and native geometry defects even when ERC is clean; bind approved native schematic hashes. Preserve manufacturer symbol arrangement and critical PCB geometry unless justified.

- Stage-aware agent context with compact onboarding, Git-tracked workflow and decision history, resumable checkpoints and evidence hashes; local cross-project lessons and version-aware procedure retrieval. Optional OpenViking plugin configuration, explicitly consented capture, versioned framework-resource import and an engineering-experience extraction template.

- Complete post-routing delivery via `generate delivery`: strict native-file checks, qualified DC PDN, native 3D renders and self-contained review HTML, required before M6 readiness.

- Reference-first new-board research before component selection and the initial G0/M1 proposal, with internet fallback, recorded design precedents and managed workspace migration.

- Initialize new PCB workspaces as Git repositories on `main`, with project-specific ignore rules that preserve native design and milestone evidence.

- Deterministic schematic facing-pin placement, measured-font field placement, structured readability diagnostics, fitted block frames and content-cropped previews. Multi-function project guidance now defaults to functional child sheets and a native root via the public hierarchy composer; a catalog-backed four-sheet fixture runs in CI.

- Catalog-first agent workflow: `catalog library` searches and retrieves exact symbols/footprints; `catalog reference` retrieves real-board evidence from a pinned reference package. Shared on-demand reader, project cache, public authoring API, and explicit managed-context refresh.

- Project-local agent reference kit provisioned by `new`, with skills, API contracts, examples and executable authoring modules; `context` provisions existing workspaces without overwriting their design files.

- First-class `init` and `generate` project lifecycle with a versioned manifest,
  native, scene and command builders, stage-specific generation and safe
  managed rebuilds. New projects can be initialized outside the repository.
- PyPI trusted-publishing workflow with release tag and version checks, sdist
  and wheel validation, and packaged skill verification.
- Interactive `setup` tool checklist and `new` / `start` project onboarding commands; ngspice and Freerouting selected by default, optional tools opt-in. Move advanced commands and user guidance to the documentation index.
- Checksum-pinned Linux ngspice source installation, with explicit build prerequisites and offline cache support.

- Pinned Freerouting installation through the engineering toolchain manager, automatic runtime discovery, offline cache verification and managed uninstall.

- Headless Freerouting 2.6 is the default routing backend, with standalone Specctra DSN/SES exchange, protected copper checks and mandatory independent DRC. The bounded router is experimental and requires explicit `--backend bounded`; no automatic fallback. Preparation and audit remain backend-independent.

- Read-only `route --prepare` for supported native PCB/project geometry and portable project-rule context.
- Single-file project review generation via `viewer --export`, with embedded
  board, component, schematic, routing, PDN, 3D and verification artifacts.
- Project-level DC PDN analysis with versioned intent and result schemas,
  actual filled-copper extraction, multilayer via barrels, ground returns,
  convergence and freshness checks, and interactive viewer heatmaps.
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

- Migrate all four demos to the installed project lifecycle without per-demo
  generator wrappers; share strict scene assembly and native image generation.
- Make each demo source self-contained and remove `demo/common`.
- Organize exported project libraries under `libraries/footprints` and
  `libraries/symbols` instead of writing them at the native project root.
- Make project and quick preview the default lifecycle; native KiCad renders
  and the full preview are opt-in with `--full`, and DC PDN with `--pdn`.
  Quick preview and PDN use kicad-scene geometry directly.
- Draw schematic, PCB, placement, routing and PDN in the preview with
  kicad-scene; native images are used only for optional 3D.
- Open schematic pages at a readable content zoom with fit, zoom and pan
  controls. Draw functional block frames dashed and omit the page frame and
  title block from the preview.
- Plan native PCB layer plots from the actual copper stack, including two-layer
  starters.
- Update specialist CI workflows to use the project lifecycle, absolute build
  paths, hierarchical ERC defect cases and optional command-builder evidence.
  A native netlist is recorded only when KiCad CLI is available.
- Highlight detected tools and partially installed capabilities in the setup checklist; display standalone DC PDN analysis as embedded, without external FEM dependencies.
- Group onboarding setup by engineering intent, with shared dependency deduplication, repeatable `--intent` selections, and capability-level dependency status. Keep individual `--tool` selection for advanced use.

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
