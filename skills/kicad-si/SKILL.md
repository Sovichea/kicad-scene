---
name: kicad-si
description: Analyze signal integrity and interface layout for fast digital, differential pairs, clocks, DDR, USB, Ethernet, PCIe, MIPI, CAN, RS485, SPI and other buses.
---

# kicad-si

## Workflow

Start from edge rate, topology, source/load, allowed reflection/coupling and timing/impedance budget. Derive per-layer impedance and delay, preserve reference continuity and symmetry, and account for transitions, stubs and termination. Review actual routed geometry and model or measure receiver behavior. Load the specific interface guide as well as general SI topics.

Use native KiCad design files as the authority. kicad-scene review commands are read-only by default; explicit netlist, erc, parity, drc, fill and export-native commands provide standalone checks and generated artifacts. Discover installed capabilities and check command help/version. Obtain authorization for system-wide tool changes. For existing projects record baseline, scope edits, preserve unrelated objects and compare new/worsened findings. Run native ERC/DRC/parity as applicable, including unconnected items. For geometry use targeted index, lint, zoom, nearest, distance, space, supported probe/suggest and review rather than loading all scene JSON. Inspect actual native filled copper, connectivity, stackup and rule settings when not represented in scene. Keep observed geometry, calculations, circuit/field simulations and physical measurements distinct.

## Evidence discipline

Treat these reference topics as qualitative engineering practice, not a substitute for an exact component datasheet, interface revision, fabricator process, operating conditions or applicable standard. Record numerical limits with scope, source, units, tolerance and acceptance method. Do not invent limits, claim nonexistent solver/pattern results, or waive rules to clear DRC. Report unresolved requirements as pending. A clean ERC/DRC is not proof of function, SI/PI, EMC, thermal or safety compliance.

## Select relevant references

Read only topics relevant to the task. More than one specialization can apply; coordinate cross-domain requirements through kicad-engineering when installed.

### signal integrity

- [clock distribution](references/signal-integrity/clock-distribution.md)
- [crosstalk](references/signal-integrity/crosstalk.md)
- [differential impedance](references/signal-integrity/differential-impedance.md)
- [differential skew](references/signal-integrity/differential-skew.md)
- [differential via](references/signal-integrity/differential-via.md)
- [edge rate](references/signal-integrity/edge-rate.md)
- [eye and link validation](references/signal-integrity/eye-and-link-validation.md)
- [loss budget](references/signal-integrity/loss-budget.md)
- [return discontinuities](references/signal-integrity/return-discontinuities.md)
- [terminations](references/signal-integrity/terminations.md)
- [time domain tuning](references/signal-integrity/time-domain-tuning.md)
- [transmission lines](references/signal-integrity/transmission-lines.md)

### interfaces

- [can and can fd](references/interfaces/can-and-can-fd.md)
- [ddr](references/interfaces/ddr.md)
- [ethernet](references/interfaces/ethernet.md)
- [gpio](references/interfaces/gpio.md)
- [i2c](references/interfaces/i2c.md)
- [lvds](references/interfaces/lvds.md)
- [mipi](references/interfaces/mipi.md)
- [pcie](references/interfaces/pcie.md)
- [qspi](references/interfaces/qspi.md)
- [rs485 and rs422](references/interfaces/rs485-and-rs422.md)
- [sd and emmc](references/interfaces/sd-and-emmc.md)
- [spi](references/interfaces/spi.md)
- [uart](references/interfaces/uart.md)
- [usb 2](references/interfaces/usb-2.md)
- [usb 3](references/interfaces/usb-3.md)

## Optimizer pair intent

Declare the actual two member nets, endpoint pin identities, series components and branches, including both orientations of reversible connectors. Specify per-layer width and edge-to-edge gap, allowed layers, legal paired via geometry, permitted uncoupled fanout and a justified geometric length mismatch budget. Measure complete paths, not just one locally matched corridor. Compare planar length, layer transitions, parallel target-gap overlap and minimum clearance separately. When blocked, negotiate explicitly permitted neighbor routes or local poses while preserving existing connections. A geometric length match does not establish electrical skew, impedance or signal quality.
