# Demo projects

Each demo contains its authored source and the command that reproduces it.
Generated native KiCad projects, filled boards, local checkpoints and viewer
files stay under the ignored `outputs/` directory. Published `export/` folders
contain only the reviewed PNGs and verification reports used by the gallery.
Shared demo code lives in `common/`. Reusable engineering findings live in the
[engineering knowledge collection](../skills/kicad-engineering/references/knowledge/index.md).

| Demo | Reproduce |
| --- | --- |
| [Buck converter](buck-converter/) | `python tools/build_demo.py buck-converter --output outputs/buck` |
| [Sensor filter](sensor-filter/) | `python tools/build_demo.py sensor-filter --output outputs/sensor` |
| [Uno-compatible routed preview](uno-compatible/) | `python demo/uno-compatible/source/build-routed-preview.py --output outputs/uno-routed --publish` |
| [Compact radio](compact-radio/) | `python tools/build_demo.py compact-radio --output outputs/radio` |

Add `--publish` to the shared builder after native verification when you want
to replace a demo's published PNGs and reports. The Uno preview builder uses
the same rule: `--publish` is optional, and the editable native project never
enters Git.

Project generators use the `generate-project` name. Where a stage can run
independently, its script uses the artifact name, such as
`generate-schematic` or `generate-pcb`. Build symbol and footprint catalogs
from the library inputs with `kicad-scene library build`. The compact radio
production build compiles both of its catalogs automatically. Its
`source/legacy/` scripts support historical ERC regression checks.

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
hierarchy, and explicit copper recorded in `source/layout-source/`.
