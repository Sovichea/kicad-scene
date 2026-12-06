# Demo projects

Each demo keeps its generators and design inputs alongside its README.
Generate native projects under `outputs/` and open them from the build directory.
The checked-in exports carry review and manufacturing artifacts.

| Demo | Native project workflow |
| --- | --- |
| [Buck converter](buck-converter/) | `python tools/build_demo.py buck-converter --output outputs/buck` |
| [Sensor filter](sensor-filter/) | `python tools/build_demo.py sensor-filter --output outputs/sensor` |
| [Uno-compatible](uno-compatible/) | [Generate the historical PCB placement](uno-compatible/README.md#generate-the-native-placement-preview), or run `node demo/uno-compatible/verify.mjs --output outputs/uno-schematic` for the schematic project |
| [Compact radio](compact-radio/) | `python demo/compact-radio/build-project.py outputs/radio` |

## Export an existing board model

The generators produce `board.json` and, after routing or fill, may produce
`routed.json`. Both use the `pcb-geometry/1` schema and carry the native
footprint definitions and PCB geometry needed by `export-native`. Use the
routed model to include its existing tracks and vias. The display-oriented
`scene.json` is for rendering and inspection. Use the matching authored
schematic to include the circuit in the native project.

For example, run this after building the buck converter. Use the manufacturer,
profile and stackup from the model's companion `fabrication.json`.

```sh
kicad-scene export-native outputs/buck/routed.json -o outputs/buck-native/buck.kicad_pcb --schematic outputs/buck/buck.kicad_sch --project outputs/buck-native/buck.kicad_pro --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A
kicad-scene parity outputs/buck-native/buck.kicad_pro --strict
```

Compact radio uses its own source builder to reproduce the locked placement,
hierarchy, and explicit copper recorded in `layout-source/`.
