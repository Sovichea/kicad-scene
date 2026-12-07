# Agent-native electronic design architecture

Status: active mainline development. Schematic authoring and the published V1 compressed catalog are implemented. The shared scene renderer and PCB composition primitives pass the standalone buck-converter geometry benchmark. Standalone netlist, ERC, connectivity, parity, thermal zone fill, DRC, complete native footprint and symbol export, and shared authoring constraints pass on the bundled demos, with native KiCad used as an optional differential oracle. Native KiCad accepts the authored buck workflow with zero unconnected items and a clean ERC. Bounded routing is a supported production capability under `src/kicad_scene/routing/`; the compact radio is reproduced and accepted by standalone DRC. General-purpose autorouting remains out of scope.

## Goal and ownership

The engineering agent decides electrical topology, component selection, design constraints and tradeoffs. Deterministic modules execute geometry and report evidence. SI, PI, EMC, thermal and manufacturing judgments stay with the agent and independent tools. KiCad native load, refill, ERC, DRC and schematic parity are independent acceptance gates, not prerequisites for every authoring operation.

## Module boundaries

Keep the Python package `kicad_scene` and CLI backward compatible while extracting module boundaries incrementally. Do not move working code merely to mirror this diagram.

| Logical module | Current location / status | Dependency direction |
| --- | --- | --- |
| Core | `src/kicad_scene/{scene,geom,sexpr,sch,pcb,pagelayout,...}.py`, existing read-only review | Standard library; does not depend on authoring, hosted data or optional solvers |
| Library | `src/kicad_scene/library.py`, full-corpus validated compiler; V1 expanded catalog selected with Brotli distribution | Standard library; versioned catalog contract; future preview adapter may consume core |
| Schematic | `packages/authoring/`, explicit topology-first primitives, page-layout reservation, catalog adapter and scoped native edit transactions (PoC) | Shared design, library and drawing-sheet contracts; no routing-layout dependency |
| Layout | `packages/authoring/pcb.mjs` and `src/kicad_scene/routing/` | Shared geometry, constraints and explicit routing intent; optional NumPy and native kernel isolated |
| Native | Existing `native.py` verification and experimental native exporter | Native import/export adapters and headless verification; core remains independently usable |
| Verification | `pcb_model.py`, `pcb_connectivity.py`, `parity.py`, `constraints.py`, `manufacturer.py`, `zone_fill.py`, `fill_io.py`, `drc.py`, `constraint_bundle.py`, `authoring_constraints.py`, `pcb_export.py`; standalone netlist, physical copper, zone fill, DRC, shared authoring constraints and native export | Canonical geometry and versioned rule data; KiCad is an optional differential oracle, never a runtime requirement |
| Viewer | `packages/renderer/`, library and scene SVG previews | Consume versioned data; pure TypeScript/ES module, no runtime dependencies, does not own geometry or electrical decisions |
| Skills | `skills/`, 21-skill suite, master entry point and installed workflow guides | Discover actual capabilities and supply intent; distinguish demonstrated from planned |

Shared schema evolution belongs under `schemas/`. Existing `kicad-scene/2` snapshots and experimental `pcb-geometry/1` are not silently changed. The first library-object contract is an authoring-oriented projection with original native definitions; its geometry includes all symbol units/styles and pad options, rather than pretending the existing first-unit review projection is lossless. The browser renderer consumes library-object/1 directly without changing the preservation layer. Future adapters can render `kicad-scene/2` views and complete design scenes.

## Static library distribution

- `kicad-scene`: compiler, versioned contracts, small fixtures and tests, design engines and skills. No generated full catalog, public-site source, private design publication or mandatory network access.
- Separate `kicad-scene-library`: generated public catalog, browser UI, GitHub Pages workflow, upstream license notices and pinned compiler/library revisions. Published at https://sovichea.github.io/kicad-scene-library/. No submodules or coupled release requirement.
- No pre-rendered SVG collection: retrieve only visible or selected component records and render them on demand with the small browser module. The host UI owns virtualization, fetch concurrency and caching. See [renderer](../packages/renderer/README.md).
- The static HTTP interface is a directed tree of manifest, category indexes, per-library indexes and individual object JSON. An agent retrieves lists, decides which objects are relevant, then requests full records. The browser uses the same resources; no server-side search service.
- Local paths and alternate catalog roots remain supported. Generated data is ignored by Git under `outputs/`.

## Agent onboarding

Use the master skill and installed discovery command before selecting specialist references. See [Agent onboarding](AGENT-ONBOARDING.md). The skill tree is shipped in the wheel; JavaScript authoring still requires a compatible checkout. Discoverability and deterministic smoke tests do not establish model efficiency.

## Development stages and gates

1. Compile local packed and unpacked KiCad symbol libraries and `.pretty` footprint libraries. Verify source coverage, reproducibility, inheritance and integrity; test a full installed library on Windows. This is the current task.
2. V1 is selected after the measured full-corpus evaluation. The schema remains `kicad-scene-library/1`; V2/V3 are evaluation prototypes, not production contracts. Geometry/native fidelity and rendering integration pass. Public catalog deployment is complete; use the compressed manifest and on-demand shard retrieval.
3. Define a circuit topology and instance-identity contract, implement schematic synthesis and native serialization with independent parity checks.
4. Migrate proven layout capabilities to shared design contracts, retaining baseline fixtures and explicit unsupported cases.
5. Demonstrate a complete unrelated design from scratch and validate with native KiCad. Benchmark agent time, tokens, deterministic runtime and design quality before claiming a speedup.

See [Library compiler](LIBRARY-COMPILER.md) for the implemented workflow. Do not treat future modules or commands as available until implemented and tested.

## Proposed persistent engineering knowledge

See [the persistent engineering knowledge architecture](ENGINEERING-KNOWLEDGE-ARCHITECTURE.md) for the optional OpenViking integration, reviewed Git knowledge and later GEPA evaluation. This is an architecture-only proposal; no current runtime or workflow changes are implied.
