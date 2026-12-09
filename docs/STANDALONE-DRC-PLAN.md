# Standalone PCB verification plan

Status: standalone DRC, thermal/priority zone filling, serialization, freshness,
manufacturer precedence, shared authoring constraints, complete native footprint
and symbol export, historically promoted bounded routing (now experimental) and the authored independent
workflow are implemented. The earlier StickHub short and complex-hierarchy
clearance discrepancies were resolved as geometry bugs. Remaining work is
limited to explicitly documented advanced fabrication and general autorouting
scope. A checked item means the behavior is implemented
and tested, not merely planned.

## Baseline

- Repository: `Sovichea/kicad-scene`
- Integration base: latest `main` after PR #3 (`4dfbd0b`)
- Feature branch: `feat/standalone-drc`
- Python: 3.12.10
- KiCad / `kicad-cli`: 10.0.8
- Existing regression suite before changes: 217 passed, 12 subtests
- Existing standalone ERC: `scene-erc-v2`, exact native connectivity on the
  three generated demos

## Milestone 1: standalone netlist, parity and physical copper

- [x] Stable JSON schematic netlist with physical pins, aliases, scope,
  footprint assignment and excluded/DNP state
- [x] Canonical PCB model for KiCad `.kicad_pcb` and `pcb-geometry/1`
- [x] Layer-aware copper objects: pads, tracks, arcs, vias, zones, net ties
- [x] Physical copper contact graph using exact shape distance, not bounding
  boxes alone
- [x] Opens and shorts reported separately from logical net assignments
- [x] Schematic-to-PCB parity using normalized physical pin partitions
- [x] Deterministic CLI output and exit codes
- [x] Defect injection for removed copper, shorts, opens and parity errors

## Milestone 2: manufacturer-aware DRC

- [x] Versioned manufacturer profile schema
- [x] Deterministic JLCPCB import workflow for the supplied dataset
- [x] Built-in conservative JLCPCB profiles with provenance
- [x] Stackup compatibility validation
- [x] Unified project and manufacturer constraint resolver
- [x] Rule provenance on every finding
- [x] Track, clearance, via, drill, annular-ring, hole-spacing and edge rules
- [x] Threshold tests below, at and above each supported limit
- [x] Native DRC differential tool and documented policy differences

## Milestone 3: zone filling and serialization

- [x] Fill existing zone outlines for the documented rigid-PCB scope
- [x] Board/cutout clipping, keepouts and foreign-net clearance
- [x] Thermal and direct connections, pad and zone overrides and disconnected pads
- [x] Thermal gap, spoke width and four-spoke geometry with obstacle checks
- [x] Island removal policies: always, never and area threshold
- [x] Zone priority ordering with deterministic equal-priority handling
- [x] Minimum copper width with connectivity preservation
- [x] Stored-fill provenance and stale/incomplete reporting
- [x] Fingerprint evidence for generated fills
- [x] Native `.kicad_pcb` and internal `pcb-geometry/1` serialization
- [x] Native fill comparison on representative fixtures and external boards
- [x] Fill verification for validity, containment, clearance, keepouts, priority
  and connections

## Milestone 4: production workflow

- [x] Manufacturer-specific precedence and policy coverage inventory
- [x] Board, profile and stackup compatibility checks
- [x] Fabrication findings remain visible when project severity is ignored
- [x] Shared constraint bundle for authoring and routing
- [x] Candidate evaluation with measured values and provenance
- [x] JavaScript authoring track, via and placement gates
- [x] Routing experiment constraint adapter
- [x] Native DRC differential matrix across supported families
- [x] External KiCad corpus with recorded discrepancies
- [x] Complete independent buck workflow with native acceptance
- [x] Complete footprint and symbol preservation during native export
- [x] Routed compact-radio acceptance with through-hole and thermal via rules
- [x] Pad rotation, drill-offset and custom-anchor geometry correction
- [x] Stale constraint-bundle fingerprint detection
- [x] Phase timing and peak-memory measurement

## Milestone 5: production routing consolidation

- [x] Promote bounded transactions and board orchestration to `src/kicad_scene/routing/`
- [x] Separate design policy from the routing engine
- [x] Integrate the authoritative constraint bundle and stale fingerprints
- [x] Package the C++ kernel with source-build and Python fallback paths
- [x] Add `route` CLI, audit mode and direct Python API
- [x] Require authoritative DRC candidate acceptance
- [x] Promote routing regression tests into the ordinary suite
- [x] Move Uno-compatible and sensor-filter demos to `demo/`
- [x] Enforce production dependency boundaries
- [x] Validate installed routing outside the repository checkout

## Deferred or explicit unsupported scope

- Arbitrary HDI, blind/buried and laser via approval
- Backdrilling, castellations, edge plating, press-fit and panelization
- Complex flex coverlay/stiffener geometry and bend-radius rules
- Full KiCad custom-rule expression language
- Fabrication approval or a guarantee of manufacturer acceptance

## Checkpoint log

| commit | checkpoint | result |
| --- | --- | --- |
| `3a67972` | record plan and baseline | baseline suite and ERC acceptance captured |
| `0882522` | standalone schematic netlist | netlist command and regressions |
| `762cdea` | canonical PCB geometry and connectivity | physical opens and shorts on internal and native boards |
| `ce1e588` | schematic-to-PCB parity | clean parity on BRD4270B, buck and radio |
| `8416ddc` | manufacturer profiles and constraint resolver | built-in JLCPCB profiles and deterministic archive import |
| `9fe7caf` | standalone DRC | supported rule checks, coverage policy and CLI |
| `73066ea` | direct-connect zone fill | stored fill IoU 0.974 to 0.997; refilled BRD clean |
| `7f71a1f` | thermal and serialized zone fill | thermal, priority, width, islands, evidence and native output |
| `cb03bc1` | manufacturer precedence and compatibility | coverage inventory and board stackup checks |
| `024547a` | shared authoring constraints | bundle and candidate evaluation |
| `983b71d` | authoring and routing gates | JavaScript and experiment integration |
| `df91484` | geometry and copper-text alignment | oval pads, local clearance and native parity fixes |
| `b07db45` | native PCB export | internal board to editable KiCad project |
| `f255ef0` | zone fill regression coverage | thermal, priority, width, serialization and freshness |
| `69d194d` | expanded validation | native matrix, external corpus and independent workflow |
| `8713f6a` | geometry and connectivity correction | pad angles, drill offsets, zone width connectivity and stale constraints |
| `d8244a6` | complete native artifacts | full footprints, project symbols, authored workflow and native gates |
| `fdf9dfe` | targeted performance index | hole-to-copper STRtree and zone connectivity reuse |
| `ebca6d6` | release documentation | routed radio, native export and benchmark evidence |
| `662b064` | strict acceptance policy | native report validation and explicit geometry uncertainty |
| `65b0339` | production routing extraction | routing package, kernel packaging, CLI and regression tests |
| `ae017e8` | demo promotion | Uno-compatible and sensor-filter canonical demos with wrappers |
| `efc08ab` | routing CI | cross-platform kernel, transaction and installed-package checks |
| `31b50a7` | routing documentation | installation, intent, API, limitations and promotion policy |
| `3f431f7` | routing safety | reject output and report paths that alias inputs |

## Measured acceptance

- Full suite: 323 passed, 12 subtests.
- BRD4270B project DRC: clean, 212 pads, 463 tracks, 80 vias, 0 opens,
  0 shorts.
- BRD4270B with built-in JLCPCB 4-layer profile: clean.
- Buck converter with built-in JLCPCB profile: clean.
- Routed compact radio: 219 pads, 331 tracks, 113 vias, 0 opens, 0 shorts,
  clean manufacturer-aware DRC, zone fill clean, parity clean.
- Placement compact radio: 47 opens and 4 hole-size findings, retained only as
  a placement artifact.
- DRC threshold and defect injection: 28 of 28 cases as expected.
- Native DRC matrix: 15 of 15 cases agree on normalized family.
- Zone fill: generated fill matches stored native fill at IoU 0.9998 to 0.9999;
  refilled BRD4270B DRC is clean. Minimum-width and island splits are checked
  against the full same-net copper network.
- Native serialization: BRD4270B loads with 0 unconnected items and one
  advisory copper-sliver warning.
- Manufacturer archive: 115 profiles, 49 stackups, 16 rule families, 3553 rule
  records, 1678 supported conditions, 0 unsupported conditions. The archive
  contains no assertion records; a future assertion would be reported as an
  unsupported constraint rather than counted as evaluated.
- Complete authored buck workflow: native ERC 0 violations, native DRC 0
  unconnected and only advisory silk warnings, final parity and DRC clean.
- Native export: complete footprints and project-local symbol libraries;
  original footprint identities preserved; no pad-only fallback for authored
  boards.
- External corpus: microwave, ecc83, pic_programmer and complex_hierarchy are
  standalone-clean. StickHub reports two exact 0.14951 mm measurements and 169
  bounded near misses; strict verification is incomplete and native KiCad
  suppresses them through its maximum-error setting.
- Parity: 61 components and 69 nets on BRD4270B, 14 and 8 on buck, 56 and 65
  on routed compact radio, all clean.
- Production routing: 154/154 compact-radio links, 0 opens, 0 shorts, 330
  tracks, 113 vias, 648.9 mm path length, clean authoritative DRC and complete
  zone fill.
- Routing performance: 537.8 s versus 827.7 s for the historical experiment on
  the same input and budget.
- Kernel packaging: native C++ and Python fallback both validated; wheel
  installed outside the checkout with no `pcbnew` import.
