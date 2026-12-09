# Demo projects

Every demo is a KiCad Scene project with its own manifest, authored sources
and PDN intent. All five use the same installed CLI. See the
[project lifecycle and manifest](../docs/SCENE-PROJECTS.md).

These demos are worked examples, not universal design templates. They were
produced with GPT 6.2 Sol using high reasoning effort and human guidance.
Other models may produce different results, and human guidance may still be
required for a production-ready PCB.

```text
demo/<name>/
  scene-project.json
  source/
  simulation/pdn/intent.json
  export/                    # reviewed historical gallery artifacts
  build/                     # generated; ignored by Git
    project/                 # native project, sheets, local libraries
      simulation/pdn/        # copied intent and solved results
      <stem>.review.html     # offline interactive preview
    render/                  # schematic, copper and 3D images
    verification/            # verification reports
    work/                    # builder intermediates
    generation.json          # status of each requested stage
```

From the repository root, install the package (`python -m pip install -e .`)
and run any of the following. Quick project and preview need no native KiCad
CLI. The preview draws schematic, PCB, placement, routing and PDN views with
kicad-scene. Optional native 3D images are used when available; native 2D
KiCad plots are publication artifacts, not preview content. Add `--full` for
native KiCad renders and the full preview; that requires KiCad 10 and either
`rsvg-convert` or `cairosvg`. Open the native project in KiCad for native
eeschema and pcbnew views.

| Demo | Complete generation |
| --- | --- |
| Buck converter | `kicad-scene generate all demo/buck-converter` |
| Sensor filter | `kicad-scene generate all demo/sensor-filter` |
| Uno-compatible | `kicad-scene generate all demo/uno-compatible` |
| Compact radio | `kicad-scene generate all demo/compact-radio` |
| [Custom OBD2 dongle](custom-obd2-dongle/README.md) | `kicad-scene generate all demo/custom-obd2-dongle` |

The default command is `all`. It builds the project and quick preview without
native renders or the mesh solver. Individual stages are available:

```sh
kicad-scene generate project demo/uno-compatible
kicad-scene generate render demo/uno-compatible
kicad-scene generate pdn demo/uno-compatible
kicad-scene generate preview demo/uno-compatible
```

Add `--full` to `all` for native KiCad renders and the full preview, or
`--pdn` when DC PDN results are needed:
`kicad-scene generate all demo/uno-compatible --full --pdn`.

Use the same output directory for every stage. `project` must run first; use
`--force` to rebuild an existing managed build or select a new `--output`.
`preview` can be rerun after rendering or solving. Use `render --force` (with the
project path) to replace existing renders, retaining the previous ones if the
new render fails. The `all` command runs project and quick preview in order,
retains diagnostics on failure, and returns nonzero if any stage fails. Add
`--full` for native renders and the full preview, and `--pdn` for the optional
DC solve. It does not publish or overwrite historical gallery exports.

Offline catalog and native tool selection:

```sh
kicad-scene generate all demo/uno-compatible \\
  --catalog /path/to/kicad-scene-library/catalog/v1/kicad-10.0.8 \\
  --kicad-cli /path/to/kicad-cli \\
  --rasterizer cairosvg
```

`KICAD_SCENE_CATALOG` can set the shared catalog default. `--dataset` selects
the optional manufacturing dataset for the shared builder. `--output` overrides
the default demo-local build directory.

The existing source builders and `--publish` workflows remain available for
maintainers. Publication still requires native verification; generating a
diagnostic artifact is not approval for fabrication. Demo PDN currents are
documented in each `simulation/pdn/intent.json` and are example load cases,
not measured hardware consumption.

The installed CLI owns generation, rendering, PDN and preview. Programmatic demos carry their own source-side generation helpers and require the source checkout and its JavaScript authoring modules. The Custom OBD2 dongle uses the native builder: it copies the reviewed editable native design and local libraries, rather than regenerating the circuit or replaying routing. Reusable engineering
findings live in the [engineering knowledge collection](../skills/kicad-engineering/references/knowledge/index.md).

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
