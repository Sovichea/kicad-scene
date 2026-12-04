# Standalone PCB verification plan

Status: milestones 1 and 2 are complete. Milestone 3 implements direct/solid
zone filling with island removal and native-fill comparison; thermal spokes,
zone priority and minimum-thickness erosion remain. A checked item means the
behavior is implemented and tested, not merely planned.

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

## Milestone 3: zone filling

- [x] Fill existing zone outlines for the documented rigid-PCB scope
- [x] Board/cutout clipping, keepouts and foreign-net clearance
- [ ] Thermal and direct connections (direct/solid is implemented; thermal
  spokes are documented as unsupported)
- [x] Island removal policy
- [x] Stored-fill provenance and stale/incomplete reporting
- [x] Native fill comparison on representative fixtures
- [ ] Zone priority ordering and minimum-thickness erosion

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

## Measured acceptance

- Full suite after milestone 3 direct-fill work: 246 passed, 12 subtests.
- BRD4270B project DRC: clean, 212 pads, 463 tracks, 80 vias, 0 opens,
  0 shorts.
- BRD4270B with built-in JLCPCB 4-layer profile: clean.
- Buck converter with built-in JLCPCB profile: clean.
- DRC threshold and defect injection: 28 of 28 cases as expected.
- Native differential: baseline and three numeric defects agree on category.
- Zone fill: generated fill matches stored native fill at IoU 0.974 to 0.997;
  refilled BRD4270B DRC is clean.
- Parity: 61 components and 69 nets on BRD4270B, 14 and 8 on buck, 56 and 65
  on compact radio, all clean.
