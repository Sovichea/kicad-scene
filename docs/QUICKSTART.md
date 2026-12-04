# Quickstart: your first KiCad Scene review

This guide is for PCB designers who already use KiCad, as well as students trying the bundled demos. You do not need an AI agent to use the command line. Core review and standalone ERC/DRC run without KiCad; native checks require KiCad.

[Back to README](../README.md) · [Full command reference](../README.md#command-cookbook)

## 1. Install

Install Git and Python 3.10 through 3.13. In a terminal:

```sh
git clone https://github.com/Sovichea/kicad-scene.git
cd kicad-scene
python -m venv .venv
```

Activate the environment on **Windows PowerShell**:

```powershell
.\.venv\Scripts\Activate.ps1
```

Or on **macOS / Linux**:

```sh
source .venv/bin/activate
```

If your system uses `python3` rather than `python`, use `python3 -m venv .venv`. On Windows, if script activation is blocked, run `.\.venv\Scripts\python.exe -m pip install .` and `.\.venv\Scripts\kicad-scene.exe --help` directly.

Install and check the CLI:

```sh
python -m pip install .
kicad-scene --help
kicad-scene capabilities
```

Keep the terminal in the repository root for all demo commands. The initial installation requires access to Python dependencies. Review of local files does not require an online service.

## 2. Review the example board

The original radio is a ready-to-open native project. No catalog download or routing run is necessary.

```sh
kicad-scene build demo/brd4270b/brd4270b.kicad_pro -o outputs/first-review
kicad-scene zoom demo/brd4270b/brd4270b.kicad_sch --near U1 --radius 12
kicad-scene map demo/brd4270b/brd4270b.kicad_pcb --width 90
```

![Native four-layer demo track overview](images/native-radio.svg)

Open the generated directory in your file explorer:

| File | Read it when |
| --- | --- |
| `report.md` | You want the full readable report |
| `findings.txt` | You want a concise list for a person or agent |
| `findings.json` | You want structured IDs, measurements and severities |
| `index.json` | You want document counts and bounding boxes |
| `scene.json` | You want to cache the geometry or compare a later revision |
| `scene.kicadscn` | You need the line-oriented scene representation |

A finding is not a command failure in the sense of a crashed tool. It is a measurement to investigate. The demo has intended connector overhangs and specific design rules; see its [recorded checks](../demo/brd4270b/README.md#verification). Do not suppress findings simply to make a report clean.

## 3. Inspect your own KiCad project

Save your current work in KiCad. Point the tool to a project, schematic, board or library file. Use a project file for both schematic and PCB; use individual files for focused review.

```sh
kicad-scene build "path/to/project.kicad_pro" -o outputs/my-review
kicad-scene lint "path/to/project.kicad_sch"
kicad-scene zoom "path/to/project.kicad_pcb" --near U1 --radius 10
```

Replace the example filenames and reference with real ones. The analysis commands leave native files unchanged. Output files are placed in the specified directory.

To inspect available commands and flags:

```sh
kicad-scene lint --help
kicad-scene drc --help
kicad-scene nearest --help
```

## 4. Run electrical and board checks

For a project containing a schematic and PCB:

```sh
kicad-scene erc "path/to/project.kicad_pro" --strict
kicad-scene parity "path/to/project.kicad_pro" --strict
kicad-scene drc "path/to/project.kicad_pro" --strict
```

ERC checks supported electrical connectivity and pin rules. Parity compares schematic connections with PCB pads. DRC checks supported board geometry, copper connectivity and constraints. These are independent checks; one clean result does not imply the others are clean. For schematic-only projects, run ERC; for PCB-only projects, run DRC.

Strict mode reports incomplete coverage instead of silently passing unsupported constructs. If a result is incomplete, inspect the report and use an independent appropriate check before accepting the design.

For a design with an actual four-layer, 1 oz outer / 0.5 oz inner FR-4 configuration, an example JLCPCB profile is:

```sh
kicad-scene manufacturer
kicad-scene manufacturer --profile fr4-4l-o1-i0.5-standard-color-routed
kicad-scene drc "path/to/project.kicad_pro" --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --strict
```

Select a profile that matches your order, including stackup, copper weight and manufacturing process. The built-in catalog is a conservative subset, not an official manufacturer release. Local full datasets can be imported using `--dataset`. A profile is input to the constraint resolver, not a rewrite of your board. See [manufacturer profiles](MANUFACTURER-PROFILES.md).

If KiCad is installed, optionally perform a separate native check:

```sh
kicad-scene verify "path/to/project.kicad_pro" --native --parity
```

If the CLI cannot find KiCad, supply `--kicad-cli` with the full executable path. Native findings remain distinct from standalone results.

## 5. Fix a finding and compare revisions

Create a baseline, edit the actual schematic or PCB in KiCad, save, and build a new snapshot:

```sh
kicad-scene build "path/to/project.kicad_pro" -o outputs/before
# Make and save your change in KiCad.
kicad-scene build "path/to/project.kicad_pro" -o outputs/after
kicad-scene review outputs/before/scene.json outputs/after/scene.json --changed --expand
```

Look for new or worsened findings before accepting changes. For a focused report, use `--ref U1` with the affected reference instead of `--changed`. Use the same tool version and preserve item UUIDs across snapshots.

| Exit code | Meaning |
| --- | --- |
| 0 | Clean / successful |
| 1 | Findings reported |
| 2 | Execution or configuration problem |
| 3 | Incomplete analysis in strict mode |
| 4 | Regressions in strict review mode |

The exact behavior depends on the command; see [exit codes](../README.md#exit-codes). A nonzero code should not be ignored in a CI acceptance pipeline.

## 6. Optional: generate your first PCB candidate

The buck converter is the easiest complete schematic-and-board authoring example. It needs Node.js (22 is used in CI), the Python package above, and either network access to the pinned catalog or a compatible local package.

![Buck converter top copper geometry](images/buck-converter.svg)

Run from the repository root:

```sh
python -c "from pathlib import Path; Path('outputs').mkdir(exist_ok=True)"
node demo/buck-converter/generate.mjs https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ outputs/buck-first
kicad-scene route outputs/buck-first/board.json --audit -o outputs/buck-first/audit.json
python demo/buck-converter/check.py outputs/buck-first/audit.json
```

The generator requires a new output directory. Choose a different name on subsequent runs; the generator will not overwrite an existing directory. Open `schematic.svg`, `top.svg` and `ground-plane.svg` in your browser. Read `audit.json` for modeled connectivity and geometry. This demo contains explicit pre-routed copper; `--audit` checks it rather than starting a fresh routing search.

To generate an editable native project, follow the [end-to-end standalone PCB workflow](../README.md#end-to-end-standalone-pcb-workflow). To try the bounded router on the denser radio, follow the [compact radio instructions](../demo/brd4270b/compact/README.md). A clean audit does not establish circuit functionality, RF, thermal, EMC or manufacturing qualification.

## 7. Optional: work with an AI coding agent

```sh
kicad-scene guide start
kicad-scene guide design
kicad-scene capabilities --format json
```

Provide the project location, electrical requirements and fabrication constraints to your agent. Have it read findings and targeted zooms instead of loading entire native PCB files into its context. Review proposed edits and rerun the checks. The agent skill suite is available through [agent onboarding](AGENT-ONBOARDING.md).

## Troubleshooting

| Problem | What to check |
| --- | --- |
| `python` or `kicad-scene` not found | Use the supported Python version, activate the environment, or invoke the executable directly |
| Project not found | Quote the full path; check that matching schematic and board names exist |
| Demo output already exists | Use a fresh directory for the authoring generator |
| A board reports clearance or overhang findings | Inspect measurements, native design rules and the demo's declared constraints |
| Strict check reports incomplete | Read coverage/provenance and run the appropriate independent check |
| Native checks fail to launch | Check the KiCad CLI path or use standalone checks |
| Routing is slow | Check the optional C++ backend and [routing documentation](ROUTING.md) |
| Manufacturer profile is incompatible | Match the actual material, layer count, copper weights and stackup; do not weaken constraints to force a pass |

Further reading: [standalone ERC](STANDALONE-ERC.md), [standalone DRC](STANDALONE-DRC.md), [routing](ROUTING.md), [validation](../VALIDATION.md).
