# kicad-scene

**Agent-native PCB engineering for KiCad.**

Turn requirements into reviewed, editable KiCad projects with your coding agent.
Use real reference designs, deterministic schematic and PCB authoring, independent
engineering checks and a persistent design memory.

[![CI](https://github.com/Sovichea/kicad-scene/actions/workflows/ci.yml/badge.svg)](https://github.com/Sovichea/kicad-scene/actions/workflows/ci.yml)
[![License MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

| Uno schematic and layout | KiCad output and power analysis |
| --- | --- |
| [<img src="https://raw.githubusercontent.com/Sovichea/kicad-scene/main/docs/images/uno-review/schematic.png" alt="Uno power supply and source selection schematic in the kicad-scene viewer" width="480">](https://raw.githubusercontent.com/Sovichea/kicad-scene/main/docs/images/uno-review/schematic.png)<br>Multi-sheet schematic | [<img src="https://raw.githubusercontent.com/Sovichea/kicad-scene/main/demo/uno-compatible/export/render/pcb-top-3d.png" alt="Populated Uno PCB rendered by KiCad from the generated native project" width="480">](https://raw.githubusercontent.com/Sovichea/kicad-scene/main/demo/uno-compatible/export/render/pcb-top-3d.png)<br>Generated KiCad project and 3D render |
| [<img src="https://raw.githubusercontent.com/Sovichea/kicad-scene/main/docs/images/uno-review/routing.png" alt="Uno routing viewer showing In2.Cu tracks and filled power polygons" width="480">](https://raw.githubusercontent.com/Sovichea/kicad-scene/main/docs/images/uno-review/routing.png)<br>Layer-by-layer copper review | [<img src="https://raw.githubusercontent.com/Sovichea/kicad-scene/main/docs/images/uno-review/pdn.png" alt="Uno voltage-drop heatmap on the In2.Cu +5 V distribution path" width="480">](https://raw.githubusercontent.com/Sovichea/kicad-scene/main/docs/images/uno-review/pdn.png)<br>DC voltage drop on In2.Cu +5 V |

## Get started

**1. Install** (Git 2.28+, Python 3.10–3.13, Node.js 22).

```sh
python -m pip install kicad-scene
kicad-scene setup
```

No framework checkout is needed. A virtual environment or `uv tool install kicad-scene` is recommended. Setup discovers existing tools and installs supported dependencies for selected engineering capabilities. Electrical analysis and routing are selected by default; DC PDN is built in. For complete delivery, select native verification and install KiCad 10 CLI and a supported SVG rasterizer if missing.

**2. Create and start a project.**

```sh
kicad-scene new my-board --start
```

Choose an installed, authenticated coding agent (Codex, Claude Code or OpenCode), then describe your board. Each project is an independent Git repository with a local authoring runtime, skills, workflow state and engineering memory. No access to the framework source is needed.

**3. Resume or update.**

```sh
kicad-scene start my-board
# Upgrade the installed tool, then refresh inside an existing project:
python -m pip install --upgrade kicad-scene
cd my-board
kicad-scene context --refresh
```

[Installation and platform details](docs/QUICKSTART.md) · [Toolchain options](docs/TOOLCHAIN.md) · [Developer installation](docs/DEVELOPMENT.md)

## How it works

The agent owns engineering intent and design choices. kicad-scene provides deterministic geometry, authoring, checks and generation. Human approvals are recorded at the design gates; critical and general routing proceed through internal checks without additional approval stops.

```mermaid
flowchart TD
    R[Requirements] --> G0["G0 · Research comparable boards"]
    G0 --> M1["M1 · Architecture and exact components"]
    M1 --> M2["M2 · Multi-sheet schematic and ERC"]
    M2 --> M3["M3 · Mechanical fit and placement"]
    M3 --> RT["M4/M5 · Critical routing, Freerouting, fill and DRC"]
    RT --> D["M6 · Native KiCad, PDN, 3D and review HTML"]
```

- **Reference-led design:** search the reference catalog for real board geometry and layout patterns before selecting exact library symbols and footprints; research the internet when a suitable board reference is missing.
- **Deterministic authoring:** facing pins, automatic fields, collision reports, functional hierarchical sheets and native KiCad output. PCB routing uses Freerouting by default, with independent verification and copper fill.
- **Engineering validation:** standalone ERC, netlist parity, DRC and DC PDN; optional simulation and analysis tools. Full delivery generates editable KiCad files, top/bottom 3D renders and an interactive offline HTML review.

## Context, memory and continuous learning

Agents load the current engineering stage rather than the entire manual. A new session or a different agent can recover project progress, active user corrections and relevant tool recipes.

| Memory | What it retains |
| --- | --- |
| Project decisions | Requirements, corrections, rationale, approvals and checkpoints in Git-tracked `docs/` records |
| Reusable knowledge | Conditional engineering lessons and version-aware tool procedures, shared locally across projects |
| Optional OpenViking | Semantic recall, automatic conversation capture and experience extraction via configured upstream plugins and models |

For example, a user correction to put a U.FL connector on the top edge becomes a project constraint, while the generalized lesson to check board-edge accessibility and header/cable clearance can inform future RF boards. Native decisions remain authoritative; shared lessons are advisory. Built-in recording is agent-assisted and works offline. OpenViking is opt-in, requires its own configured server/plugin and is not needed for PCB design.

```mermaid
flowchart LR
    A[Agent session] --> P["Project decisions · Git"]
    P --> L["Generalized lessons · local memory"]
    P --> B[Next session]
    L --> B
    A -. optional capture .-> V[OpenViking]
    V -. advisory recall .-> B
```

To use OpenViking after configuring its server and coding-agent plugin, run
`kicad-scene memory openviking enable` inside a project. Add `--capture` only
if you consent to sharing conversation turns with your configured service.

[Memory and OpenViking setup](docs/AGENT-MEMORY.md)

## CLI at a glance

The launched agent uses these commands; you can also run them directly. Use `kicad-scene COMMAND --help` for exact options.

| Task | Command |
| --- | --- |
| Discover installed capabilities | `kicad-scene capabilities` |
| Recover the current stage | `kicad-scene workflow instructions` |
| Check progress | `kicad-scene workflow status` |
| Research similar boards | `kicad-scene catalog reference search "DDR5 BGA" --limit 5` |
| Find exact parts | `kicad-scene catalog library search STM32F103 --kind symbol` |
| Retrieve decisions and lessons | `kicad-scene memory decisions` · `kicad-scene knowledge search "U.FL connector"` |
| Inspect a native schematic reference / audit composition | `kicad-scene schematic-reference --help` · `kicad-scene schematic-audit --help` · `kicad-scene schematic-diagnose --help` |
| Complete verified delivery | `kicad-scene generate delivery --force` (in an authored lifecycle project) |
| Review an existing native project | `kicad-scene viewer board.kicad_pro --export --no-open` |

## Demo gallery

Generated from the committed demo sources. Select a demo for its design, build and verification details.

| Demo | Board | KiCad 3D | Native KiCad views |
| --- | --- | --- | --- |
| [Sensor filter](demo/sensor-filter/README.md) | 40 × 24 mm | <img src="demo/sensor-filter/export/render/pcb-top-3d.png" alt="Sensor filter PCB, top 3D view" width="220"> | [KiCad schematic](demo/sensor-filter/export/render/schematic.png) · [KiCad PCB](demo/sensor-filter/export/render/pcb-top.png) · [Export](demo/sensor-filter/export/) |
| [Buck converter](demo/buck-converter/README.md) | 50 × 30 mm | <img src="demo/buck-converter/export/render/pcb-top-3d.png" alt="Buck converter PCB, top 3D view" width="220"> | [KiCad schematic](demo/buck-converter/export/render/schematic.png) · [KiCad PCB](demo/buck-converter/export/render/pcb-top.png) · [Export](demo/buck-converter/export/) |
| [Compact radio](demo/compact-radio/README.md) | 21.4 × 53 mm | <img src="demo/compact-radio/export/render/pcb-top-3d.png" alt="Compact radio PCB, top 3D view" width="220"> | [KiCad RF schematic](demo/compact-radio/export/render/schematic-sheets/radio-915%20MHz%20differential%20matching%20and%20antenna.png) · [KiCad PCB](demo/compact-radio/export/render/pcb-top.png) · [Export](demo/compact-radio/export/) |
| [Custom OBD2 dongle](demo/custom-obd2-dongle/README.md) | Four-layer native board | Generate with `--full` | [Native project](demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_pro) · [Schematic](demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_sch) · [PCB](demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_pcb) |
| [Uno-compatible routed candidate](demo/uno-compatible/README.md) | 68.58 × 53.34 mm | <img src="demo/uno-compatible/export/render/pcb-top-3d.png" alt="Uno-compatible PCB, top 3D view" width="220"> | [KiCad schematic](demo/uno-compatible/export/render/schematic.png) · [KiCad PCB](demo/uno-compatible/export/render/pcb-top.png) · [Export](demo/uno-compatible/export/) |

<details>
<summary><strong>Review HTML screenshots (Uno-compatible demo)</strong></summary>

**Converted project rendered by KiCad**

![Native KiCad plot of the Uno power supply and source selection sheet](demo/uno-compatible/export/render/schematic.png)

![Native KiCad plot of the Uno PCB front copper](demo/uno-compatible/export/render/pcb-top.png)

**Specification**

![Uno board requirements and mechanical reference](docs/images/uno-review/specification.png)

**Components**

![Searchable Uno component and footprint table](docs/images/uno-review/components.png)

**Schematic**

![Uno Power supply and source selection schematic sheet](docs/images/uno-review/schematic.png)

**Placement plan**

![Uno placement plan with component outlines and anchors](docs/images/uno-review/placement.png)

**PCB placement**

![Uno PCB placement with actual footprint pads and vias](docs/images/uno-review/pcb.png)

**Routing**

![Uno In2.Cu routing with highlighted power polygons](docs/images/uno-review/routing.png)

**DC PDN**

![Uno DC-powered +5 V voltage-drop heatmap on In2.Cu](docs/images/uno-review/pdn.png)

**3D &amp; enclosure**

![Top and bottom native KiCad 3D renders of the Uno board](docs/images/uno-review/enclosure.png)

**Verification**

![Uno verification reports and status](docs/images/uno-review/verification.png)

</details>

[Documentation](docs/README.md) · [Setup and project options](docs/QUICKSTART.md) · [License](LICENSE)
