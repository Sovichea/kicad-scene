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

| Uno schematic and layout | KiCad output and power analysis |
| --- | --- |
| [<img src="docs/images/uno-review/schematic.png" alt="Uno power supply and source selection schematic in the kicad-scene viewer" width="480">](docs/images/uno-review/schematic.png)<br>Multi-sheet schematic | [<img src="demo/uno-compatible/export/render/pcb-top-3d.png" alt="Populated Uno PCB rendered by KiCad from the generated native project" width="480">](demo/uno-compatible/export/render/pcb-top-3d.png)<br>Generated KiCad project and 3D render |
| [<img src="docs/images/uno-review/routing.png" alt="Uno routing viewer showing In2.Cu tracks and filled power polygons" width="480">](docs/images/uno-review/routing.png)<br>Layer-by-layer copper review | [<img src="docs/images/uno-review/pdn.png" alt="Uno voltage-drop heatmap on the In2.Cu +5 V distribution path" width="480">](docs/images/uno-review/pdn.png)<br>DC voltage drop on In2.Cu +5 V |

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

To generate and check a demo, follow [Reproduce a demo](#reproduce-a-demo).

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
```

### Example initial design prompt

Replace the bracketed fields with your project requirements before sending
this prompt to the agent.

```text
Use kicad-scene to design a PCB for [purpose and operating modes].
Read the project AGENTS.md, run kicad-scene capabilities --format json,
and load kicad-scene guide start and the relevant design skills.

- Electrical requirements: [supply range, loads, interfaces, and protections]
- Mechanical requirements: [board size, connector locations, and mounting holes]
- Manufacturing constraints: [fabricator, layer count, and assembly process]
- My design preferences: [preferred parts, layout practices, and reference designs]
- Acceptance criteria: [electrical targets, review checks, and deliverables]

Ask me to resolve missing or conflicting requirements that affect the
design. First present the electrical design and proposed parts for approval.
Use manufacturer reference circuits where they apply and explain any
significant deviations.

Follow the review stages in AGENTS.md. Inspect the generated schematic and
PCB yourself, correct defects, and report the applicable ERC, DRC, and
netlist parity results. Open the exact generated KiCad project for review
at each applicable milestone and wait for my approval before advancing.
```

After the agent has authored the project source, generate the KiCad project
and review preview.

```sh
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

The gallery shows KiCad renders of the generated native schematic and PCB.
Run `kicad-scene generate project demo/<name>` to produce the editable
`.kicad_sch` and `.kicad_pcb` files, then open the `.kicad_pro` in KiCad.
Add `--full` to `generate all` to reproduce the rendered views locally.
Generated projects are stored under each demo's ignored `build/` directory.
Install the [KiCad 3D model libraries](https://www.kicad.org/libraries/download/)
to reproduce the populated board renders.

| Demo | Board | KiCad 3D | Native KiCad views |
| --- | --- | --- | --- |
| [Sensor filter](demo/sensor-filter/README.md) | 40 × 24 mm | <img src="demo/sensor-filter/export/render/pcb-top-3d.png" alt="Sensor filter PCB, top 3D view" width="220"> | [KiCad schematic](demo/sensor-filter/export/render/schematic.png) · [KiCad PCB](demo/sensor-filter/export/render/pcb-top.png) · [Export](demo/sensor-filter/export/) |
| [Buck converter](demo/buck-converter/README.md) | 50 × 30 mm | <img src="demo/buck-converter/export/render/pcb-top-3d.png" alt="Buck converter PCB, top 3D view" width="220"> | [KiCad schematic](demo/buck-converter/export/render/schematic.png) · [KiCad PCB](demo/buck-converter/export/render/pcb-top.png) · [Export](demo/buck-converter/export/) |
| [Compact radio](demo/compact-radio/README.md) | 21.4 × 53 mm | <img src="demo/compact-radio/export/render/pcb-top-3d.png" alt="Compact radio PCB, top 3D view" width="220"> | [KiCad RF schematic](demo/compact-radio/export/render/schematic-sheets/radio-915%20MHz%20differential%20matching%20and%20antenna.png) · [KiCad PCB](demo/compact-radio/export/render/pcb-top.png) · [Export](demo/compact-radio/export/) |
| [Uno-compatible routed candidate](demo/uno-compatible/README.md) | 68.58 × 53.34 mm | <img src="demo/uno-compatible/export/render/pcb-top-3d.png" alt="Uno-compatible PCB, top 3D view" width="220"> | [KiCad schematic](demo/uno-compatible/export/render/schematic.png) · [KiCad PCB](demo/uno-compatible/export/render/pcb-top.png) · [Export](demo/uno-compatible/export/) |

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

### Uno viewer screenshots

These screenshots show the generated Uno-compatible review. The schematic
shows the power supply and source selection sheet. The PDN view shows the
DC-powered +5 V voltage drop on In2.Cu.

<details>
<summary>Converted project rendered by KiCad</summary>

![Native KiCad plot of the Uno power supply and source selection sheet](demo/uno-compatible/export/render/schematic.png)

![Native KiCad plot of the Uno PCB front copper](demo/uno-compatible/export/render/pcb-top.png)

</details>

<details>
<summary>Specification</summary>

![Uno board requirements and mechanical reference](docs/images/uno-review/specification.png)

</details>

<details>
<summary>Components</summary>

![Searchable Uno component and footprint table](docs/images/uno-review/components.png)

</details>

<details>
<summary>Schematic</summary>

![Uno Power supply and source selection schematic sheet](docs/images/uno-review/schematic.png)

</details>

<details>
<summary>Placement plan</summary>

![Uno placement plan with component outlines and anchors](docs/images/uno-review/placement.png)

</details>

<details>
<summary>PCB placement</summary>

![Uno PCB placement with actual footprint pads and vias](docs/images/uno-review/pcb.png)

</details>

<details>
<summary>Routing</summary>

![Uno In2.Cu routing with highlighted power polygons](docs/images/uno-review/routing.png)

</details>

<details open>
<summary>DC PDN</summary>

![Uno DC-powered +5 V voltage-drop heatmap on In2.Cu](docs/images/uno-review/pdn.png)

</details>

<details>
<summary>3D &amp; enclosure</summary>

![Top and bottom native KiCad 3D renders of the Uno board](docs/images/uno-review/enclosure.png)

</details>

<details>
<summary>Verification</summary>

![Uno verification reports and status](docs/images/uno-review/verification.png)

</details>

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

After installing from the [quick start](#quick-start), run these commands from
the repository root to build the sensor filter and open its interactive preview.

```sh
kicad-scene generate all demo/sensor-filter
kicad-scene viewer demo/sensor-filter/build/project
```

In the viewer, open **Schematic** to inspect the circuit, **Routing** to
inspect copper one layer at a time, and **Verification** to read the available
reports. To rerun the checks directly, use the generated project.

```sh
kicad-scene erc demo/sensor-filter/build/project/sensor-filter.kicad_pro --strict
kicad-scene parity demo/sensor-filter/build/project/sensor-filter.kicad_pro --strict
kicad-scene drc demo/sensor-filter/build/project/sensor-filter.kicad_pro --strict --require-current-zones
```

Open the same `.kicad_pro` in KiCad to inspect the native schematic and PCB.
The offline viewer is saved beside it as `sensor-filter.review.html`.
Check `demo/sensor-filter/build/generation.json` for build status and the
`build/verification/` directory under that demo for generated reports.

Use the same workflow for the other demos, substituting the demo name in the
command and output paths.

```sh
kicad-scene generate all demo/buck-converter
kicad-scene generate all demo/uno-compatible
kicad-scene generate all demo/compact-radio
```

Add `--force` to regenerate an existing demo build. The default command runs
project generation and a quick preview. Add `--full` for native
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

### Generate and check DC PDN results

Add `--pdn` to solve the configured scenarios during generation. The Uno demo
includes `usb-powered` and `dc-powered`.

```sh
kicad-scene generate all demo/uno-compatible --pdn
kicad-scene pdn status demo/uno-compatible/build/project
kicad-scene viewer demo/uno-compatible/build/project
```

If you already built the demo, run just the PDN stage to solve both scenarios.

```sh
kicad-scene generate pdn demo/uno-compatible --force
```

To validate the intent and rerun one scenario with an explicit mesh size, use
the generated native project directory.

```sh
kicad-scene pdn validate demo/uno-compatible/build/project
kicad-scene pdn solve demo/uno-compatible/build/project --scenario usb-powered --mesh 0.20 --force --format json
kicad-scene pdn status demo/uno-compatible/build/project --format json
```

Omit `--scenario` to solve all configured scenarios. Omit `--mesh` to use the
base mesh from the demo intent. Mesh size is in millimeters. `--force` replaces
existing results for the scenarios being solved. Reopen the viewer and select
**DC PDN** to inspect voltage drop and current density by scenario, layer,
and supply net.

## Engineering agent skills

Read [agent onboarding](docs/AGENT-ONBOARDING.md), [AGENTS.md](AGENTS.md) and
the [engineering skill suite](skills/README.md). The skills encode design
review, part selection, placement, routing, power integrity and verification
practices for agent workflows.

### Skill scope and model-dependent results

The skills draw on documented best practices, and their suitability varies
with each engineer's preferred workflow and each project's requirements.
Tell the AI agent which design practices to follow, what constraints to
honor, and how you will evaluate the result.

Schematic and PCB design quality depends in part on the model's reasoning
capability. The demos were designed with GPT 6.2 Sol at high reasoning effort
and with human guidance. GPT Astra or Claude Fable may be able to produce
substantial design results without human interaction. That possibility
remains untested in this repository. Results can vary across models and
runs, and a production-ready PCB may still require human guidance.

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
