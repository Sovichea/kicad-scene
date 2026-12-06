# Uno-inspired multi-sheet controller and PCB candidate

Four native KiCad child sheets under a root sheet. The circuit uses actual legacy symbol definitions from the pinned public 2020 forks, including the two ATmega aliases, and selected footprint names discovered in the pinned footprint tree. Only the two MCU footprints are copied and checked for numbered copper pad parity. All other footprints are candidates, not verified land patterns. Source-fixture.json retains the extracted definitions and blob IDs. A narrow selected-symbol projection converts the exercised legacy drawing commands to modern native symbols and the renderer geometry contract; it is not a general legacy migration engine. Reference: Arduino UNO Rev3 schematic (https://docs.arduino.cc/resources/schematics/A000066-schematics.pdf), CC BY-SA; adaptation, not an exact clone. Library upstream CC BY-SA terms apply to copied definitions.

## Topology-first composition

The separate authoring layer in `packages/authoring/` resolves actual symbol pins, places and rotates symbols, places fields, and emits explicitly specified wires, junctions, power symbols, labels, no-connects and hierarchical interfaces. `compose.mjs` describes the layout of the four functional sheets. There is no automatic row packing or label-every-pin fallback in this composition. The generic connector instances hide redundant Pin_N names and display pin numbers through presentation-only embedded definition overrides; original library inputs are unchanged. The old synthesizer is retained as the pin-intent and library fixture baseline; its report is not the revised drawing report.

Run from repository root:

```sh
node demo/uno-compatible/verify.mjs --output outputs/uno-schematic
python -m http.server 8000 --bind 127.0.0.1
```

Open /demo/uno-compatible/preview/preview.html for SVG previews, or open `outputs/uno-schematic/uno-compatible.kicad_pro` in KiCad 10. The SVGs reuse the repository's library symbol renderer and the same authored positions and wire geometry, not native eeschema plot output. The independent checker reads the serialized native files, reconstructs physical pin partitions through wire segments, scoped labels, power symbols and sheet ports, and compares them with the original intent. It also checks no-connect identities and UUID uniqueness. See `outputs/uno-schematic/composition-report.json`. Negative tests remove a wire and a no-connect marker.

Native KiCad loading, ERC, netlist export parity and SVG export pass in KiCad 10.0.8. The generated output includes `uno-compatible.kicad_pro`, `sym-lib-table` and `symbol-cache/` so native ERC resolves the same embedded symbol definitions. The authoring layer reserves the stored A3/A4 page frames and title blocks before serialization, and the scene audit rechecks them with `SCH-PAGE-FRAME` and `SCH-PAGE-TITLE`. Every child drawing and root sheet slot carries an additional two-grid (100 mil) inset. This design retains the original circuit omissions: USB ESD protection, ferrite/ground filtering, reset-enable jumper, test points and USB MCU breakout. Verify USB firmware GPIO assignment, power selection, regulator capacitor requirements, protection, thermal design, mechanical pin order and package suitability before fabrication. The new PCB companion is generated separately; the schematic is generated independently from the authored source. Do not fabricate without completing the checks.

The subset of converted symbol libraries and both MCU footprints can be passed to the existing offline compiler using:
```
kicad-scene library build --symbols demo/uno-compatible/input/symbols --footprints demo/uno-compatible/input/footprints --output outputs/uno-library --source-version legacy-selected
```
The full legacy corpus migration workflow runs independently.

## Optional native acceptance

With a compatible KiCad 10 CLI installed, from repository root run:

```sh
python tools/verify_authoring_native.py --schematic outputs/uno-schematic/uno-compatible.kicad_sch --intent demo/uno-compatible/native-intent.json --output outputs/uno-native-acceptance
```

The checker uses a temporary project copy, native ERC and native XML netlist export. It reports exact physical terminal partition mismatches; it cannot declare success when KiCad is unavailable. It does not replace the structural verifier's intentional no-connect geometry check. The current fixture passes with 0 ERC violations and 54/54 netlist partitions. Historical native SVG export and scene lint are preserved in [Git history](https://github.com/Sovichea/kicad-scene/blob/763074c41009474c68cbe4b74331b8c760f1caef/experiments/native-schematic-acceptance/README.md).

## Official mechanical redesign target (pending implementation)

The maintainer selected the official Arduino UNO through-hole Rev3e (A000066)
PCB layout as the mechanical authority. The extracted [reference placement](reference/uno-rev3e-placement.json) records exact outline segments, four 3.2 mm holes, original component origins, connector and critical pad locations and reference mapping. It contains no original routing. The old 100 × 78 mm board below is historical and is not the accepted target. Match the official outline, mounting holes, shield/ICSP pin centers and pin ordering, and connector mating faces. Use the original component layout as the baseline; account explicitly for package and circuit differences, including discrete resistors versus arrays. Independently route all copper using the reviewed checkpoint workflow. The replacement board has not yet been built or verified.

## Historical physical PCB companion

The explicit 100 × 78 mm placement is an Uno-inspired, non-shield-compatible
mechanical proposal. Multi-unit symbols are merged by physical reference
and exact pin identity. Every connector, reset button and user-facing
indicator is locked. The original DC barrel-jack footprint and its plated slots are retained.
The internal model records the slot dimensions and orientation; native
export preserves the source footprint. The mechanical proposal still
requires fit review. The actual selected catalog must pass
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

## Generate the native placement preview

Generate the historical placement with the pinned KiCad catalog and export
it to a native project:

```sh
node demo/uno-compatible/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/uno-placement
kicad-scene export-native outputs/uno-placement/board.json -o outputs/uno-placement/export/project/uno-compatible.kicad_pcb --schematic outputs/uno-placement/uno-compatible.kicad_sch --project outputs/uno-placement/export/project/uno-compatible.kicad_pro --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A
```

The exporter writes the project and reports open nets for the unrouted
placement. Open `outputs/uno-placement/export/project/uno-compatible.kicad_pro`.
See [export/](export/) for the historical placement renders.
