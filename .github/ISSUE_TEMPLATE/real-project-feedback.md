---
name: Real project feedback
about: Record evidence from an actual PCB project using kicad-scene
title: "project: "
labels: feedback
assignees: ""
---

## Design objective

What was the board supposed to do, and what were the hard electrical,
mechanical, manufacturing or schedule constraints?

## Project characteristics

- Board size and outline features:
- Layer count and stackup:
- Board material and thickness:
- Through-hole, SMD, mixed or module-based:
- Zone, keepout or cutout complexity:
- Approximate component and net counts:

## Environment

- kicad-scene version or commit:
- Python version and operating system:
- Shapely version:
- KiCad version, if native validation was used:
- AI agent and model, if applicable:

## Manufacturer profile

- Manufacturer and profile id:
- Dataset source and version:
- Stackup id:
- Compatibility warnings or unknown fields:

## Tasks completed independently

Check each command that was used without KiCad during the design loop.

- [ ] component selection from the catalog
- [ ] schematic creation
- [ ] netlist
- [ ] ERC
- [ ] placement
- [ ] routing
- [ ] zone fill
- [ ] parity
- [ ] physical connectivity
- [ ] DRC
- [ ] native export
- [ ] other:

## Manual interventions

What had to be corrected by hand, and why?

## Missing capabilities

Which operation forced a native KiCad launch, manual geometry edit or external
tool?

## Incorrect or misleading findings

List false positives, false negatives, incomplete coverage or unclear output.
Include the rule id, measured value, expected value and a minimal reproduction
where possible.

## Cost and timing

- Token consumption, if available:
- Agent wall-clock time:
- Standalone command time:
- Native validation time:
- Number of design iterations:

## Native KiCad acceptance

- Schematic ERC:
- PCB DRC:
- Unconnected items:
- Schematic parity:
- Refill required:
- Other native checks:

## Fabrication outcome

- Prototype ordered and received:
- Fabrication defects:
- Assembly defects:
- Functional result:
- Rework required:

## Evidence

Link or attach non-confidential logs, reports, screenshots or measurements.
Do not attach private design files automatically. Redact proprietary data.
