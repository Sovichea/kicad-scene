# kicad-scene

**Inspect, verify and compose KiCad designs using deterministic geometry, with or without KiCad installed.**

kicad-scene is a Python command-line toolkit for electronics engineers and AI coding agents. It turns native schematics, PCBs, symbols and footprints into searchable geometry, compact reports and measurable findings. Separate authoring and rendering modules support new schematic and PCB candidates, bounded routing and editable native export.

You can use it on an existing KiCad project without an AI agent, Node.js or a KiCad installation. The review commands do not change your design.

[Quick start](#quick-start) · [Demo gallery](#demo-gallery) · [How it works](#how-it-works) · [New-user guide](docs/QUICKSTART.md) · [Agent onboarding](docs/AGENT-ONBOARDING.md) · [Library catalog](https://sovichea.github.io/kicad-scene-library/)

![Compact 915 MHz radio: pad placement, top and bottom routed copper and measured connectivity](docs/images/compact-radio.svg)

*Geometry from a successful compact-radio CI run. 154/154 required pad links, zero open nets and zero modeled geometry findings. This is an engineering candidate, not fabrication or RF qualification.*

## Quick start

### 1. Install

You need **Python 3.10–3.13** and Git. Run these commands in a terminal (PowerShell, macOS Terminal or a Linux shell):

```sh
git clone https://github.com/Sovichea/kicad-scene.git
cd kicad-scene
python -m pip install .
kicad-scene --help
```

A virtual environment is recommended; see the [installation walkthrough](docs/QUICKSTART.md#1-install) for Windows, macOS and Linux. KiCad is optional for standalone review and verification. Node.js is needed only for JavaScript-based authoring and rendering demos.

### 2. Inspect the included radio board

Run from the repository root. The output directory is separate from the native files:

```sh
kicad-scene build demo/brd4270b/brd4270b.kicad_pro -o outputs/first-review
kicad-scene zoom demo/brd4270b/brd4270b.kicad_sch --near U1 --radius 12
```

Open **`outputs/first-review/report.md`** in a Markdown viewer or text editor. Start with the findings, then zoom into a component or location. The bundled board has intentional edge-connector overhangs and its own documented clearance rules, so do not expect every generic lint setting to produce zero findings.

### 3. Check your own design

Replace `path/to/project.kicad_pro` with your project path (quote paths with spaces):

```sh
kicad-scene build "path/to/project.kicad_pro" -o outputs/my-review
kicad-scene erc "path/to/project.kicad_pro" --strict
kicad-scene drc "path/to/project.kicad_pro" --strict
```

If you also have KiCad installed, run an independent native check:

```sh
kicad-scene verify "path/to/project.kicad_pro" --native --parity
```

**Next:** [learn how to interpret findings, compare revisions and choose a manufacturer profile](docs/QUICKSTART.md). For command options, use `kicad-scene <command> --help`.

## What can I do with it?

| Goal | Command or entry point | Result |
| --- | --- | --- |
| Review a schematic or PCB | `build`, `lint` | Geometry findings and reports |
| Inspect a particular component | `zoom`, `nearest`, `distance` | Focused geometry and measurements |
| Find room or test a change | `space`, `probe`, `suggest` | Bounded candidates without editing native files |
| Compare two design revisions | `review` | New, worsened, resolved and improved findings |
| Check electrical and copper connectivity | `erc`, `netlist`, `parity`, `drc` | Standalone verification with explicit coverage |
| Select fabrication constraints | `manufacturer`, `constraints` | Versioned profile and stackup policy |
| Browse or compile parts | [Library catalog](https://sovichea.github.io/kicad-scene-library/), `library` | Searchable native symbols and footprints |
| Generate and route a candidate | [Authoring API](packages/authoring/README.md), `route`, `fill`, `export-native` | Explicit board intent, audited copper, editable KiCad files |

## Demo gallery

The following are actual repository geometry and schematic outputs, not illustrative AI-generated circuit boards. The PCB overviews simplify the drawings for readability; full evidence and reproduction commands are linked with each example. See [image provenance](docs/images/README.md).

### 01. Passive sensor filter — first schematic

![Generated sensor attenuator and low-pass filter schematic](demo/sensor-filter/preview/sensor-filter.svg)

A small resistor-divider and RC filter with intentionally unused connector pins. It demonstrates catalog-based symbol placement, local wiring, no-connects and native schematic verification. **Start here for schematic authoring.**

[Demo and reproduction](demo/sensor-filter/README.md) · [Native acceptance report](experiments/native-schematic-acceptance/sensor-filter/acceptance.json)

### 02. Buck converter — schematic to PCB

![Audited buck converter top copper with connection and finding counts](docs/images/buck-converter.svg)

A 50 × 30 mm, four-layer 24 V to 3.3 V / 2 A layout from shared electrical intent, with an internal ground plane. The recorded audit has 36/36 required pad links and seven connected nets, with zero modeled geometry findings. It is not an electrically or thermally validated power supply.

[Demo and reproduction](demo/buck-converter/README.md) · [Measured report](demo/buck-converter/report.json) · [CI artifact: schematic, PCB, ground plane and audit](https://github.com/Sovichea/kicad-scene/actions/runs/47062949121)

### 03. Compact radio — routing and independent audit

The hero image above shows the 21.4 × 53 mm four-layer redesign: pad placement, top copper and bottom copper at identical scale and orientation. The routing artifact includes the two internal plane regions as well as complete schematic and layer SVGs. Its accepted run records 154/154 links, 331 track segments and 113 vias.

[Demo and reproduction](demo/brd4270b/compact/README.md) · [Successful CI artifact](https://github.com/Sovichea/kicad-scene/actions/runs/47072704797) · [Routing guide](docs/ROUTING.md)

The recorded result applies to the linked run, not every subsequent version or arbitrary board. The RF layout, native verification and physical performance still need separate acceptance.

### 04. Original BRD4270B-inspired radio — native project review

![Actual track and via geometry from the original 80 by 60 mm radio board, all four layers overlaid](docs/images/native-radio.svg)

The original native baseline contains 61 footprints, 216 pads, 463 track segments, 80 vias and four zones. It uses FreeRouting and has recorded native KiCad ERC/DRC results of zero violations and zero unconnected items under its declared rules. It is distinct from the compact agent-native routing demo.

[Native project and verification](demo/brd4270b/README.md) · [PCB source](demo/brd4270b/brd4270b.kicad_pcb) · [Schematic source](demo/brd4270b/brd4270b.kicad_sch)

### 05. Uno-compatible design — multi-sheet authoring

![Generated ATmega328P and reset schematic sheet](demo/uno-compatible/render/mcu.svg)

Four authored child sheets demonstrate hierarchical interfaces, actual symbol geometry and independent netlist verification. No PCB is generated for this proof of concept.

[Demo and reproduction](demo/uno-compatible/README.md) · [MCU](demo/uno-compatible/render/mcu.svg) · [Power supply](demo/uno-compatible/render/power.svg) · [USB serial](demo/uno-compatible/render/usb.svg) · [Shield headers](demo/uno-compatible/render/headers.svg)

### Library browser — reusable native parts

![KiCad Scene Library desktop browser with symbol and footprint inspection](experiments/library-packaging/deployment-public/browser-desktop.png)

Browse the [published library catalog](https://sovichea.github.io/kicad-scene-library/) or compile your own symbol and footprint libraries for offline use. The documented KiCad 10.0.8 corpus contains 22,911 symbols and 15,468 footprints; its selected Brotli distribution is 27.7 MB.

[Library compiler](docs/LIBRARY-COMPILER.md) · [Packaging evaluation](experiments/library-packaging/README.md)

## How it works

### Review an existing project

```mermaid
flowchart LR
    A["Native KiCad project<br/>schematic · PCB · libraries"] --> B["Parser + geometry<br/>stroke-font metrics"]
    B --> C["Scene snapshot<br/>items · shapes · net data"]
    C --> D["Lint / ERC / DRC<br/>independent checks"]
    C --> E["Spatial queries<br/>zoom · distance · probe"]
    D --> F["Compact findings<br/>and human-readable report"]
    E --> F
    F --> G["Engineer or agent<br/>edits native design"]
    G --> A
```

The scene is a read-only index. The engineer or agent decides what to change; the engine provides deterministic measurements. Build a second snapshot after editing and run `review` to identify regressions rather than rereading the full design.

### Compose a new PCB

```mermaid
flowchart TD
    A["Engineering intent<br/>circuit · parts · placement priorities"] --> B["Catalog + local libraries"]
    B --> C["Schematic authoring + netlist"]
    C --> D["Explicit board geometry"]
    P["Project rules + manufacturer<br/>profile / stackup"] --> R["Resolved constraints"]
    R --> E["Bounded routing + zone fill"]
    D --> E
    E --> F{"Independent audit<br/>ERC · parity · DRC"}
    R --> F
    F -->|Findings or incomplete| D
    F -->|Supported checks pass| G["Native editable KiCad export"]
    D --> H["SVG previews"]
    E --> H
    G --> I["Optional native KiCad checks"]
```

The authoring layer preserves native part identity and explicit intent. Routing does not replace electrical design, impedance analysis, mechanical validation, EMC, or fabrication review. [Architecture](docs/AGENT-NATIVE-ARCHITECTURE.md) · [Standalone DRC](docs/STANDALONE-DRC.md) · [Manufacturer profiles](docs/MANUFACTURER-PROFILES.md).

### Why compact reports matter

The original radio demo measured estimated schematic and PCB index sizes of **43 and 48 tokens**, respectively, compared with full scene JSON of 105,582 and 154,747 tokens. Use summaries and focused queries, not whole scene dumps. See [the measured comparison below](#why-it-saves-tokens).

## AI-agent onboarding

Start with [the master skill](skills/kicad-scene/SKILL.md) or discover the installed CLI:

```sh
kicad-scene capabilities --format json
kicad-scene guide start
kicad-scene guide design
kicad-scene skills export --destination /path/to/client/skills
```

The wheel includes the skill suite and workflow recipes. Export refuses to replace differing files; client activation is separate. JavaScript authoring requires a compatible checkout and Node.js. See [Agent onboarding](docs/AGENT-ONBOARDING.md) for project instructions, checkout discovery and evaluation. Use `--repo PATH` for checkout discovery and `--probe-routing` only when a native routing kernel probe/build is desired.

## Status and installation notes

Active development, Python 3.10–3.13, MIT license. Core dependencies are Shapely 2 and NumPy. The `[routing]` extra is an explicit capability marker. The optional C++ kernel builds from packaged source when a compiler is available; a slower pure-Python fallback is provided. KiCad is optional for core commands; native verification requires `kicad-cli`. For a built wheel, install `build`, run `python -m build --wheel`, then install the generated wheel in `dist/`.

See [validation](VALIDATION.md), [benchmark](BENCHMARK.md), [changelog](CHANGELOG.md), and [license](LICENSE). The remainder of this README is the detailed command and rule reference.

## Command cookbook

```powershell
# bundled public demo: schematic + board
kicad-scene build demo/brd4270b/brd4270b.kicad_pro -o outputs/demo
kicad-scene lint demo/brd4270b/brd4270b.kicad_sch

# a focused text view around a component
kicad-scene zoom demo/brd4270b/brd4270b.kicad_sch --near U1 --radius 12

# coarse board layout, one character per cell
kicad-scene map demo/brd4270b/brd4270b.kicad_pcb --width 90

# inspect the demo symbol library
kicad-scene lib demo/brd4270b/brd4270b.kicad_sym

# measure context costs
kicad-scene tokens demo/brd4270b/brd4270b.kicad_pro --near U1

# changed-area review: new/worsened vs improved/resolved/unchanged
kicad-scene review before.json after.json --ref U1 --tokens

# spatial queries
kicad-scene nearest board.kicad_pcb --ref U1 --layer F.Cu --limit 5
kicad-scene distance board.kicad_pcb --from U1.1 --to C1.2
kicad-scene space board.kicad_pcb --near U1 --radius 10 --width 3 --height 2 --layer F.SilkS

# hypothetical placement and verified text suggestions
kicad-scene probe board.kicad_pcb --ref U1 --at 25,40 --rotation 90
kicad-scene suggest board.kicad_pcb --finding "<finding-id>" --limit 3

# stored and custom drawing-sheet layouts
kicad-scene layout --paper A3
kicad-scene layout custom.kicad_wks --paper A4 -o layout.json
kicad-scene lint schematic.kicad_sch --page-layout custom.kicad_wks

# optional native ERC/DRC and schematic parity, kept separate from internal findings
kicad-scene verify project.kicad_pro --native --parity

# standalone verification, without KiCad
kicad-scene netlist project.kicad_pro
kicad-scene parity project.kicad_pro
kicad-scene drc project.kicad_pro --strict
kicad-scene drc project.kicad_pro --manufacturer jlcpcb `
  --profile fr4-4l-o1-i0.5-standard-color-routed
kicad-scene drc project.kicad_pro --refill-zones
kicad-scene constraints project.kicad_pro --profile fr4-4l-o1-i0.5-standard-color-routed -o constraints.json

# fill and serialize zones into a new editable board
kicad-scene fill project.kicad_pcb -o filled.kicad_pcb `
  --profile fr4-4l-o1-i0.5-standard-color-routed
kicad-scene export-native board.json -o project.kicad_pcb `
  --schematic project.kicad_sch --project project.kicad_pro

kicad-scene verify project.kicad_pro --drc
```

See [Standalone DRC](docs/STANDALONE-DRC.md) and
[Manufacturer profiles](docs/MANUFACTURER-PROFILES.md) for the supported rule
set, coverage policy and intentional differences from native KiCad.

### End-to-end standalone PCB workflow

The buck-converter demo is the reference workflow. Component selection,
schematic authoring, placement, routing and the board contract come from the
catalog and `packages/authoring/`. The verification loop does not launch KiCad.
The pinned generator can recreate the design from the catalog:

```powershell
node demo/buck-converter/generate.mjs `
  https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ `
  outputs/buck
```

```powershell
# 1. verify the authored schematic and board intent
kicad-scene netlist outputs/buck/buck.kicad_sch -o outputs/buck/netlist.json
kicad-scene erc outputs/buck/buck.kicad_sch --strict
kicad-scene parity outputs/buck/buck.kicad_sch --board outputs/buck/board.json --strict

# 2. resolve the same constraints used by final DRC
kicad-scene constraints outputs/buck/board.json `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed `
  -o outputs/buck/constraints.json

# 3. check the authored board
kicad-scene drc outputs/buck/board.json `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed --strict

# 4. export a native, editable board and project
kicad-scene export-native outputs/buck/board.json `
  -o outputs/buck/buck.kicad_pcb `
  --schematic outputs/buck/buck.kicad_sch `
  --project outputs/buck/buck.kicad_pro `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed

# 5. fill zones, write evidence and verify current copper
kicad-scene fill outputs/buck/buck.kicad_pcb `
  -o outputs/buck/buck-filled.kicad_pcb `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed
kicad-scene drc outputs/buck/buck-filled.kicad_pcb `
  --require-current-zones --strict `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed

# 6. optional independent native acceptance
kicad-cli pcb drc --severity-all --all-track-errors outputs/buck/buck-filled.kicad_pcb
```

Authored boards record their native footprint definitions. Export embeds the
complete footprint, writes project-local footprint and symbol libraries,
preserves the original `Library:Footprint` identity and rejects a missing
definition unless `--allow-placeholder-footprints` is explicitly requested for
a diagnostic export.

### Bounded routing

Routing is an optional supported capability:

```powershell
pip install "kicad-scene[routing]"
kicad-scene route outputs/radio/board.json --intent outputs/radio/routing-intent.json `
  --manufacturer jlcpcb --profile fr4-4l-o1-i0.5-standard-color-routed `
  -o outputs/radio/routed.json --report outputs/radio/routing-report.json --fill
```

The router is deterministic and bounded. Engineering policy remains in explicit
routing intent, manufacturing limits come from the shared constraint bundle, and
accepted candidates are checked by standalone DRC. The compiled C++ kernel is
built from packaged source on first use; a pure-Python fallback keeps routing
available on machines without a compiler. See [docs/ROUTING.md](docs/ROUTING.md).

The complete acceptance workflow is:

```powershell
python tools/validate_independent_workflow.py `
  --author --catalog https://sovichea.github.io/kicad-scene-library/catalog/v1/kicad-10.0.8/ `
  --output outputs/workflow --native "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
```

It runs authoring, netlist, ERC, parity, constraints, DRC, native export, fill,
final parity and final DRC without KiCad, then runs native ERC and DRC as
separate gates. Native execution failures, missing reports and unexpected
violations fail the acceptance result.

Schematic and board documents carry the default KiCad drawing-sheet reservation
for A4, A3 and A2. Page-layout findings use `SCH-PAGE-FRAME` for content outside
the 12 mm frame and `SCH-PAGE-TITLE` for content overlapping the 110 x 34 mm
title block. Use `layout` to inspect a stored layout or convert a custom
`.kicad_wks` sheet.

The A4/A3/A2 data is the versioned `src/kicad_scene/data/page_layouts.json`
contract shared by the Python scene and the authoring JavaScript. The converter
supports setup margins, rectangle, line, `tbtext` position and repeat/incrx/incry.
It does not render bitmap, polygon or image primitives, or full text style and
justification. Unknown tags are listed in the `unsupported` field of the
converted layout instead of being silently dropped.

`build` writes:

| file | content |
| --- | --- |
| `index.json` | per-document counts, page size, bounding boxes |
| `findings.json` | stable findings with item IDs and exact measurements |
| `findings.txt` | the short form to put in an agent context |
| `report.md` | the full human-readable report |
| `scene.json` | every item and primitive, plus the document page layout; cache and diff base |
| `scene.kicadscn` | line-oriented scene index |

## Why it saves tokens

Measured on the bundled [radio board demo](demo/brd4270b/README.md), using
the estimated token count reported by `kicad-scene tokens`:

| surface | schematic tokens | board tokens |
| --- | ---: | ---: |
| index | 43 | 48 |
| findings | 3 | 102 |
| report | 351 | 471 |
| full scene DSL | 21,003 | 22,571 |
| full scene JSON | 105,582 | 154,747 |

The full scene is an index and diff base, not something to paste into a
context. The usual loop is: run `lint`, read the findings, run `zoom` at the
point that matters, edit the KiCad file. After the first run use
`kicad-scene review before.json after.json` and send only the changed-area
findings. `diff` remains the raw item-level diff.

## Engineering acceptance audits

Use the supplier-package and differential-path checks to catch engineering
mismatches that ordinary pin parity and copper clearance do not prove:

```sh
kicad-scene package-check project.kicad_pcb --procurement procurement.csv -o packages.json
kicad-scene pair-audit routed.json --intent pair-intent.json -o pairs.json
```

See [Engineering audits](docs/ENGINEERING-AUDITS.md) for supported scope,
explicit incomplete states and intent examples. Neither audit is an impedance
solver or universal package certification.

## Changed-area review

`review` compares two `scene.json` snapshots and classifies findings as
`new`, `worsened`, `improved`, `resolved` or `unchanged`. Finding identity is
stable across a measurement change, so a clearance that drops from 0.12 mm to
0.08 mm is one worsened finding, not a new one plus a resolved one.

Rule-specific measurements are compared with an explicit tolerance: linear
values use 0.005 mm, areas use 0.01 mm², and counts use zero. The output shows
the before and after value with units and the required value when the rule
has one.

Scope the review to a sheet, layer or reference. A reference scope covers both
the old and new location, so a moved part is checked against unchanged
neighbours at both positions. A scoped review still prints the project-wide
count of new and worsened findings elsewhere. `--changed` scopes to every
reference whose items moved or whose text changed.

Build both snapshots with the same tool version; the stable ID does not depend
on the measurement, but it does depend on the item UUIDs.

Mechanical overhangs stay visible as `info`; pass `--known-overhang J1` to
label an accepted one. A new pad or copper clearance finding on the same
reference is still reported as a regression.

## Spatial queries

All queries use the same scene geometry and are deterministic.

- `nearest` reports edge-to-edge distance to the closest objects and supports
  `--layer`, `--kind`, `--net`, `--doc` and `--limit`. The target's own
  descendants are excluded by default; `--include-descendants` includes them.
  Distinct objects at zero distance remain visible.
- `distance` reports the minimum shape-aware distance, the method and
  approximate status, plus closest points where available.
- `space` searches a bounded grid for a rectangle that is inside the board
  outline, outside cutouts, and clear of applicable obstacles. Silkscreen and
  copper placement use different obstacle policies. It returns a few ranked
  candidates, not every coordinate. Use `--exclude-uid` for the object being
  relocated so its old geometry does not block the search.

Default query output is kept below roughly 300 tokens for five results.

## Probe and suggestions

`probe` clones the scene in memory, moves or rotates a footprint/text or
translates a schematic symbol, transforms its children, lints the clone, and
compares findings. It never writes a KiCad file. Connectivity, zone refill and
routing consequences are explicitly reported as not evaluated. Schematic
symbol rotation is rejected rather than approximated: KiCad re-lays out pin
text from the rotated pin direction, which the rigid in-memory transform does
not reproduce.

`suggest` generates small text/field translations, validates each one through
`probe`, and returns only candidates that resolve the target finding without
adding a new or worsened error/warning. Suggestions are machine-readable and
are never applied automatically. The result distinguishes `validated`,
`no_candidate`, `unsupported_operation`, `budget_exhausted` and
`incomplete_analysis`; `--max-checks` makes the search budget explicit.


## Standalone electrical rules

`kicad-scene erc project.kicad_sch --strict` (or pass a `.kicad_pro`) resolves
electrical connectivity directly from embedded symbol definitions and sheet
instances. No KiCad installation or additional runtime dependency is required.
Use `--format json` for stable finding IDs, instance-scoped pin identities,
resolved net membership, exclusions and explicit coverage status. Add `--erc`
to `verify` to keep a standalone result beside native verification.

The `scene-erc-v2` profile supports scalar wires and junctions, local, global
and hierarchical labels, repeated sheets, multi-unit and stacked pins,
duplicate-pin jumpers, modern and legacy power symbols, no-connect markers,
bus vectors, groups, aliases and entries, a configurable pin-conflict matrix,
project severity overrides and exclusions. Power and input driver checks,
output conflicts, bus membership, hierarchy mismatches, annotation defects,
dangling wires and labels, and unresolved variables are reported.

Unsupported detected constructs are reported as `incomplete`; strict mode
returns 3 in that case, 1 for findings, and 0 for clean supported analysis.
This is an independent profile with documented policy differences, not a claim
of complete KiCad ERC equivalence. The `verify --native` interface and geometry
lint remain unchanged. See [docs/STANDALONE-ERC.md](docs/STANDALONE-ERC.md) for
the architecture, supported rules, measured corpus results and limitations.

## Native verification

`verify --native` optionally runs `kicad-cli sch erc` and
`kicad-cli pcb drc`. Native findings are kept separate from internal findings,
matched to scene items by UUID where possible, and unmatched findings remain
visible. ERC violations, DRC violations, unconnected items and schematic
parity findings are parsed as separate collections with explicit `clean`,
`violations`, `not_run`, `not_applicable`, `unsupported` or `failed` statuses.
Set `KICAD_CLI` or pass `--kicad-cli` when KiCad is not in the default
location; `--native-timeout` bounds each invocation. Core commands work
without KiCad.

## Exit codes

| code | meaning |
| ---: | --- |
| 0 | clean / success |
| 1 | lint violations |
| 2 | execution or configuration error |
| 3 | incomplete analysis in strict mode |
| 4 | regressions in strict review mode |

With `--strict`, analysis-producing commands (`build`, `lint`, `lib`,
`zoom`, `tokens`, `nearest`, `distance`, `space`, `probe`, `suggest` and
`verify`) return 3 when the scene cannot support the requested coverage.
`lint` and `build` return 1 for error findings; `verify --native --strict`
returns 1 for native findings. `review --strict` returns 4 when new or
worsened error/warning findings remain. `suggest` returns 2 for an unsupported
rule or target and 3 for incomplete analysis.

Token counts are an estimate at four characters per token. They are useful
for comparing surfaces, not for predicting a provider's exact bill.

## Example output

A finding identifies the rule, severity, affected items, measured geometry
and a suggested next step. Changed-area review groups findings as new,
worsened, improved, resolved or unchanged. Region queries return only items
within the requested window.

Run the commands against the bundled demo to inspect real output:

```powershell
kicad-scene lint demo/brd4270b/brd4270b.kicad_sch
kicad-scene zoom demo/brd4270b/brd4270b.kicad_sch --near U1 --radius 12
```

The review commands are read-only and leave the native design unchanged.

## Rules

### Schematic

| rule | meaning |
| --- | --- |
| `SCH-TEXT-TEXT` | visible text boxes overlap (includes pin names and numbers) |
| `SCH-TEXT-WIRE` | text covers a wire |
| `SCH-TEXT-GRAPHIC` | text crosses a block border or symbol body line |
| `SCH-TEXT-PIN` | text covers a pin line |
| `SCH-TEXT-SHEET` | text crosses a hierarchical sheet border |
| `SCH-SYMBOL-SYMBOL` | symbol bodies overlap |
| `SCH-WIRE-OVERLAP` | duplicate or collinear wire segments |
| `SCH-WIRE-CROSS` | wires cross without a junction |
| `SCH-WIRE-DANGLING` | a wire endpoint touches nothing |
| `SCH-TEXT-OUTSIDE` | text extends outside the page |

### Board

| rule | meaning |
| --- | --- |
| `PCB-TEXT-TEXT` | silkscreen text overlaps |
| `PCB-TEXT-PAD` | silkscreen text covers a pad |
| `PCB-TEXT-SILK` | text crosses other silkscreen artwork |
| `PCB-TEXT-SIZE` | text below the optional project minimum height |
| `PCB-SILK-PAD` | silkscreen crosses a pad opening |
| `PCB-SILK-EDGE` | silkscreen is clipped by the board edge |
| `PCB-COURTYARD-OVERLAP` | courtyards overlap |
| `PCB-PAD-PAD` | copper pad clearance |
| `PCB-PAD-GAP` | pads within one footprint are too close |
| `PCB-DRILL-RANGE` | drill below the project minimum |
| `PCB-HOLE-HOLE` | hole-to-hole spacing |
| `PCB-HOLE-CLEARANCE` | hole-to-copper spacing |
| `PCB-TRACK-PAD` | track-to-pad clearance |
| `PCB-TRACK-TRACK` | track-to-track clearance |
| `PCB-TRACK-VIA` | track-to-via clearance |
| `PCB-COPPER-EDGE` | copper-to-board-edge clearance |
| `PCB-FOOTPRINT-OUTSIDE` | a footprint extends past the outline |
| `PCB-KEEPOUT` | copper enters a keepout |
| `PCB-DUPLICATE-REF` | two footprints share a reference |

### Symbols and footprints

| rule | meaning |
| --- | --- |
| `SYM-FIELD-STACK` | Reference and Value share one anchor |
| `SYM-FIELD-VISIBLE` | Datasheet or other administrative field is visible |
| `SYM-FOOTPRINT-MISSING` | symbol has no footprint assignment |
| `SYM-BODY-MISSING` | symbol has no body graphics |
| `SYM-PIN-DUP-NUMBER` | duplicate pin numbers without a stacked/jumper intent |
| `SYM-PIN-STACKED` | pins share a connection point |
| `SYM-PIN-GRID` | pin endpoints off the 1.27 or 0.635 mm grid |
| `SYM-PIN-LENGTH` | mixed pin lengths |
| `SYM-TEXT-TEXT` | field, pin name or pin number text overlaps |
| `FP-COURTYARD-MISSING` | no courtyard |
| `FP-COURTYARD-SMALL` | courtyard does not enclose the pads |
| `FP-SILK-PAD` | silkscreen crosses a pad |
| `FP-TEXT-PAD` | silkscreen text covers a pad |
| `FP-TEXT-TEXT` | silkscreen text overlaps |
| `FP-PAD-DUP` | repeated pad number |
| `FP-PAD-EMPTY` | unnumbered pad |
| `FP-DRILL` | drill is not smaller than the pad |
| `FP-ANNULAR` | annular ring below 0.10 mm |
| `FP-PAD-GAP` | pads within one footprint are too close |
| `FP-MODEL-MISSING` | no 3D model |
| `FP-PAD-ONE` | no pad numbered 1 |

`kicad-scene part` checks that every symbol pin number has a footprint pad
and reports missing or extra numbers. An optional JSON pin map can also check
names, types and pad numbers:

```json
{
  "pins": [
    {"number": "1", "name": "GND", "type": "power_in", "pad": "1"},
    {"number": "2", "name": "TXD", "type": "output", "pad": "2"}
  ]
}
```

## How the text geometry works

KiCad's stroke font has no kerning: a string's width is the sum of per-glyph
advances, and its ink is the union of per-glyph outlines. `tools/gen_font_metrics.py`
measures the advances and centreline ink boxes with `pcbnew` at a 1 mm text
size, for normal and bold text, and writes `src/kicad_scene/data/font_metrics.json`.
At review time the tool scales those numbers by the item's size, adds half the
stroke width and applies the item's justification and rotation.

The review engine uses these measurements directly without rasterising the
design.

The schematic has a few calibrated vertical/justification constants (for
example, free text sits half a line height above its anchor). They were fitted
against the rendered SVG export and are covered by the validation harness.

## What this is not

The review engine is not an electrical design authority or a symbol/footprint creator. The agent owns circuit topology, component selection and engineering decisions. Authoring modules generate candidates from explicit intent; native verification remains independent.

## Deferred

- An MCP wrapper exposing the review and spatial commands as tools.
- Advanced HDI, flex, castellation, backdrilling and panelization rules; additional schematic rules only when a measured gap justifies them.
- A repeatable AI-agent benchmark across native, text-review and probe workflows.
- Broader native-rule association on designs with custom UUIDs.

## Limitations

- Standalone `scene-erc-v2` connectivity and ERC are available via `erc`;
  documented exclusions, intentional policy differences and unsupported
  constructs are listed in [docs/STANDALONE-ERC.md](docs/STANDALONE-ERC.md).
  It does not replace full native ERC. PCB copper connectivity and DRC are
  available through `drc`, `parity` and `fill`.
- Schematic symbol rotation is not supported by `probe`; symbol translation
  and field rotation are validated against native reloads.
- `space` is a bounded exhaustive grid search. It evaluates all candidate
  cells before ranking, so a dense board can take a few seconds; the reported
  time is recorded in `BENCHMARK.md`.
- Zone fill, thermal relief, priority, minimum width and island policies are
  implemented for the documented rigid-PCB scope. Advanced fabrication and
  return-path analysis are deferred.
- Geometry within 0.005 mm of a clearance threshold is reported as a near miss,
  not as a definitive finding. Tessellated arcs carry a 0.001 mm bound.
- Outline fonts and custom fonts fall back to approximate metrics.
- Text on arcs and arbitrary angles uses the same glyph metrics but a
  conservative bounding box.
- Some vertical pin-name placement in library symbols is approximate.
- The board rules check the geometry in the file, not the fabricated result.

## Reproduce the validation

See [VALIDATION.md](VALIDATION.md) for the measured checks and the corpus
summaries.

```powershell
$kicadPy = "C:/Program Files/KiCad/10.0/bin/python.exe"
& $kicadPy tools/validate_project.py `
    --project demo/brd4270b/brd4270b.kicad_pro `
    --output outputs/validation-demo

python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/demos"
python tools/stress.py "C:/Program Files/KiCad/10.0/share/kicad/symbols" --output outputs/stress-stock-final
```

Generated artifacts stay under `outputs/`, which is ignored by Git.

## Engineering agent skills

The [engineering skill suite](skills/README.md) provides a coordinator and 19 specialist skills, with 265 selectively loaded topic references covering electronics, PCB engineering, enclosure design, additive manufacturing, fastening, materials, mechanical manufacturing and simulation. Mechanical CAD and solvers are separate optional tools. The scene engine remains independently installable. The skills provide guidance, not simulated or physical proof of electrical performance. Validate local skill structure with `python tools/validate_skills.py`. The optional toolchain manager is `tools/em_toolchain.py`; installation commands are in the [skill suite README](skills/README.md).

The bounded routing transactions and board planner are supported production modules under `src/kicad_scene/routing/`. The optimizer skill coordinates explicit design intent; it does not imply unrestricted routing automation or EMC analysis capability. Historical routing research remains under `experiments/routing-aware-layout/`.

## Agent-native authoring and library

The [architecture plan](docs/AGENT-NATIVE-ARCHITECTURE.md) introduces independent library, schematic, layout, native and viewer boundaries without relocating the existing read-only core. The [static library compiler](docs/LIBRARY-COMPILER.md) is implemented: `kicad-scene library build --symbols <path> --footprints <path> --output outputs/library` and `kicad-scene library verify outputs/library`. It reads local libraries without running KiCad. The complete installed KiCad 10.0.8 corpus was validated: 22,911 symbols and 15,468 footprints, 1.177 GB extracted, 27.7 MB with Brotli. V1 is selected and stabilized; the [catalog evaluation](experiments/library-catalog-evaluation/decision.md) records the V2/V3 comparison. The compressed catalog is published at [KiCad Scene Library](https://sovichea.github.io/kicad-scene-library/), with searchable symbols and footprints, on-demand retrieval and offline packages. The [packaging evaluation](experiments/library-packaging/README.md) documents the distribution format. No hosted service is required for offline use.

The [buck converter demo](demo/buck-converter/README.md) exercises catalog retrieval, schematic authoring, explicit PCB composition, SVG previews and independent geometry checks. These are experimental authoring capabilities, not fabrication qualification.
