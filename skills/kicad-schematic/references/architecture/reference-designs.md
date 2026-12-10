# Reference designs: research before proposing a new PCB

## Engineering practice

For new boards and substantial redesigns, understand the requested function,
interfaces, mechanical constraints and target use first. Resolve material
ambiguities in one consolidated question set, but do not ask the manager to
choose the detailed circuit or layout. **Research comparable real boards before
exact component selection or the first G0/M1 design proposal.** This is a G0
engineering task, not an additional human approval gate. A scoped repair of an
existing approved design does not require repeating irrelevant research.

### 1. Search the reference catalog first

Use the installed public CLI from the project root, not the framework source:

```sh
kicad-scene catalog status
kicad-scene catalog reference search "development board Arduino" --limit 5
kicad-scene catalog reference search "USB MCU" --limit 5
```

The queries are examples; derive your own from the actual board purpose,
form factor, interface, topology, package family and manufacturing limits.
Start with product/function and shape or mating standard; use alternate terms
and subsystem queries if the first search is weak. Search hits are candidates,
not certified matches. Inspect the most relevant whole-board records and
retrieve their actual geometry as needed. Use IDs returned by the search:

```sh
kicad-scene catalog reference board BOARD_ID
kicad-scene catalog reference placement BOARD_ID -o outputs/ref-placement.json
kicad-scene catalog reference routing BOARD_ID -o outputs/ref-routing.json
kicad-scene catalog reference patterns BOARD_ID --limit 5
```

Prefer evidence of actual board outline/dimensions, connector and mounting
locations, component group arrangement, layer count, accessible interfaces,
thermal/current paths and critical routing. Inspect the available geometry or
source drawings; don't infer shape or dimensions from a keyword hit, board ID,
component count or marketing image alone. Missing dimensions stay unknown.
Compare the reference board's exact chip, package, BOM, layout, stackup and
operating/test conditions before adapting it. A good functional-block reference
may be useful even when no complete-board reference fits the request.

### 2. Fall back to internet research

If no suitable whole-board precedent is found (even if partial subsystem
patterns exist), or catalog access fails, use the agent's available approved
web search/browser or public-source retrieval tools before presenting the
proposal. Search for the board function, form factor, interface and relevant
manufacturer reference/evaluation boards. Prefer manufacturer application
notes, evaluation board user guides, documented open-hardware designs, native
CAD, verified board drawings and schematics over unverified photos or clones.
Open the actual sources, inspect usable evidence and record stable URLs,
revision/date, licensing and what was actually observed. If necessary use a
separate reference for form factor and for circuit topology. Do not upload
private project files, confidential requirements or credentials in searches.

No match is a legitimate outcome. Distinguish successful empty/irrelevant
searches from failed requests or missing web tools. Try available alternatives;
if neither catalog nor internet research is possible, disclose the blocker
before the first proposal, keep assumptions provisional and only escalate if
a material requirement cannot be justified otherwise. Do not fabricate a
reference, request access to framework source code, or indefinitely repeat
unproductive searches. Manufacturer datasheets and reference circuits remain
necessary for electrical decisions even when a suitable board reference exists.

### 3. Record the evidence and use it in the proposal

Maintain a concise tracked `docs/reference-research.md` with:

- Requested use, interfaces, fixed constraints and search terms/outcomes for
  the reference catalog and internet fallback (if needed).
- Selected and rejected precedents, exact board/pattern IDs or source URLs,
  revisions, catalog/package IDs and retrieved artifact digests where available,
  licensing, and actual observed board dimensions, shape, connector/mounting
  arrangements, block placement, layers and critical features where known.
- Compatibility and differences: mechanical envelope, interfaces, topology,
  packages, assembly, fabrication, environmental and power requirements.
- Proposed architecture and provisional board shape, size range if supported,
  anchor arrangement and functional placement concept (a sketch is useful);
  what to adapt, what to reject, and why. Identify constraints that need later
  exact footprint/routing feasibility or human approval.
- Unresolved questions, assumptions, failed retrievals and next verification.

Present a short source-linked summary with the initial G0/M1 design proposal,
not a dump of catalog JSON. Include a recommendation with reasoning and
alternatives if a material tradeoff exists. After this research, select exact
components using the library catalog and verify datasheets, pins and land
patterns; do not let a matching library component determine the architecture.
Apply the G0 approved technology/assembly baseline before committing packages
and physical constraints. Reuse the research during M3; refine the provisional
form factor with the actual footprint inventory, routing demand, constraints
and approved anchor poses. Inspect relevant patterns again before critical
routing; no automatic copying of source geometry.

## Exact manufacturer subsystem reference (M1 through M4)

After selecting the exact part, inspect its manufacturer's application schematic,
reference/evaluation-board native files or actual PDF figures, and PCB layout.
Follow the [manufacturer-led composition guide](../../../../docs/SCHEMATIC-REFERENCES.md):
reuse exact functional symbol pin groups/order, visible local schematic wiring
and critical relative PCB geometry. Document changes only where justified by
requirements, package, band, supply, stackup or physical constraints. Reference
research is not complete merely because component values were copied; record
actual pages/figures, conditions and deviations in `docs/schematic-references.json`.

## Inspection and acceptance

Document deviations and revalidate changed conditions; inspect native files
when available. For geometric observations use targeted kicad-scene queries
and native objects; electrical conclusions require independent evidence. At G0
confirm that reference research preceded component selection and the proposal,
that a missing whole-board match triggered the fallback when available, and
that the proposal states what evidence informed the architecture and provisional
physical concept. Reuse prior applicable evidence rather than repeating it for
every part or net. At M3 verify actual target geometry and constraints.

## Limits

Reference designs are not drop-in certification or freely redistributable.
Use exact component/interface specifications and fabrication constraints;
record numerical requirements with source and applicability. A provisional
board outline is not an approved mechanical constraint, and a similar board's
successful layout does not prove the target's electrical or physical function.
Never adopt a reference form factor that conflicts with the manager's explicit
constraints. No new human gate is introduced; retain existing G0/M1/M2/M3/M6
and mechanical-anchor approvals.

## References

- [Component selection](component-selection.md)
- [PCB technology baseline](../../../kicad-scene/references/pcb-baseline.md)
- [Reference catalog and agent retrieval workflow](https://github.com/Sovichea/kicad-scene-reference/blob/main/docs/AGENT-RETRIEVAL.md)
