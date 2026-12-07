# Quickstart

[Back to README](../README.md)

For new designs, see the [KiCad Scene project lifecycle](SCENE-PROJECTS.md)
(`kicad-scene init` and `kicad-scene generate`).

## 1. Install

Install Git, Python 3.10–3.13 and Node.js 22. From the repository root:

```sh
python -m venv .venv
```

Activate with `source .venv/bin/activate` on Linux/macOS or
`.\.venv\Scripts\Activate.ps1` in PowerShell. Then:

```sh
python -m pip install -e ".[routing,dev]"
kicad-scene --help
```

## 2. Generate a first schematic and PCB

```sh
kicad-scene generate all demo/sensor-filter
```

Inspect `acceptance.json`, `fabrication.json`, `board.json` and the generated
quick preview. Add `--full` to generate native KiCad schematic and 3D renders;
quick generation and preview need no native KiCad CLI. If routing or
verification fails, inspect the available candidate and reports rather than
treating it as released. Use a new output directory for every trial. Other
demos are linked in the [gallery](../README.md#demo-gallery).

## 3. Review your own project

```sh
kicad-scene build path/to/project.kicad_pro -o outputs/review
kicad-scene lint path/to/project.kicad_sch
kicad-scene zoom path/to/project.kicad_pcb --near U1 --radius 12
```

## 4. Select manufacturing constraints and verify

```sh
kicad-scene erc path/to/project.kicad_pro --strict
kicad-scene parity path/to/project.kicad_pro --strict
kicad-scene drc path/to/project.kicad_pro --strict
kicad-scene manufacturer --profile fr4-4l-o1-i0.5-standard-color-routed --stackup JLC04161H-1080A
```

Use a profile and stackup matching your actual order. See
[manufacturer profiles](MANUFACTURER-PROFILES.md). A separate native
KiCad check is available through `kicad-scene verify ... --native --parity`.

## 5. Compare a revision

```sh
kicad-scene build path/to/project.kicad_pro -o outputs/before
# Edit the project with authorized changes.
kicad-scene build path/to/project.kicad_pro -o outputs/after
kicad-scene review outputs/before/scene.json outputs/after/scene.json --changed --expand
```

See the [command cookbook](../README.md#command-cookbook) and
[exit codes](../README.md#exit-codes).
