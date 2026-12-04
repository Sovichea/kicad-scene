# Standalone PCB verification plan

Status: active. This document records the standalone DRC milestone scope and
the implementation checkpoints. It is intentionally a living checklist; a
checked item means the behavior is implemented and tested, not planned.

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

- [ ] Stable JSON schematic netlist with physical pins, aliases, scope,
  footprint assignment and excluded/DNP state
- [ ] Canonical PCB model for KiCad `.kicad_pcb` and `pcb-geometry/1`
- [ ] Layer-aware copper objects: pads, tracks, arcs, vias, zones, net ties
- [ ] Physical copper contact graph using exact shape distance, not bounding
  boxes alone
- [ ] Opens and shorts reported separately from logical net assignments
- [ ] Schematic-to-PCB parity using normalized physical pin partitions
- [ ] Deterministic CLI output and exit codes
- [ ] Defect injection for removed copper, shorts, opens and parity errors

## Milestone 2: manufacturer-aware DRC

- [ ] Versioned manufacturer profile schema
- [ ] Deterministic JLCPCB import workflow for the supplied dataset
- [ ] Built-in conservative JLCPCB profiles with provenance
- [ ] Stackup compatibility validation
- [ ] Unified project and manufacturer constraint resolver
- [ ] Rule provenance on every finding
- [ ] Track, clearance, via, drill, annular-ring, hole-spacing and edge rules
- [ ] Threshold tests below, at and above each supported limit
- [ ] Native DRC differential tool and documented policy differences

## Milestone 3: zone filling

- [ ] Fill existing zone outlines for the documented rigid-PCB scope
- [ ] Board/cutout clipping, keepouts and foreign-net clearance
- [ ] Thermal and direct connections
- [ ] Island removal policy
- [ ] Stored-fill provenance and stale/incomplete reporting
- [ ] Native fill comparison on representative fixtures

## Deferred or explicit unsupported scope

- Arbitrary HDI, blind/buried and laser via approval
- Backdrilling, castellations, edge plating, press-fit and panelization
- Complex flex coverlay/stiffener geometry and bend-radius rules
- Full KiCad custom-rule expression language
- Fabrication approval or a guarantee of manufacturer acceptance

## Checkpoint log

| commit | checkpoint | result |
| --- | --- | --- |
| pending | record plan and baseline | baseline suite and ERC acceptance captured |
