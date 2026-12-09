# Electromechanical engineering skill suite

21 Agent Skills (one tool entry point, one engineering coordinator and 19 specialists), 268 focused topic references (188 electrical, 74 mechanical and six optimizer workflow topics), 26 topic indexes, plus the original five consolidated PCB references in the coordinator. These are authored engineering checklists, not a simulation-validated pattern library or a comprehensive normative standards collection.

These skills collect several documented best practices. They are not universal
standards and do not represent every engineer's preferred practice or every
project's requirements. The human should instruct the agent on project-specific
preferences, constraints and acceptance criteria. Design quality also depends
on the model's reasoning capability and on human guidance. The repository demos
were produced with GPT 6.2 Sol using high reasoning effort and human guidance.
Other models, including GPT Astra or Claude Fable, might produce significant
results with less human interaction, but this remains untested. Results vary by
model and run, and human guidance may still be required for a production-ready
PCB.

## Installation and use

Copy the complete set of 21 skill directories into a supported client's documented skills directory, keeping directory names and relative paths intact. Each specialist has its own local references, so it can also be installed separately. See the [Agent Skills specification](https://agentskills.io/specification).

The repository now includes a standard-library-only toolchain manager. It discovers existing KiCad, FreeCAD, Gmsh, CalculiX and system tools, plans project-local installations, verifies pinned archives, and installs or removes this skill set with an ownership manifest:

```powershell
python tools/em_toolchain.py doctor --json
python tools/em_toolchain.py plan --profile structural
python tools/em_toolchain.py install --profile routing --profile circuit --profile print --yes
python tools/em_toolchain.py skills install --client opencode --project
python tools/em_toolchain.py skills check --client opencode --project
python tools/em_toolchain.py skills uninstall --client opencode --project
```

For an installed wheel, use `kicad-scene skills export --destination PATH` to copy the complete linked tree without overwriting differing files. Verify client activation separately.

Global tool installation is never automatic; the manager reports manual actions and asks for explicit confirmation. Missing optional tools do not block the review profile or the core scene engine. Do not install optional solvers for unrelated tasks. Actual client activation must be checked in the client; the manager only verifies the installed files.

When creating KiCad objects, reuse the installed library symbol or footprint first. A custom IC symbol must keep datasheet pin names and numbers visible, use the 100 mil pin grid, and preserve electrical types. Custom footprint geometry is authored in millimetres from the manufacturer drawing.

Start with [kicad-scene](kicad-scene/SKILL.md) for tool discovery and task selection; use [kicad-engineering](kicad-engineering/SKILL.md) for a cross-domain task; activate only the necessary specialists. Follow local topic links rather than reading all references. The existing coordinator's [PCB source registry](kicad-engineering/references/pcb/sources.md) and topic-specific publisher links are starting points. Source links are not a claim that every referenced document was read in full; exact device and standard requirements must be retrieved and checked before deriving numeric constraints.

| Skill | Domains | Topics |
| --- | --- | ---: |
| [kicad-scene](kicad-scene/SKILL.md) | Tool discovery and workflow recipes | 6 |
| [kicad-engineering](kicad-engineering/SKILL.md) | Coordination and condensed PCB guidance | 5 existing consolidated references |
| [kicad-optimizer](kicad-optimizer/SKILL.md) | Experimental bounded routing and optimizer guidance | 6 |
| [kicad-schematic](kicad-schematic/SKILL.md) | architecture, schematic | 16 |
| [kicad-library](kicad-library/SKILL.md) | library | 8 |
| [kicad-layout](kicad-layout/SKILL.md) | stackup, placement, routing, vias | 37 |
| [kicad-si](kicad-si/SKILL.md) | signal-integrity, interfaces | 27 |
| [kicad-pi](kicad-pi/SKILL.md) | power-integrity | 10 |
| [kicad-rf](kicad-rf/SKILL.md) | rf | 12 |
| [kicad-analog](kicad-analog/SKILL.md) | analog | 12 |
| [kicad-emc](kicad-emc/SKILL.md) | emc, protection | 20 |
| [kicad-power](kicad-power/SKILL.md) | power-electronics | 10 |
| [kicad-thermal](kicad-thermal/SKILL.md) | thermal | 6 |
| [kicad-manufacturing](kicad-manufacturing/SKILL.md) | manufacturing, testing | 18 |
| [kicad-simulation](kicad-simulation/SKILL.md) | simulation | 10 |
| [mechanical-enclosure](mechanical-enclosure/SKILL.md) | enclosure | 16 |
| [mechanical-additive](mechanical-additive/SKILL.md) | additive | 14 |
| [mechanical-fastening](mechanical-fastening/SKILL.md) | fastening | 12 |
| [mechanical-materials](mechanical-materials/SKILL.md) | materials | 10 |
| [mechanical-dfm](mechanical-dfm/SKILL.md) | dfm | 12 |
| [mechanical-simulation](mechanical-simulation/SKILL.md) | simulation | 10 |

For mechanical work, see the [mechanical engineering source registry](mechanical-sources.md). Use native parametric CAD and populated KiCad STEP assemblies with explicit units, datums and tolerance/assembly checks. Mechanical tools, slicers and solvers are optional and separate from the non-destructive scene and verification engines.

## Validation and limitations

Run `python tools/validate_skills.py` to check expected coverage, required frontmatter, relative links and required topic sections. This is structural validation only. Each reference distinguishes practices, inspection/acceptance, limitations and sources; numerical constraints remain project-specific. Engineering review, client activation testing, native KiCad/CAD verification, manufactured-part tests and actual simulations remain separate validation steps. Do not claim the skill suite improves agent design quality until controlled held-out benchmarks demonstrate it.

The planned native KiCad and simulation-backed pattern library remains a separate research task. Keep review read-only and native verification optional; explicit standalone authoring, routing and filling create separate artifacts.

Check default Freerouting and experimental bounded availability with kicad-scene capabilities. Other experimental optimizer operations are not implied. Agent-owned electrical and EMC assessment remains separate.
