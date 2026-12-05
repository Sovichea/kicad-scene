# kicad-scene

**Agent-native PCB engineering framework for schematic authoring, routing-aware placement, constraint-driven routing, standalone verification and editable KiCad project generation.**

Use deterministic geometry and independent checks to design or review
KiCad projects. The Python CLI works without KiCad; the authoring API and
renderer use Node.js. Existing project review is read-only.

[Quick start](#quick-start) · [Demos](#demo-gallery) · [Engineering skills](#engineering-agent-skills) · [Command cookbook](#command-cookbook) · [Library catalog](https://sovichea.github.io/kicad-scene-library/)

## Quick start

```sh
git clone https://github.com/Sovichea/kicad-scene.git
cd kicad-scene
python -m pip install -e ".[routing,dev]"
kicad-scene --help
kicad-scene capabilities
```

Python 3.10–3.13 and Node.js 22 are the development targets.
[Installation and first review](docs/QUICKSTART.md) explains environment
setup and the optional native KiCad CLI.

Inspect an existing project without changing it:

```sh
kicad-scene build path/to/project.kicad_pro -o outputs/review
kicad-scene erc path/to/project.kicad_pro --strict
kicad-scene parity path/to/project.kicad_pro --strict
kicad-scene drc path/to/project.kicad_pro --strict
```

## Demo gallery

The previews come from the linked native KiCad projects. The verified export
packages also include copper layer plots, underside views, manufacturing files
and verification reports.

| Demo | PCB outline | Native PCB preview | Package |
| --- | --- | --- | --- |
| [Sensor filter](demo/sensor-filter/README.md) | 40 × 24 mm | <img src="demo/sensor-filter/export/render/pcb-top-3d.png" alt="Sensor filter PCB, top 3D view" width="220"> | [Export](demo/sensor-filter/export/) · [Schematic](demo/sensor-filter/export/render/schematic.svg) |
| [Buck converter](demo/buck-converter/README.md) | 50 × 30 mm | <img src="demo/buck-converter/export/render/pcb-top-3d.png" alt="Buck converter PCB, top 3D view" width="220"> | [Export](demo/buck-converter/export/) · [Schematic](demo/buck-converter/export/render/schematic.svg) |
| [Compact radio](demo/compact-radio/README.md) | 21.4 × 53 mm | <img src="demo/compact-radio/export/render/pcb-top-3d.png" alt="Compact radio PCB, top 3D view" width="220"> | [Routed project](demo/compact-radio/export/) |
| [Uno-inspired controller](demo/uno-compatible/README.md) | 100 × 78 mm | <img src="demo/uno-compatible/export/render/pcb-top-3d.png" alt="Uno-compatible controller placement, top 3D view" width="220"> | [Unrouted placement preview](demo/uno-compatible/export/) |
Circular courtyards and plated/non-plated oval slots are represented in the authoring and routing contracts; native footprint definitions preserve their geometry. The original BRD4270B native demonstration and research experiments have
been retired from the active tree. Historical results remain in
[Git history](https://github.com/Sovichea/kicad-scene/tree/763074c41009474c68cbe4b74331b8c760f1caef).

### Generate and check a demo

```sh
python tools/build_demo.py sensor-filter --output outputs/sensor-filter
python tools/build_demo.py buck-converter --output outputs/buck
python tools/build_demo.py compact-radio --output outputs/radio
python tools/build_demo.py uno-compatible --output outputs/uno
```

Each invocation creates a new output directory. A local compiled or
compressed component catalog can be selected with `--catalog` (the buck
and radio expect their pinned compressed package). The default uses the
pinned public library. Use `--dataset path/to/jlcpcb-kicad.zip` to resolve
the full local manufacturing dataset consistently throughout generation
and verification. No external autorouter or KiCad GUI is required.

The common workflow writes the schematic, PCB geometry, fabrication
selection, constraints, routing/fill and independent verification reports.
It renders routed copper and exports a coherent native project when the
required gates pass. The `acceptance.json` record distinguishes a
standalone accepted candidate from incomplete work. Failure preserves the
available evidence; it must not be represented as a successful board.
Native KiCad verification, electrical qualification, procurement and
manufacturing release remain separate requirements.

## Native project and manufacturing exports

Each demo has a tracked `export/` directory. Populate it with a complete
verified candidate using KiCad 10, its component 3D models, a rasterizer
(`rsvg-convert` or CairoSVG), and the shared builder:

```sh
python tools/build_demo.py sensor-filter --output outputs/sensor-filter --publish
python tools/build_demo.py buck-converter --output outputs/buck --publish
python tools/build_demo.py compact-radio --output outputs/radio --publish
python tools/build_demo.py uno-compatible --output outputs/uno --publish
```

The `--publish` option replaces the demo's export directory only after
standalone checks, serialized zone fill, native ERC/DRC/parity and native
manufacturing export and render verification all succeed. It does not commit automatically.
Use `--manufacturing` instead to produce the package only under the
chosen output directory. Set `--kicad-cli` or `KICAD_CLI` if KiCad is not
on PATH. Use `--rasterizer` to select CairoSVG or an explicit rasterizer
path. The ordinary standalone demo build does not require KiCad or a rasterizer.

A populated export uses the following structure:

```text
export/
  project/          # native KiCad project, sheets and local libraries
  render/           # review images and image provenance manifest
  manufacturing/    # fabrication and assembly interchange
  verification/     # acceptance and audit reports
```

`project/` contains the matching .kicad_pro, .kicad_sch, .kicad_pcb,
hierarchical sheets and local libraries. `render/` contains the root
`schematic.svg` and `schematic.png`, every sheet in `schematic-sheets/`
(SVG and PNG), top, bottom, all-copper and individual inner-layer PCB
plots in SVG and PNG, plus native `pcb-top-3d.png` and
`pcb-bottom-3d.png`. The bottom plot is mirrored. Separate layer views
avoid obscuring tracks with opaque plane overlays. 3D model availability
is not a guarantee of mechanical completeness. The manifest binds all
images to the exact exported board and schematic/library hashes; missing
or changed renders block publication. `manufacturing/`
contains all copper, mask, silk, paste and outline Gerbers, Excellon
drill files including slots, a Gerber/drill ZIP, BOM and SMT placement
CSVs, fabrication selection and hashed manifest. verification/ holds
the reports for that exact PCB. BOM and placement are engineering
interchange files; verify supplier identifiers, assembly conventions,
through-hole assembly, mechanical fit and electrical performance before
ordering. A native-verified candidate is not manufacturing approval.

An export README marked pending is not a generated project. No stale
Gerbers or placeholder drill files are committed. The manual
**Demo manufacturing exports** workflow runs one selected demo or all
four in a single job and uploads the generated evidence for review.

### Manufacturing defaults

All four demos use the same explicit physical stackup:

| Parameter | Selection |
| --- | --- |
| Manufacturer | JLCPCB |
| Profile | `fr4-4l-o1-i0.5-standard-color-routed` |
| Physical stackup | `JLC04161H-1080A` |
| Board | FR4, 4 layers, nominal 1.6 mm |
| Copper | 1 oz outer, 0.5 oz inner |
| Physical dielectric gaps | 0.1604 / 1.065 / 0.1604 mm |
| Computed total | 1.54716 mm with catalog copper/mask convention |

The profile provides manufacturing floors, not recommended electrical
widths. The buck uses explicit wide power paths; the radio now declares
different widths for power, local RF/clock traces and a preliminary
50-ohm antenna feed estimate. Sensor and Uno layouts declare independent
widths for signals and supplies. Impedance, thermal and current capacity
still require electrical qualification. The built-in profiles are a
conservative public-data subset, not official manufacturer approval.
See [manufacturer profiles](docs/MANUFACTURER-PROFILES.md).

## How it works

The engineering agent defines the electrical intent, verifies component
identity, selects fabrication and physical stackup, obtains approval for
manual connector and mounting-hole placement, and freezes the mechanical
anchors. Critical component placement and bounded routing trials operate
around those anchors. The standalone verification pipeline independently
checks copper connectivity, clearance, manufacturing constraints,
schematic parity and zone filling before native export.

| Capability | Interface |
| --- | --- |
| Native review | `build`, `lint`, `zoom`, `nearest`, `distance` |
| Candidate evaluation | `space`, `probe`, `suggest`, `review` |
| Electrical checks | `erc`, `netlist`, `parity`, `drc` |
| Fabrication constraints | `manufacturer`, `constraints` |
| Authoring | [JavaScript APIs](packages/authoring/README.md) |
| Routing | `route`, `placement-optimize`, `group-audit`, `pair-audit` |
| Delivery | `fill`, `export-native`, `verify` |

## Command cookbook

```sh
kicad-scene zoom path/to/board.kicad_pcb --near U1 --radius 12
kicad-scene nearest path/to/board.kicad_pcb --ref U1 --layer F.Cu --limit 5
kicad-scene manufacturer --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A
kicad-scene constraints path/to/board.kicad_pcb --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A -o outputs/constraints.json
kicad-scene verify path/to/project.kicad_pro --native --parity
```

Use the actual project stackup rather than copying the demonstration
choice blindly. Every command offers `--help`. For explicit routing
intent, paired paths, routing-aware component placement and native export,
see [routing](docs/ROUTING.md), [standalone DRC](docs/STANDALONE-DRC.md),
[standalone ERC](docs/STANDALONE-ERC.md) and
[engineering audits](docs/ENGINEERING-AUDITS.md).

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Successful operation / clean result within scope |
| 1 | Findings or rejected candidate |
| 2 | Configuration or execution error |
| 3 | Incomplete strict analysis |
| 4 | Regression in strict revision review |

## Engineering agent skills

Read [agent onboarding](docs/AGENT-ONBOARDING.md), [AGENTS.md](AGENTS.md)
and the [engineering skill suite](skills/README.md). In particular,
[manual mechanical placement](skills/kicad-layout/references/placement/mechanical.md)
is an approval gate, not an optimization variable. The user or responsible
engineer defines and approves connector and mounting-hole positions.

The production implementation is in `src/kicad_scene/` and `packages/`.
[Routing documentation](docs/ROUTING.md) describes the supported operations
and their limitations. The [library compiler](docs/LIBRARY-COMPILER.md)
supports native library compilation and versioned offline catalogs.

## Validation and limitations

```sh
python -m pytest -q
python tools/validate_skills.py
```

Routine CI remains one combined runner job; the full matrix and demo
acceptance workflows are manual. See [CI policy](docs/CI.md).
Historical benchmarks are not acceptance evidence for revised layouts.
Do not fabricate any demonstration solely because geometry checks pass;
native verification, actual order/assembly capabilities, electrical,
mechanical, thermal, RF and regulatory checks remain necessary.

## License

See [LICENSE](LICENSE). Upstream catalog and copied component definitions
retain their applicable licenses.
