# Uno-compatible multi-sheet synthesis proof of concept

Four native KiCad child sheets under a root sheet. The circuit uses actual legacy symbol definitions from the pinned public 2020 forks, including the two ATmega aliases, and selected footprint names discovered in the pinned footprint tree. Only the two MCU footprints are copied and checked for numbered copper pad parity. All other footprints are candidates, not verified land patterns. Source-fixture.json retains the extracted definitions and blob IDs. A narrow selected-symbol projection converts the exercised legacy drawing commands to modern native symbols and the renderer geometry contract; it is not a general legacy migration engine. Reference: Arduino UNO Rev3 schematic (https://docs.arduino.cc/resources/schematics/A000066-schematics.pdf), CC BY-SA; adaptation, not an exact clone. Library upstream CC BY-SA terms apply to copied definitions.

## Topology-first composition

The separate authoring layer in `packages/authoring/` resolves actual symbol pins, places and rotates symbols, places fields, and emits explicitly specified wires, junctions, power symbols, labels, no-connects and hierarchical interfaces. `compose.mjs` describes the layout of the four functional sheets. There is no automatic row packing or label-every-pin fallback in this composition. The generic connector instances hide redundant Pin_N names and display pin numbers through presentation-only embedded definition overrides; original library inputs are unchanged. The old synthesizer is retained as the pin-intent and library fixture baseline; its report is not the revised drawing report.

Run from repository root:

```sh
node experiments/uno-synthesis/verify.mjs --write
node experiments/uno-synthesis/verify.mjs
python -m http.server 8000 --bind 127.0.0.1
```

Open /experiments/uno-synthesis/preview.html for SVG previews, or open uno-compatible.kicad_sch in KiCad 10. The SVGs reuse the repository's library symbol renderer and the same authored positions and wire geometry, not native eeschema plot output. The independent checker reads the serialized native files, reconstructs physical pin partitions through wire segments, scoped labels, power symbols and sheet ports, and compares them with the original intent. It also checks no-connect identities and UUID uniqueness. See composition-report.json. Negative tests remove a wire and a no-connect marker.

Native KiCad loading, ERC, netlist export parity and SVG export pass in KiCad 10.0.8. The generated output includes `uno-compatible.kicad_pro`, `sym-lib-table` and `symbol-cache/` so native ERC resolves the same embedded symbol definitions. The authoring layer reserves the stored A3/A4 page frames and title blocks before serialization, and the scene audit rechecks them with `SCH-PAGE-FRAME` and `SCH-PAGE-TITLE`. Every child drawing and root sheet slot carries an additional two-grid (100 mil) inset. This design retains the original circuit omissions: USB ESD protection, ferrite/ground filtering, reset-enable jumper, test points and USB MCU breakout. Verify USB firmware GPIO assignment, power selection, regulator capacitor requirements, protection, thermal design, mechanical pin order and package suitability before fabrication. No PCB is generated. Do not fabricate this PoC.

The subset of converted symbol libraries and both MCU footprints can be passed to the existing offline compiler using:
```
kicad-scene library build --symbols experiments/uno-synthesis/input/symbols --footprints experiments/uno-synthesis/input/footprints --output outputs/uno-library --source-version legacy-selected
```
The full legacy corpus migration workflow runs independently.

## Optional native acceptance

With a compatible KiCad 10 CLI installed, from repository root run:

```sh
python tools/verify_authoring_native.py --schematic experiments/uno-synthesis/uno-compatible.kicad_sch --intent experiments/uno-synthesis/native-intent.json --output outputs/uno-native-acceptance
```

The checker uses a temporary project copy, native ERC and native XML netlist export. It reports exact physical terminal partition mismatches; it cannot declare success when KiCad is unavailable. It does not replace the structural verifier's intentional no-connect geometry check. The current fixture passes with 0 ERC violations and 54/54 netlist partitions. Native SVG export and scene lint are recorded separately in `experiments/native-schematic-acceptance/`.
