# kicad-scene: agent operating manual

This directory is the project-local public interface. You need terminal access
and access to this project, not to the framework's external source checkout.
All paths below are relative to the project root, except links inside this kit.
Use the installed `kicad-scene` CLI and Node 22 for the JavaScript authoring
runtime. The actual electrical design is your responsibility; examples do not
approve components, topology, dimensions or fabrication for this project.

## First actions

1. Read project `requirements.md` and `AGENTS.md`. Run `kicad-scene capabilities --format json`.
2. Read [the master skill](skills/kicad-scene/SKILL.md) and
   [mandatory checklist](skills/kicad-scene/references/checklist.md). Load
   specialists only as needed; do not dump the complete tree into context.
3. Read [CATALOGS.md](CATALOGS.md). Use `kicad-scene catalog status` to identify
   the pinned component and reference-board catalogs. Search those catalogs
   before opening raw KiCad library files or planning nontrivial layout.
4. Use [AUTHORING.md](AUTHORING.md) for exact JavaScript imports, data contracts,
   working examples and command recipes. Keep design scripts under `source/`.
5. Ask one consolidated set of questions about missing material requirements;
   propose the G0 technology baseline, then follow the human approval gates.

## Where to look for each operation

| Work | Public interface | Further reference |
| --- | --- | --- |
| Find real parts | `catalog library search`, `symbol`, `footprint`, `pair`; JS `openLibraryCatalog` | [Catalogs](CATALOGS.md), [Components](skills/kicad-scene/references/components.md) |
| Find real engineering examples | `catalog reference search`, `board`, `patterns`, `placement`, `routing`, `metrics` | [Catalogs](CATALOGS.md#2-engineering-reference-catalog-real-pcb-evidence) |
| Circuit analysis | ngspice, calculations, datasheets | [Simulation](skills/kicad-simulation/SKILL.md) |
| Compose schematic | `Sheet.placeFacing`, `autoFields`, `readabilityReport`, `fitBlock`, `composeHierarchy`, `verifyNative` | [Authoring](AUTHORING.md), [schematic](skills/kicad-schematic/SKILL.md) |
| Check schematic | `erc`, `netlist`, `build`, `lint`, `zoom` | [ERC](docs/STANDALONE-ERC.md) |
| Plan PCB | `Board`, `boardToScene`, `renderScene`, `constraints`, `placement-optimize` | [Placement](skills/kicad-layout/SKILL.md), [authoring](AUTHORING.md) |
| Route | `route --audit --audit-review`, `route --intent ...`, `fill` | [Routing](docs/ROUTING.md), [routing guide](skills/kicad-scene/references/routing.md) |
| Verify PCB | `parity`, `drc`, `group-audit`, `pair-audit` | [DRC](docs/STANDALONE-DRC.md), [engineering audits](docs/ENGINEERING-AUDITS.md) |
| DC PDN | `pdn solve`, `pdn status` | [PDN](docs/PDN.md) |
| Export native project | `export-native`, `fill`, `viewer --export` | [Delivery](skills/kicad-scene/references/delivery.md), [viewer](docs/PROJECT-VIEWER.md) |
| Rebuild design | `init`, `generate` | [Project lifecycle](docs/SCENE-PROJECTS.md) |

Run `kicad-scene COMMAND --help` for the installed argument contract; nested
commands have their own help. Use `--format json` where supported. Store full
reports in files, inspect the small summaries and relevant geometry. An exit
code or visually attractive preview alone is not evidence of electrical function.

## Worked references (local)

- [Multi-sheet composition](examples/schematic-composition/multi-sheet.mjs):
  compact hierarchical authoring, deterministic pin orientation and fields,
  fitted blocks, directional sheet ports, wired root interconnects, implicit
  global power and full-project verification. Start here
  for new multi-function boards, rather than drawing all functions on one page.

- [Sensor filter](demo/sensor-filter/README.md): simple complete programmatic
  schematic, real catalog, placement, reviewed route replay and native export.
  Start with `demo/sensor-filter/source/compose.mjs`, `layout.mjs` and
  `generate-project.mjs` for the public API composition pattern.
- [Buck converter](demo/buck-converter/README.md): power-loop copper and
  manufacturing constraints, not a generic autorouter example.
- [Compact radio](demo/compact-radio/README.md): hierarchical RF design.
- [Uno-compatible](demo/uno-compatible/README.md): multi-sheet schematic and
  larger PCB, historical routing workflow.
- [Custom OBD2 dongle](demo/custom-obd2-dongle/README.md): reviewed native
  schematic, engineering annotations, placement and copper; not an API generator.

A reference build may need an accessible pinned component catalog, fabrication
catalog and optional KiCad tools. For example, from the project root:

```sh
kicad-scene generate all .kicad-scene/demo/sensor-filter --catalog /path/to/local/catalog
```

This writes reference build artifacts under the demo, not your design; use it
only to learn the workflow. Never use the legacy demo's routing choices to
replace the current default Freerouting policy. Do not assume that a demo's
recorded acceptance applies to your board. Historical documentation may refer
to maintainer-only experiments or remote provenance; those are not prerequisites
for standard authoring. If an interface is undocumented, report the gap instead
of browsing engine internals or guessing a signature.
