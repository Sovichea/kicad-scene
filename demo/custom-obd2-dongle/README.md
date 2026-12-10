# Custom OBD2 dongle

An ESP32-H2-based automotive diagnostic and trip-monitoring hardware example with OBD-II CAN, GNSS, a 315 MHz TPMS receiver, USB-C and an automotive power supply. The seven-sheet native KiCad project illustrates compact directly wired functional circuits, descriptive block titles and engineering notes, plus reviewed four-layer power and signal routing.

## Build and inspect

From the repository root:

```sh
kicad-scene generate all demo/custom-obd2-dongle
kicad-scene viewer demo/custom-obd2-dongle/build/project
kicad-scene erc demo/custom-obd2-dongle/build/project/custom-obd2-dongle.kicad_pro --strict
kicad-scene parity demo/custom-obd2-dongle/build/project/custom-obd2-dongle.kicad_pro --strict
kicad-scene drc demo/custom-obd2-dongle/build/project/custom-obd2-dongle.kicad_pro --strict --require-current-zones
```

The native builder copies the authored KiCad project, child sheets and local libraries. Alternatively open [the native project](source/custom-obd2-dongle.kicad_pro) directly in KiCad 10 with standard KiCad libraries installed. This is an imported reviewed design, not an authoring-API regeneration or autorouter replay. Use `--full` for optional native renders, or `--pdn` for the provisional DC load case. See [Espressif asset provenance and license](source/Espressif-VENDORED.md) and [local power model limitations](source/Dongle_Power.3dshapes/README.md).

## Schematic and layout reference

[Native KiCad root preview](export/render/schematic.png) and [child sheet previews](export/render/schematic-sheets/) are rendered from the compact wired root and existing child sheets. PCB artwork is unchanged.

- [Root schematic](source/custom-obd2-dongle.kicad_sch) and [automotive power](source/automotive-power.kicad_sch): hierarchy, buck converter and battery-sense topology.
- [Status and test points](source/status-test.kicad_sch): compact reset, LED, USB protection and termination with local engineering notes.
- [CAN](source/obd-can.kicad_sch), [MCU](source/esp32h2-ble.kicad_sch), [GNSS](source/gnss.kicad_sch), [TPMS](source/tpms.kicad_sch): interface labels and recognizable local circuitry.
- [Native PCB](source/custom-obd2-dongle.kicad_pcb): protected power polygons, dedicated ground drops and critical RF/USB routing.

## Historical review and limitations

The supplied G7 layout review recorded 93 footprints, 340 pad records, 656 tracks and 183 through vias; 85 unique ordinary ground drops; no native DRC/ERC violations, opens or parity issues under five inherited DRC exclusions. Its provisional 290 mA DC case reported 2.733/2.750 mV worst drop at 0.12/0.10 mm mesh resolution. These are historical source-revision results, not a fresh acceptance of this renamed import. Derived plots, solver caches and old path/hash-bound reports are deliberately not committed; generate fresh evidence instead. The original native electrical geometry, net names, pin mapping, design rules, fill geometry and local models are retained; only project identity and the project-specific USB footprint identifier are renamed consistently.

This is a reference design, not a validated product or a manufacturing release. Vehicle compatibility, automotive transients, maximum loading, thermal, RF/USB and hardware qualification remain pending. The example uses specific hardware and assumptions; do not copy them into unrelated projects without review.
