# kicad-scene

**Agent-native PCB engineering for KiCad.** Review native projects, route
bounded connections, solve DC power distribution, and open a single-file
review viewer.

[![CI](https://github.com/Sovichea/kicad-scene/actions/workflows/ci.yml/badge.svg)](https://github.com/Sovichea/kicad-scene/actions/workflows/ci.yml)
[![Python 3.10-3.13](https://img.shields.io/badge/python-3.10--3.13-blue)](https://www.python.org/)
[![License MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

kicad-scene combines a deterministic Python geometry and verification engine
with a JavaScript authoring API. It reads existing KiCad projects without
changing them, generates editable native projects from reviewed source, and
keeps engineering intent separate from geometry and solver results. KiCad is
optional for review and standalone checks; the authoring renderer uses Node.js.

<img src="docs/images/viewer-pdn.png" alt="kicad-scene single-file project viewer with DC PDN heatmap" width="100%">

## Quick start

```sh
git clone https://github.com/Sovichea/kicad-scene.git
cd kicad-scene
python -m pip install -e ".[routing,dev]"
kicad-scene --help
kicad-scene capabilities
```

Python 3.10 to 3.13 and Node.js 22 are the development targets. See
[installation and first review](docs/QUICKSTART.md) for environment setup and
the optional native KiCad CLI.

Inspect an existing project without changing it:

```sh
kicad-scene viewer path/to/project
kicad-scene erc path/to/project.kicad_pro --strict
kicad-scene parity path/to/project.kicad_pro --strict
kicad-scene drc path/to/project.kicad_pro --strict
```

## Create a KiCad Scene project

```sh
kicad-scene init my-board
cd my-board
kicad-scene generate all
# after editing the authored source:
kicad-scene generate all --force
# add native KiCad renders and the full preview:
kicad-scene generate all --full
# include the optional DC PDN solve:
kicad-scene generate all --pdn
```

`generate all` builds the project and quick viewer without native KiCad
renders or the mesh solver. Add `--full` for native KiCad renders and the full
interactive preview, or `--pdn` for the optional DC solve. Quick preview and
PDN use kicad-scene geometry directly. Use `generate project`,
`generate render`, `generate pdn` or `generate preview` to run individual
stages. See [the project lifecycle and manifest](docs/SCENE-PROJECTS.md) for
builder formats, output safety, optional PDN intent and dependencies.

## What it does

| Area | Commands |
| --- | --- |
| Project lifecycle | `init`, `generate` |
| Native review | `build`, `lint`, `zoom`, `map`, `nearest`, `distance` |
| Candidate evaluation | `space`, `probe`, `suggest`, `review` |
| Electrical checks | `erc`, `netlist`, `parity`, `drc` |
| Placement and routing | `route`, `placement-optimize`, `group-audit`, `pair-audit` |
| DC power integrity | `pdn validate`, `pdn solve`, `pdn status` |
| Review viewer | `viewer` |
| Delivery | `fill`, `export-native`, `verify` |

## Demo gallery

Every demo is an ordinary KiCad Scene project using the installed CLI. Run
`kicad-scene generate all demo/<name>` for the complete build, or select
`project`, `render`, `pdn` or `preview` individually. See the
[demo project workflow](demo/README.md) for the layout and offline tool
options.

The gallery previews below are reviewed exports. The generator writes fresh
artifacts under each ignored `build/` directory. Each demo README records the
exact command, checks and remaining limitations. A preview is evidence, not
manufacturing or electrical approval.

| Demo | Board | Preview | Links |
| --- | --- | --- | --- |
| [Sensor filter](demo/sensor-filter/README.md) | 40 × 24 mm | <img src="demo/sensor-filter/export/render/pcb-top-3d.png" alt="Sensor filter PCB, top 3D view" width="220"> | [Export](demo/sensor-filter/export/) · [Schematic](demo/sensor-filter/export/render/schematic.png) |
| [Buck converter](demo/buck-converter/README.md) | 50 × 30 mm | <img src="demo/buck-converter/export/render/pcb-top-3d.png" alt="Buck converter PCB, top 3D view" width="220"> | [Export](demo/buck-converter/export/) · [Schematic](demo/buck-converter/export/render/schematic.png) |
| [Compact radio](demo/compact-radio/README.md) | 21.4 × 53 mm | <img src="demo/compact-radio/export/render/pcb-top-3d.png" alt="Compact radio PCB, top 3D view" width="220"> | [Export](demo/compact-radio/export/) · [Schematic](demo/compact-radio/export/render/schematic.png) |
| [Uno-compatible routed candidate](demo/uno-compatible/README.md) | 68.58 × 53.34 mm | <img src="demo/uno-compatible/export/render/pcb-top.png" alt="Uno-compatible routed candidate, top copper view" width="220"> | [Preview](demo/uno-compatible/export/) · [Schematic preview](demo/uno-compatible/export/legacy-schematic/preview.html) |

The Uno preview uses the official Arduino UNO Rev3e outline and the reviewed
octilinear copper replay. It is a diagnostic candidate, not an Arduino shield
compatibility claim. The earlier 100 × 78 mm proposal is historical.

## Project viewer

```sh
kicad-scene viewer path/to/project
```

The viewer writes a single self-contained `<stem>.review.html` beside the
project and opens it in your browser. It works offline and has no frontend
build step. Schematic, PCB, placement, routing and DC PDN views are drawn by
kicad-scene. Native 3D renders are optional. Open the native project in KiCad
for native eeschema, pcbnew and manufacturing views. Sections cover
specification, components, schematic, placement, routing, DC PDN, 3D and
verification.

The viewer refreshes automatically when the PCB, PDN intent, PDN results or
render artifacts are newer than the review. Use `--no-refresh` to open an
existing review unchanged. Stale or failed PDN results are marked as
outdated and are never presented as valid heatmaps.

See [project viewer](docs/PROJECT-VIEWER.md) for generation, refresh and
artifact discovery details.

## DC power integrity

```sh
kicad-scene pdn validate path/to/project
kicad-scene pdn solve path/to/project
kicad-scene pdn status path/to/project
```

Intent lives in `simulation/pdn/intent.json`; results live in
`simulation/pdn/results/<scenario>/`. The DC solver uses actual filled copper,
explicit supply and ground return paths, via and through-hole barrel
resistances, mesh convergence checks and freshness fingerprints. The viewer
discovers current and voltage heatmaps automatically.

<img src="docs/images/pdn.png" alt="DC PDN stage with voltage drop heatmap, scenario, layer and net controls" width="100%">

The Uno-compatible demonstration uses provisional load budgets:

| Scenario | Worst load | Coarse drop | Fine drop | Total loss | Status |
| --- | --- | ---: | ---: | ---: | --- |
| `usb-powered` | `header5-j2` | 14.246 mV | 14.177 mV | 2.698 mW | qualified |
| `dc-powered` | `header5-j2` | 34.585 mV | 34.366 mV | 16.096 mW | qualified |

Both scenarios met the 2 mV mesh convergence tolerance and their defined
provisional budgets, using a 0.2 mm base mesh and a 0.14 mm convergence mesh.
The currents are engineering estimates, not measurements.
A qualified result means the defined DC model met its convergence and budget
checks. It is not electrical qualification, a DRC waiver or a manufacturing
release. See [PDN analysis](docs/PDN.md) for the schemas, solver and limits,
and the [Uno demonstration](demo/uno-compatible/simulation/pdn/README.md) for
the exact intent, results and open checks.

## Reproduce a demo

Every demo is an ordinary KiCad Scene project with its own manifest, authored
sources and PDN intent. The same installed command builds all four:

```sh
kicad-scene generate all demo/buck-converter
kicad-scene generate all demo/sensor-filter
kicad-scene generate all demo/uno-compatible
kicad-scene generate all demo/compact-radio
```

The default command runs project and quick preview. Add `--full` for native
KiCad renders and the full preview, or `--pdn` for the optional DC solver. Use
`project`, `render`, `pdn` or `preview` to run one stage. Generated native
projects, filled boards, renders, solver results, verification reports and the
offline review stay under each demo's ignored `build/` directory. The
`export/` folders contain reviewed historical gallery artifacts.

Quick preview and PDN need no native KiCad CLI. Native renders, and therefore
`--full` or the `render` stage, require KiCad 10 and either `rsvg-convert` or
`CairoSVG`. Use `--catalog`, `--kicad-cli`, `--rasterizer` or `--output` for
offline or alternate toolchains. Generate a diagnostic artifact first;
publication and fabrication approval remain separate requirements.

## Engineering agent skills

Read [agent onboarding](docs/AGENT-ONBOARDING.md), [AGENTS.md](AGENTS.md) and
the [engineering skill suite](skills/README.md). The skills encode design
review, part selection, placement, routing, power integrity and verification
practices for agent workflows.

The skill library is actively improved as more PCB design tasks are tested.
Some topics are incomplete, provisional or narrower than a production review.
If a skill is wrong or missing coverage, open an
[issue](https://github.com/Sovichea/kicad-scene/issues) with the task, the
design revision and the evidence. Contributions that add verified findings,
corrected constraints or new task coverage are welcome.

Manual connector and mounting-hole placement is an approval gate, not an
optimization variable. The user or responsible engineer defines and approves
the mechanical interfaces.

## Documentation

- **Using kicad-scene:** [Quick start](docs/QUICKSTART.md) ·
  [Project viewer](docs/PROJECT-VIEWER.md) · [PDN analysis](docs/PDN.md) ·
  [Routing](docs/ROUTING.md) · [Standalone ERC](docs/STANDALONE-ERC.md) ·
  [Standalone DRC](docs/STANDALONE-DRC.md) ·
  [Engineering audits](docs/ENGINEERING-AUDITS.md) ·
  [Manufacturer profiles](docs/MANUFACTURER-PROFILES.md)
- **Library:** [Library compiler](docs/LIBRARY-COMPILER.md) ·
  [Public catalog](https://sovichea.github.io/kicad-scene-library/)
- **Development:** [Development guide](docs/DEVELOPMENT.md) ·
  [Development instructions](docs/DEVELOPMENT-INSTRUCTIONS.md) ·
  [Validation](docs/VALIDATION.md) · [Benchmark](docs/BENCHMARK.md) ·
  [Checkpoint](docs/CHECKPOINT.md) · [Review handoff](docs/REVIEW-HANDOFF.md) ·
  [CI policy](docs/CI.md) · [Architecture](docs/AGENT-NATIVE-ARCHITECTURE.md) ·
  [Demo redesign](docs/DEMO-REDESIGN.md) ·
  [Demo generation validation](docs/DEMO-GENERATION-VALIDATION.md)
- **Agent workflows:** [AGENTS.md](AGENTS.md) ·
  [Agent onboarding](docs/AGENT-ONBOARDING.md) ·
  [Engineering skills](skills/README.md)

## Validation and limits

```sh
python -m pytest -q
python tools/validate_skills.py
```

The current suite reports 429 passed and 12 subtests passed. The skill
validator reports 21 skills, 266 specialist topics, 26 topic indexes and 0
errors.

Routine CI is one combined runner job; the full matrix and demo acceptance
workflows are manual. See [CI policy](docs/CI.md). Historical benchmarks are
not acceptance evidence for revised layouts.

A clean ERC or DRC result does not prove circuit function, signal or power
integrity, EMC, thermal performance, mechanical fit or fabrication acceptance.
Do not fabricate a demonstration solely because geometry checks pass. Native
verification, actual order and assembly capabilities, electrical, mechanical,
thermal, RF and regulatory checks remain necessary.

## License

See [LICENSE](LICENSE). Upstream catalog and copied component definitions
retain their applicable licenses.
