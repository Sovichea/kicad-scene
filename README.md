# kicad-scene

**Agent-native PCB engineering for KiCad.**

[![CI](https://github.com/Sovichea/kicad-scene/actions/workflows/ci.yml/badge.svg)](https://github.com/Sovichea/kicad-scene/actions/workflows/ci.yml)
[![License MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## Demo gallery

Generated from the committed demo sources. Select a demo for its design, build and verification details.

| Demo | Board | KiCad 3D | Native KiCad views |
| --- | --- | --- | --- |
| [Sensor filter](demo/sensor-filter/README.md) | 40 × 24 mm | <img src="demo/sensor-filter/export/render/pcb-top-3d.png" alt="Sensor filter PCB, top 3D view" width="220"> | [KiCad schematic](demo/sensor-filter/export/render/schematic.png) · [KiCad PCB](demo/sensor-filter/export/render/pcb-top.png) · [Export](demo/sensor-filter/export/) |
| [Buck converter](demo/buck-converter/README.md) | 50 × 30 mm | <img src="demo/buck-converter/export/render/pcb-top-3d.png" alt="Buck converter PCB, top 3D view" width="220"> | [KiCad schematic](demo/buck-converter/export/render/schematic.png) · [KiCad PCB](demo/buck-converter/export/render/pcb-top.png) · [Export](demo/buck-converter/export/) |
| [Compact radio](demo/compact-radio/README.md) | 21.4 × 53 mm | <img src="demo/compact-radio/export/render/pcb-top-3d.png" alt="Compact radio PCB, top 3D view" width="220"> | [KiCad RF schematic](demo/compact-radio/export/render/schematic-sheets/radio-915%20MHz%20differential%20matching%20and%20antenna.png) · [KiCad PCB](demo/compact-radio/export/render/pcb-top.png) · [Export](demo/compact-radio/export/) |
| [Custom OBD2 dongle](demo/custom-obd2-dongle/README.md) | Four-layer native board | Generate with `--full` | [Native project](demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_pro) · [Schematic](demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_sch) · [PCB](demo/custom-obd2-dongle/source/custom-obd2-dongle.kicad_pcb) |
| [Uno-compatible routed candidate](demo/uno-compatible/README.md) | 68.58 × 53.34 mm | <img src="demo/uno-compatible/export/render/pcb-top-3d.png" alt="Uno-compatible PCB, top 3D view" width="220"> | [KiCad schematic](demo/uno-compatible/export/render/schematic.png) · [KiCad PCB](demo/uno-compatible/export/render/pcb-top.png) · [Export](demo/uno-compatible/export/) |

## Get started

**1. Install** (Python 3.10–3.13 and Node.js 22).

```sh
git clone https://github.com/Sovichea/kicad-scene.git
cd kicad-scene
python -m pip install -e .
kicad-scene setup
```

Select engineering capabilities. Electrical analysis and PCB routing are preselected; dependencies are handled automatically. DC PDN analysis is embedded; installed dependencies are highlighted.

**2. Create and start a project.**

```sh
cd ..
kicad-scene new my-board --start
```

Choose your installed coding agent (Codex, Claude Code or OpenCode), then describe your board. Skills, usage guides and examples are provisioned inside the project. To resume later, run `kicad-scene start my-board`.

[Documentation](docs/README.md) · [Setup and project options](docs/QUICKSTART.md) · [License](LICENSE)
