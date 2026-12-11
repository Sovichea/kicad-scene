# Parallel engineering execution

The lead agent owns engineering integration, verification, memory and human
milestone approval. Use the host's actual subagent/task-delegation capability
whenever useful independent work is ready, across all project and repository
tasks. Delegation is the default, not an optional last resort. Do not serialize
independent work just because the checklist is written in order. This is a scheduling
rule, not a waiver of prerequisites or approval gates.

## Dispatch and join

At the start of each task or stage, identify dependency boundaries, ready
independent work and the integration point. Delegate useful independent work
while the lead proceeds with its own work. Dispatch two or more ready packages
concurrently when available and supported; delegate even one useful package
when that is all that is independent.
Choose useful scopes; do not delegate trivial tasks or spawn agents just to
increase counts. A practical initial concurrency budget is two to four workers,
adjusted to host limits, task size, latency and available context. While workers
run, the lead can perform other independent work; join only when a dependency
requires results. Do not dispatch a worker and immediately wait for it before
dispatching the next ready worker.

Every work package identifies its candidate revision, relevant decisions and
constraints, frozen interfaces, input artifacts, exact write ownership (or
read-only scope), expected outputs, required tests and acceptance conditions.
Use isolated worktrees, output directories or explicitly disjoint files.
Do not let multiple agents edit the same native sheet, compose file, shared
netlist, project configuration, PCB, global memory or milestone record.
For separate blocks of one sheet, use isolated block artifacts with frozen
interfaces; one owner assembles and serializes the shared sheet. Do not combine
uncoordinated edits to shared geometry. The lead reconciles results and checks
interface names, component references, UUID allocation, electrical intent,
design constraints and source revision. Reject stale or conflicting results;
verify the merged candidate independently. Workers cannot grant human approval.

## Delegation examples across disciplines

- Research and sourcing: split manufacturer/reference research, datasheets,
  alternative MPN searches, availability and catalog symbol/footprint/pair
  lookups by device or subsystem. Return exact IDs, revisions, sources,
  compatibility and limitations; keep the reference-first approval sequence.
- Schematic: assign separate sheets or independent functional blocks with
  frozen ports, net names and reference allocations. Workers plan using actual
  catalog SVGs before authoring. The lead joins the native hierarchy and checks
  electrical intent, composition, reproduction and ERC.
- PCB: delegate mechanical/thermal studies, reference layout research, placement
  alternatives, pad escapes, stackup/impedance calculations, critical routing
  analysis or disjoint routing candidates. Use immutable baselines and isolated candidates
  for native board edits; a single owner integrates into the shared PCB, respecting
  anchors, keepouts, layer permissions, critical copper and return paths.
- Other work: delegate library validation, SI/PI/EMC and simulation studies,
  enclosure/DFM analysis, BOM, documentation, independent audit investigations,
  regression testing and unrelated implementation files when useful.

Workers return concise results, source/artifact paths, assumptions, blockers and
actual verification evidence. The lead resolves shared engineering decisions
and rejects stale or conflicting results. Do not spawn trivial or duplicate work.

## Ready work by stage

| Stage | Parallel work | Required integration / dependency |
| --- | --- | --- |
| G0 | Comparable-board research, available manufacturing options, mechanical constraints and applicable references | Lead first launches reference-catalog search, then synthesizes technology baseline; exact parts only after G0 approval |
| M1 | Datasheets, calculations, power/RF/digital/analog subsystem engineering, component and footprint research | Freeze shared power tree, interfaces, pin assignments and reference allocation before accepting electrical intent |
| M2 | Plan independent child sheets or isolated functional blocks visually with actual catalog SVGs, then implement each inspected plan; review native sheets in parallel after serialization | Lead integrates sheets/root, verifies native hierarchy, freezes final native candidate, reconciles compose inputs and checks exact reproduction |
| M3 | Mechanical/connector constraints, functional-cluster studies, footprint clearance and routing feasibility analysis | One owner merges placement and resolves shared corridors, actual board bounds and anchors |
| M4/M5 | Critical-path analysis and independent verification; route disjoint regions/net groups against immutable shared constraints | Shared copper, return planes, routing resources and coupled nets require coordinated or serial ownership; merge and re-run global connectivity/DRC |
| M6 | Independent read-only ERC/DRC/parity, BOM review, native render inspection, documentation and reproduction checks | Same immutable revision; lead integrates evidence and obtains required approval |
| Maintenance | Independent demos, regression investigations, distinct files or independent verification | Separate output directories; lead checks netlist/PCB invariants and integrates only tested changes |

Do not run independent checks serially when they can safely run concurrently
against an immutable candidate. Never race writers against renderers, audit or
netlist exporters reading the same files. Parallelize tool calls and local
processes where the execution environment actually supports concurrency.

## Evidence and fallback

In the ordinary stage/checkpoint review record, briefly note dispatched task
scopes, actual worker identifiers when returned by the host, results and
integration checks. If there is no useful independent work, note the dependency.
If the host exposes no subagent interface or a host limit prevents delegation,
state that limitation and use available parallel tool/process execution where
safe; otherwise proceed serially. Never invent subagent launches, identifiers
or checks, and do not block engineering solely because the host lacks subagents.
A request to use multiple agents does not authorize extra external services,
credentials or data sharing. Do not ask the human to orchestrate routine work.

The CLI cannot create host-specific subagents or prove that an agent actually
delegated a task. These are mandatory agent execution instructions with
transparent reporting, not a portable runtime scheduler.
