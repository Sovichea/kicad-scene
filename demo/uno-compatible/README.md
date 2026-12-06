# Uno-inspired multi-sheet controller and PCB candidate

Four native KiCad child sheets under a root sheet. The circuit uses actual legacy symbol definitions from the pinned public 2020 forks, including the two ATmega aliases, and selected footprint names discovered in the pinned footprint tree. Only the two MCU footprints are copied and checked for numbered copper pad parity. All other footprints are candidates, not verified land patterns. Source-fixture.json retains the extracted definitions and blob IDs. A narrow selected-symbol projection converts the exercised legacy drawing commands to modern native symbols and the renderer geometry contract; it is not a general legacy migration engine. Reference: Arduino UNO Rev3 schematic (https://docs.arduino.cc/resources/schematics/A000066-schematics.pdf), CC BY-SA; adaptation, not an exact clone. Library upstream CC BY-SA terms apply to copied definitions.

## Topology-first composition

The separate authoring layer in `packages/authoring/` resolves actual symbol pins, places and rotates symbols, places fields, and emits explicitly specified wires, junctions, power symbols, labels, no-connects and hierarchical interfaces. `source/compose.mjs` describes the layout of the four functional sheets. There is no automatic row packing or label-every-pin fallback in this composition. The generic connector instances hide redundant Pin_N names and display pin numbers through presentation-only embedded definition overrides; original library inputs are unchanged. The old synthesizer is retained as the pin-intent and library fixture baseline; its report is not the revised drawing report.

Run from repository root:

```sh
node demo/uno-compatible/source/generate-schematic.mjs --output outputs/uno-schematic
python -m http.server 8000 --bind 127.0.0.1
```

Open /demo/uno-compatible/preview/preview.html for PNG previews, or open `outputs/uno-schematic/uno-compatible.kicad_pro` in KiCad 10. The PNGs reuse the repository's library symbol renderer and the same authored positions and wire geometry, not native eeschema plot output. The independent checker reads the serialized native files, reconstructs physical pin partitions through wire segments, scoped labels, power symbols and sheet ports, and compares them with the original intent. It also checks no-connect identities and UUID uniqueness. See `outputs/uno-schematic/composition-report.json`. Negative tests remove a wire and a no-connect marker.

Native KiCad loading, ERC, netlist export parity and SVG export pass in KiCad 10.0.8. The generated output includes `uno-compatible.kicad_pro`, `sym-lib-table` and `symbol-cache/` so native ERC resolves the same embedded symbol definitions. The authoring layer reserves the stored A3/A4 page frames and title blocks before serialization, and the scene audit rechecks them with `SCH-PAGE-FRAME` and `SCH-PAGE-TITLE`. Every child drawing and root sheet slot carries an additional two-grid (100 mil) inset. This design retains the original circuit omissions: USB ESD protection, ferrite/ground filtering, reset-enable jumper, test points and USB MCU breakout. Verify USB firmware GPIO assignment, power selection, regulator capacitor selection, protection, thermal design, mechanical pin order and package suitability before fabrication. The LP2985 output and input capacitors are recorded as 4.7 µF and 2.2 µF candidates; exact MPNs and worst-case effective capacitance remain open. The new PCB companion is generated separately; the schematic is generated independently from the authored source. Do not fabricate without completing the checks.

The subset of converted symbol libraries and both MCU footprints can be passed to the existing offline compiler using:
```
kicad-scene library build --symbols demo/uno-compatible/source/input/symbols --footprints demo/uno-compatible/source/input/footprints --output outputs/uno-library --source-version legacy-selected
```
The full legacy corpus migration workflow runs independently.

## Optional native acceptance

With a compatible KiCad 10 CLI installed, from repository root run:

```sh
python tools/verify_authoring_native.py --schematic outputs/uno-schematic/uno-compatible.kicad_sch --intent demo/uno-compatible/source/native-intent.json --output outputs/uno-native-acceptance
```

The checker uses a temporary project copy, native ERC and native XML netlist export. It reports exact physical terminal partition mismatches; it cannot declare success when KiCad is unavailable. It does not replace the structural verifier's intentional no-connect geometry check. The current fixture passes with 0 ERC violations and 54/54 netlist partitions. Historical native SVG export and scene lint are preserved in [Git history](https://github.com/Sovichea/kicad-scene/blob/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/README.md).

## LP2985 regulator capacitor correction

The authorized correction changes C4 to a 4.7 µF 0805 X7R 16 V candidate and adds C15 as a 2.2 µF 0805 X7R 16 V input-bypass candidate. `source/regulator-capacitors.json` records the TI SLVS522S requirements and procurement constraints. At the assumed 50% derating, 2.35 µF output and 1.10 µF input are estimates only, not guaranteed minima. Select exact MPNs, verify bias, temperature, tolerance, aging and ESR, and place C15 within 10 mm of U4 VIN with a short ground path. No hardware qualification is claimed.

## Official mechanical redesign target (diagnostic candidate)

The maintainer selected the official Arduino UNO through-hole Rev3e (A000066)
PCB layout as the mechanical authority. The extracted [reference placement](source/reference/uno-rev3e-placement.json) records exact outline segments, four 3.2 mm holes, original component origins, connector and critical pad locations and reference mapping. It contains no original routing. The old 100 × 78 mm board below is historical and is not the accepted target. Match the official outline, mounting holes, shield/ICSP pin centers and pin ordering, and connector mating faces. Use the original component layout as the baseline; account explicitly for package and circuit differences, including discrete resistors versus arrays. Independently route all copper using the incremental routing workflow. The source now records a diagnostic octilinear routed candidate in `source/layout-source/`. It replays onto the exact native placement parent and is not yet integrated into `generate-project.mjs`. Native DRC reports no opens, no electrical violations and no parity findings; six previously accepted mechanical findings remain. Standalone DRC passes. Current-density, impedance, thermal and assembly qualification, generator integration and hardware acceptance remain incomplete.

## Historical physical PCB companion

The explicit 100 × 78 mm placement is an Uno-inspired, non-shield-compatible
mechanical proposal. Multi-unit symbols are merged by physical reference
and exact pin identity. Every connector, reset button and user-facing
indicator is locked. The original DC barrel-jack footprint and its plated slots are retained.
The internal model records the slot dimensions and orientation; native
export preserves the source footprint. The mechanical proposal still
requires fit verification. The actual selected catalog must pass
pin/pad and drill geometry checks; no pad-only placeholder is allowed.

## Manufacturing configuration

All PCB candidates select JLCPCB `fr4-4l-o1-i0.5-standard-color-routed` and physical stackup
`JLC04161H-1080A`: four layers, nominal 1.6 mm FR4, 1 oz outer copper and
0.5 oz inner copper. The normalized physical sum is 1.54716 mm, including
the catalog copper and mask conventions. The built-in subset derives
from public JLCPCB data; `--dataset` accepts the full local normalized
archive. A profile is not a confirmed order or assembly quote.

The generator writes `board.json`, `fabrication.json` and PCB previews.
Mechanical positions are explicitly authored and locked reference-design
proposals, not user-approved enclosure fits. Routing, fill, native export
and strict verification must pass on the exact generated candidate.

```sh
python tools/build_demo.py uno-compatible --output outputs/uno
```

USB data and oscillator nets have top-layer-only routing policies;
USB pair spacing, skew, return path and impedance still need qualification.
The candidate must not be described as electrically or mechanically
compatible with Arduino shields merely because its schematic is inspired
by the Uno. Revised board acceptance is pending execution.

## Generate the diagnostic placement preview

Generate the diagnostic unrouted placement and open
`outputs/uno-placement/export/project/uno-compatible.kicad_pro`.

```sh
python tools/build_demo.py uno-compatible --placement-only --output outputs/uno-placement
```

See [export/](export/) for the diagnostic placement renders.

## Replay the octilinear routed candidate

The diagnostic routing source requires the exact native placement parent recorded in `routed-copper.json`:

```sh
python demo/uno-compatible/source/layout-source/replay.py path/to/parent/project demo/uno-compatible/source/layout-source/routed-copper.json outputs/uno-routed
```

Refill zones with KiCad 10.0.8 after replay. This is exact geometry replay, not autonomous routing. It does not update the checked-in export or the demo generator. See [source/layout-source/README.md](source/layout-source/README.md) for the remaining qualifications.
