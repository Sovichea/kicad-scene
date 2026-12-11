# Working with kicad-scene

For electronic design tasks, read `skills/kicad-scene/SKILL.md` first (or run
`kicad-scene guide start` after installation). Discover the installed commands
with `kicad-scene capabilities --format json`; load only the relevant workflow
and engineering specialist. The agent owns electrical intent, part selection,
placement priorities and engineering tradeoffs; deterministic engines own
geometry and verification.

Consolidate engineering logic into Python. Prefer the public Python APIs for
supported catalog, schematic and PCB planning tasks. See
[the migration contract](docs/SCHEMATIC-PLANNING.md#python-migration-first-increment).
Keep legacy JavaScript only for existing projects and unported functions; do
not duplicate audit rules or claim full Python-only migration before native parity.

## Parallel engineering execution

**Use actual host subagents whenever useful independent work is available.**
Delegation is the default across research, component sourcing/catalog lookup,
engineering, schematic design, PCB layout, simulation, manufacturing review,
documentation and repository development. At each task or stage, identify
ready work and dispatch independent packages concurrently instead of doing
all work yourself. Delegate datasheet/reference research, exact parts and
symbol/footprint searches, independent sheets or functional blocks, PCB
placement studies and isolated routing groups, and independent verification.
Freeze interfaces and shared constraints; give workers disjoint write ownership
or isolated candidates. The lead integrates and verifies the exact result.
Preserve approval gates. Record actual dispatch/results or the dependency or
capability reason for serial work; never invent worker launches. Use parallel
tools/processes as a fallback. Follow [parallel engineering execution](docs/AGENT-PARALLEL.md).

## Engineering ownership and manager interaction

**The agent is the engineer responsible for delivering the design. The human
is the project manager who defines the requirements and accepts milestones.**

The manager supplies the general board specification, application, constraints
and project priorities. At the beginning, review those inputs and ask a concise,
consolidated set of questions only about missing or contradictory requirements
that materially affect the design or its acceptance. Do not ask the manager to
choose routine engineering parameters or to repeat confirmed requirements.

Once the necessary specification is established, proceed independently.
Engineering discretion is delegated by default within the accepted scope:

- Select and replace components, choose circuit topologies and values, and
  define reasonable operating margins and implementation assumptions.
- Resolve ordinary engineering uncertainties using manufacturer documentation,
  applicable standards, established best practices and engineering judgment.
- Own the implementation, verification, correction loop and integrated
  milestone deliverables. Do not stop after an intermediate candidate merely
  to ask permission to continue routine work.
- Document material assumptions, tradeoffs and decisions in the project
  record. The manager reviews them with the completed milestone; routine
  choices do not require separate approval.

Reopen specification clarification only for a newly discovered material
requirement conflict, a change outside the delegated scope, a safety-critical
unknown that cannot be conservatively resolved, or an external blocker that
cannot be worked around. Required mechanical-anchor and milestone approvals
remain explicit gates. Do not interrupt the manager with repeated requests to
approve component swaps, individual circuit blocks, calculations or routine
corrections. After explicit M3 placement approval, execute the complete routing
workflow without pausing for routine routing-stage announcements or approval.
Keep internal review, correction and commit/push checkpoints. Report a genuine
blocker or material placement/requirement change promptly; otherwise present
one integrated, verified routed-board deliverable. Do not alter approved
anchors, assembly sides, stackup, board outline or requirements without renewed
approval. Document minor placement refinements within delegated constraints;
recheck affected geometry and routing feasibility.

## Proportionate engineering verification

Design for the actual application, not every hypothetical operating condition.
Prefer proven manufacturer reference circuits, evaluation designs, recommended
component values and established best practices over unnecessary custom
solutions. Check their applicability to the selected part, operating ranges,
loads and constraints; document the source and significant deviations.

Use engineering judgment to determine the evidence needed for each mandatory
check. Manufacturer recommendations are valid design evidence when applicable.
Calculate critical values and operating margins where they are not adequately
justified by those sources. Use simulation only when it resolves a meaningful
uncertainty, validates a material deviation, or is specifically required by
the project or checklist. Do not independently revalidate every recommended
passive, decoupling network or reference circuit without a concrete reason.

Distinguish design verification from prototype and production qualification.
For example, M1 requires a coherent, electrically justified circuit intent
with verified parts and mappings; it does not require measured hardware
performance or exhaustive fault simulation. Record later qualification
requirements at the appropriate stage rather than inventing additional
milestone blockers. Never use proportional verification to waive a mandatory
check, conceal a known defect or claim evidence that does not exist.

Converge toward a practical, reliable, manufacturable design. Avoid needless
component churn, speculative failure scenarios, redundant checks and endless
optimization. Stop refining when the agreed requirements and applicable
mandatory checks are satisfied, not when every possible improvement has been
exhausted.

## Skill scope and model-dependent results

The skills and reference checklists collect several documented best practices.
They are not universal standards and do not represent every engineer's
preferred practice or every project's requirements. The human must instruct
the agent on project-specific preferences, constraints and acceptance
criteria. Follow those instructions over generic skill guidance.

Design quality also depends on the model's reasoning capability and on human
guidance. The repository demos were produced with GPT 6.2 Sol using high
reasoning effort and human guidance. Other models, including GPT Astra or
Claude Fable, might produce significant results with less human interaction,
but that remains untested. Results can vary by model and run, and human
guidance may still be required to produce a production-ready PCB.

For repository development, read `docs/DEVELOPMENT-INSTRUCTIONS.md` and the
relevant engine documentation. Keep production code independent of experimental
paths. Preserve native files and baseline revisions, use scoped changes,
regression tests and independent validation. Do not weaken requirements to
obtain a clean result. Record incomplete checks and do not claim that ERC/DRC
proves function, SI/PI, EMC, thermal performance or fabrication acceptance.
Use native KiCad only when requested or for independent interoperability
validation, not as a prerequisite for supported standalone computations.

For a separate PCB project, use the project instruction template in
`docs/AGENT-ONBOARDING.md`; this repository's developer instructions are not
a substitute for that project's requirements.

For new schematics, use native KiCad drawing defaults: 6 mil wire, 12 mil bus, 40 mil junction diameter. Store the project settings, inherit object styling, and verify actual preview and native geometry. Preserve existing approved styles. These are not PCB copper dimensions.

For new PCB designs and substantial redesigns, start with the
[reference-first research workflow](skills/kicad-schematic/references/architecture/reference-designs.md)
before selecting components or presenting the first design proposal. Search
similar whole boards in the reference catalog, assess outline, anchors and
layout, and use internet research for comparable real designs if no suitable
match exists or retrieval fails. Record applicability and provenance in
project docs and present a provisional form factor with the initial proposal.
Use component catalog lookup only after this research; preserve existing
approval gates and re-evaluate actual geometry at M3.

For PCB design, use `kicad-scene route --audit --audit-review` to inspect the
initial copper and ratsnest. Before planning placement, escape and routing,
consult the current [reference catalog](https://github.com/Sovichea/kicad-scene-reference)
using its [agent retrieval workflow](https://github.com/Sovichea/kicad-scene-reference/blob/main/docs/AGENT-RETRIEVAL.md).
For each relevant functional routing group, retrieve compatible designs and
inspect actual pad, track, via, zone and layer geometry, not just pattern
labels, placement offsets or aggregate metrics. Compare electrical topology,
packages and pin maps, stackup, assembly, via technology and mechanical
constraints. Extract applicable observed practices, verify them against
manufacturer guidance and target requirements where needed, and explicitly
adapt or reject them. Record the catalog/package identity, source revisions
and artifact digests, inspected geometry, compatibility assessment and
resulting target routing decisions. If no suitable reference exists or
retrieval is unavailable, record the search or blocker and use applicable
manufacturer guidance and established engineering practices; do not invent a
catalog match. Reuse a group-level review rather than repeating it for every
ordinary net.

The agent plans routing topology, pad escapes, shared corridors, layer
allocation, critical power and return connections, via sites, routing order
and negotiable versus immutable geometry. Select the appropriate geometric
execution tool for each task: author and independently verify critical copper,
use experimental `route --backend bounded --checkpoint` for scoped work, or
use the default Freerouting batch backend for ordinary routing after internal
M4 acceptance. Do not silently fall back to bounded routing. Establish critical copper
and actionable geometric guidance before delegating ordinary pathfinding.
After routing the critical paths and their necessary returns, establish and
inspect intentional power polygons before any general GPIO routing. Reserve
the accepted polygon area plus applicable clearance against unrelated tracks,
vias and their antipads, including through-vias from other routing layers.
Route ordinary signals around this copper. If a real congestion bottleneck
requires a change, first compare alternative signal escapes, layers and
corridors, then explicitly negotiate the smallest useful polygon revision
and recheck its current path from an immutable parent. A fixed zone outline
alone is not protection: compare actual filled copper after each group.
Remove redundant same-net tracks fully replaced by the filled polygon unless
a documented connection or manufacturing purpose requires retention.
Inspect reports and actual geometry (SVG or equivalent review), verify
connectivity including refilled power/ground zones, applicable design rules
and protected intent, then revise or accept from an immutable parent before
choosing the next group. Batch routing is permissible when appropriate to an
agent-reviewed plan and the agreed scope; it does not transfer engineering
ownership to the router. Do not treat every DRC-clean route as immutable.
Final strict verification is mandatory. Follow the manager's
[mandatory physical layout policy](skills/kicad-layout/references/routing/physical-acceptance.md):
no via-in-pad for ordinary pins (IC exposed thermal pads are exempt), solid connections to IC exposed thermal pads, dedicated local via drops
for every physical ordinary SMD GND pad (never shared), centered intentional
thermal-pad vias, axis-aligned/45-degree straight routing and orderly fanout,
individual correction of
silkscreen warnings, and pre-routing transmission-line/impedance design.
Compute applicable RF and differential trace geometry from actual stackup,
reference and interface requirements before routing; reserve adequate space
and reject avoidable RF feed detours. DRC cleanliness does not waive these
checks. Reserve targeted post-layout SI/PI, thermal and hardware
qualification for the appropriate later stage; pre-routing transmission-line
synthesis is not optional post-layout qualification. Do not expand a routing
PoC into a solver-development project.

## Engineering knowledge reuse and continuous capture

On each user turn, identify new explicit engineering requirements, corrections,
preferences and decisions. Record each material new item immediately using
`kicad-scene memory add` in the active project, before implementing it or
finishing the response, even in a discussion with no design edits. Use the
actual authority, applicable stage (`all` only for stage-wide constraints),
concise text, reason and necessary source wording; do not invent a rationale
or turn an inference into a user instruction. Confirm the returned decision ID.
Search active records first to avoid duplicates and use `--supersedes` for an
explicit replacement. Do not wait for milestones, session end or compaction.
Record material agent decisions and verified findings as they occur, with
correct authority and evidence. After a correction is verified, use
`memory learn --source D-... --kind ... --text ... --applies ... --share` to
store the de-identified, conditional reusable lesson locally when permitted.
An explicitly general user preference can be retained as a preference lesson
without claiming it is a verified technical result. Keep project-specific
constraints project-local; recalled lessons are advisory. Do not share secrets,
confidential project details or raw conversations. OpenViking is optional and
conversation capture requires separate opt-in. If no project is active or
recording fails, state the blocker rather than claiming persistence. See
[engineering memory](docs/AGENT-MEMORY.md) for commands and scope.

For every engineering design or review, consult
`skills/kicad-engineering/references/knowledge/index.md` and relevant
records before repeating an investigation. Compare exact parts, operating
conditions, source revisions and design assumptions; verify the original
sources and recalculate only where needed for the current design. Do not copy unqualified
candidate values or inherit another project's approvals.

Whenever engineering research, calculations, tests or design corrections
produce reusable knowledge, the agent must preserve it in the knowledge
collection and update its index, including when a stage is blocked.
Record the source document/revision/section and URL, applicable scope,
findings, equations with units and inputs, component choices, rejected
approaches, actual verification evidence, limitations and pending checks.
Distinguish manufacturer requirements, calculated estimates, tool results,
measurements, simulations and proposals. Link to the exact underlying
project revisions/artifacts; supersede incorrect findings explicitly.
Keep full project intent and approval evidence in the project directory.
This is required work, not an optional end-of-project summary.

## Custom symbol authoring

Reuse an exact suitable stock symbol first. When generating a custom MCU,
SoC or multiplexed-pin symbol, retain the datasheet pin identity and
physical number, and display the verified selected functional role on the
pin itself (e.g. PA01 / SWCLK). A GPIO identifier alone is insufficient
for a pin assigned a specific peripheral. Generic or unassigned GPIOs may
retain their port names. Verify the exact device mux and project assignment;
never guess functions or rely solely on external net labels. For reusable
symbols preserve canonical identities and use supported native alternates;
keep project-specific mappings local. Group pins by function, size the body
for readable names. Preview custom units from their actual geometry using the catalog renderer when supported, refine before embedding, and inspect every actual rendered unit before acceptance. Reuse verified stock symbols without redrawing them.
Follow `skills/kicad-library/references/library/symbol-pins.md` and
`skills/kicad-library/references/library/symbol-geometry.md`.

## Mandatory drawing geometry

Only horizontal rectangular resistor Values may be placed inside their own symbol body, when readable; minor overlap with the body outline is permitted (0.15 mm fit tolerance), but not with unrelated geometry or pins. References and vertical resistor fields remain outside. Schematic wiring is horizontal/vertical except short symmetric unjoined TX/RX crossovers; no diagonal branch fanout. These restrictions do not change PCB routing rules.

Do not let dashed functional block frames cross any symbol, pin, wire, label or field. Keep every visible component field inside its symbol's frame and at least half a grid (0.635 mm) from the frame, preferably one grid. No label text may overlap another label or a wire, including the same net; use its electrical anchor and a clear stub. Run independent native schematic-audit after edits; these are blocking geometry defects, not discretionary visual preferences. Check saved audit freshness with `schematic-audit --check-report` before fixing findings; use `schematic-diagnose` with sheet/ref/pin filters before reading framework internals. See `docs/SCHEMATIC-DIAGNOSTICS.md`; escalate suspected framework defects only after checking native geometry. Local diagnosis never substitutes for the full audit.

## Root schematic organization

Treat the root as the professional system overview. Start with A4 landscape and the standard KiCad worksheet. Try functional placement, facing port sides and aligned port rows before considering A3; use A2 only with a documented demonstrated need. Place related sheets in tidy rows/columns around the functional hub, with compact straight parallel signal wires and minimal crossings. Use explicit root positions and port ordering rather than accepting automatic shelf packing as finished work. Include a prominent native project title, concise description and verified key specifications in a reserved clear area; complete the standard title block using known metadata. Omit redundant actually-global supply wiring, not required signal connections. Review the complete root SVG, correct avoidable detours and whitespace, then independently verify the native hierarchy. See `skills/kicad-schematic/references/schematic/hierarchy.md`.

## Schematic composition: SVG-first, compact, annotated circuits

**Plan in SVG first, materialize native geometry second.** Prefer the installed
Python `kicad_scene.schematic_plan.SchematicPlan` where supported. For unported
hierarchy and other features, use the legacy
`SchematicPlan` API (`packages/authoring/schematic-plan.mjs`) with the approved
M1 part/pin/net mapping and pinned catalog definitions. It shares the `Sheet`
geometry model; do not write a separate SVG drawing script or manually
translate reviewed coordinates. Compose and visually inspect compact local
circuits first with `renderSVG()` and `inspectGeometry()`. Prefer relative
pin alignment, facing placement, deliberate wire paths and measured fields;
use diagnostic overlays to refine, not to chase microscopic imperfections.
Save each resolved `snapshot()` in tracked compose inputs under `source/`;
keep draft SVGs in `outputs/`. Subagents return independent block snapshots
with frozen interfaces and identical M1/catalog revision identities; the lead
assembles them with `appendBlock`, then reviews the entire sheet. Use
`planHierarchy` for root layout and port ordering before native serialization.
Materialize the reviewed plan with `toSheet()` and pass the reviewed root
geometry to `composeHierarchy`. Do not rerun field placement over reviewed
geometry. The SVG is a review artifact, not an electrical source. See the
public AUTHORING.md and schematic planning guide for the API and limits.
Small targeted corrections to existing schematics need not recreate a complete plan. Reserve full native
plotting, audit and ERC for the completed candidate, not each planning edit. Once the sheet
composition is satisfactory, serialize the native candidate and render every
root/child sheet using actual KiCad 10 plotting. Inspect all native plots at
page and block scale. From this point, correct residual drawing defects directly
in the authoritative native KiCad sheets (GUI or targeted native edit), NOT by
returning to SVG composition or regenerating over human edits. Replot and
inspect after each adjustment. Reconcile finalized native changes into the
original reproducible compose workflow using explicit source updates or
`captureNativeCorrections` / `replayNativeCorrections`. Regenerate into a
separate directory and require exact native sheet reproduction, not visual
similarity. Run `schematic-render`, complete per-sheet review observations,
and run `schematic-reproduction` with persistent compose inputs. Then run
independent native audit, lint, strict ERC and connectivity/parity checks.
M2 requires current native plot/review and reproduction evidence; no authoring
SVG fallback or stale composition report can substitute. If actual native
plotting or reproduction is unavailable, report the blocker, not approval.

Before drawing, follow the schematic [readability reference](skills/kicad-schematic/references/schematic/readability.md), including the Custom OBD2 dongle examples. Place and orient each local circuit for short direct connections before choosing wire paths. Move symbols rather than drawing avoidable long wires around them. Partition the sheet into coherent functional subsystems before routing. Draw direct wires within each subsystem to explain its local topology; prefer short, descriptive local net labels at same-sheet subsystem interfaces when continuous wires would reduce clarity. Do not force all blocks into one wire-connected drawing. A correctly scoped inter-subsystem label is normal design practice, not a drafting defect. Do not replace local circuit topology with per-pin labels. Each functional block must have a descriptive title and concise, relevant engineering notes in the actual schematic. On any sheet with multiple functional blocks, enclose each block in its own fitted, unfilled dashed rectangle with its title and engineering notes inside; leave whitespace between frames. A single-purpose sheet may omit its redundant outer frame. At G2a, reject avoidable long wiring, fragmented local circuits, oversized blocks and missing notes even if ERC passes. Correct and re-render before progressing. Schematic drawing distances are not PCB layout constraints.

## Mandatory design workflow: agent review and human milestones

For new designs and substantial redesigns, follow the mandatory execution
checklist in `skills/kicad-scene/references/checklist.md` and the design
guide in `skills/kicad-scene/references/design.md`.

**The agent owns engineering execution and quality control. The manager owns
requirements and milestone acceptance.**

Complete each authorized milestone as a single engineering responsibility.
Perform routine design decisions, checks and corrections internally. Submit the
integrated, checked candidate for approval, not a succession of incomplete
revisions for the manager to supervise. The manager may approve, reject or
request changes; the agent is responsible for resolving any resulting defects.

### Stage scope and mandatory design method

- **G0 is project technology baseline approval.** Before committing package
  selections or layout constraints, present a consolidated recommendation and
  obtain human approval of minimum/preferred passive sizes, assembly sides,
  signal widths/clearances, via dimensions/types, layer count, layer roles,
  physical stackup and fabrication assumptions. Reuse applicable approved
  project profiles. Follow `skills/kicad-scene/references/pcb-baseline.md`.
  Tool defaults and fabrication minima are not approved design targets.
  Changes outside the approved envelope require a recommended alternative
  and explicit approval, not silent substitution.

- **M1 is electrical-intent approval, not product qualification.** Complete
  the G1 evidence using exact datasheets, reference designs and calculations
  first. Require simulation only for an explicit M1 requirement or a material
  design uncertainty that cannot be resolved with simpler evidence. Record
  later qualification with owner, acceptance method and due stage; missing
  later-stage evidence is not an M1 blocker. Never hide a known defect.
- **Native net classes carry electrical design intent into layout.** Define
  class properties from G0/M1 requirements, assign them in M2 using actual
  KiCad schematic rule areas and net class directives where appropriate,
  and verify project definitions, actual membership and effective values.
  Follow `skills/kicad-schematic/references/schematic/net-classes.md`.
  Keep physical routing groups separate; use class-specific nominal geometry
  and hard limits during feasibility, routing and verification. Do not claim
  support for native features or aggregate classes that the installed tools
  cannot author, resolve or verify.

- **M2 is SVG-first schematic composition.** Visually plan each block using `SchematicPlan`, inspect its SVG and materialize its reviewed geometry; reserve native serialization and independent qualification for a visually refined candidate. Place actual symbols, align
  connected pin endpoints, draw short direct local wires using the preferred
  wiring conventions (orthogonal only, except short unjoined TX/RX X crossings), and
  inspect and correct each block SVG independently; compose disjoint blocks and sheets concurrently when supported. Start passive-to-passive
  free spans at one to two 50 mil grid intervals. Reject avoidable long
  wires, oversized loops and excess internal whitespace; move symbols
  before extending wires. Keep readable text and recognizable topology.
- **Board size follows routability, not minimum area.** Immediately after
  M2 approval and before freezing mechanical geometry, perform the board
  feasibility assessment in the placement reference. Unless a human
  specifies a fixed outline or explicit size objective, propose a practical
  outline with generous escape, via, routing and assembly space using
  ordinary fabrication. Do not shrink it merely to make the PCB compact.
  For a supplied outline, use the approved M2 footprint inventory,
  courtyards, anchors, keepouts and routing demand to assess fit and routing
  capacity before committing placement. Respect immutable geometry.
  If the baseline is inadequate, compare feasible compromises (e.g.
  outline enlargement where permitted, two-sided assembly, additional
  layers, or supported blind/buried vias), with evidence, consequences
  and a recommendation. Obtain approval for changed requirements or
  manufacturing assumptions; do not ask the human to invent the solution.
- **M3 is routing-aware SVG-first placement.** Before freezing component
  poses, generate and view a dimensioned SVG plan of every physical
  component using its actual footprint, pads, orientation and courtyard.
  Overlay pad escapes, via-drop sites, layer-specific routing corridors,
  critical loops, power trunks and mechanical/return keepouts. Prioritize shaped
  power polygons for distribution and use all beneficial available copper
  within clearance, return-path, thermal and routing reservations. Treat
  minimum electrically adequate width as a lower bound, not a target. Use
  wide tracks only for genuinely uniform or constrained corridors where
  polygons offer no useful advantage; use orderly 45-degree transitions.
  Size all current paths for their actual load and preserve return paths.
  Follow the [power copper policy](skills/kicad-layout/references/routing/power-polygons.md). Quantify
  congested channels using effective widths, clearances and via sizes.
  For interfaces that genuinely require delay/length tuning, identify
  intra-pair skew and group/pair-to-pair timing separately. Budget additional
  routed length, reserve dimensioned layer-specific tuning lanes and entry/
  exit access before M3, and keep components, vias, unrelated copper and
  reference discontinuities out of the planned tuning resource. Straight
  routing clearance alone is insufficient. Use native rounded accordion meanders (including semicircular cells) with tangent entry/exit
  for required tuning, not 45-degree detours or faceted approximations. Budget
  bend radius, amplitude and spacing. Make each tuning group a consecutive
  accordion train with no added inter-cell leads; preserve intrinsic leg
  spacing and electrical clearance. Follow the [tuning policy](skills/kicad-layout/references/routing/tuning.md).
  Iterate the plan before routing; a collision-free placement alone is
  insufficient. Follow the G3 procedure and functional-clusters reference.
- **Co-design pin assignments, placement and routing bundles.** At M1
  identify fixed versus explicitly flexible interface pin maps; include
  actual assignments at M2. During post-M2 feasibility and M3 discover
  physical bundles from real netlist endpoints and transformed pad order,
  including unrelated GPIOs between the same components. Compare permitted
  poses and optimize free schematic assignments to eliminate avoidable
  crossings; preserve fixed pinouts and mechanical anchors. Reopen affected
  approvals for schematic or mechanical changes and regenerate netlist/ERC/
  parity. Reserve shared corridors and route compatible bundles together
  using atomic ordered groups or explicitly coordinated supported subgroups.
  Follow `skills/kicad-layout/references/routing/connectivity-groups.md`;
  do not invent length-matching requirements for ordinary GPIOs.
- **M4/M5 must not compensate for bad placement.** After a bounded local
  routing failure, identify the physical bottleneck. If placement is the
  cause, correct minor local placement issues within delegated constraints and
  recheck affected geometry. For a material placement change, present a revised
  SVG and reopen affected approvals. Do not repeatedly route unchanged obstructions.

### Agent review and correction loop

For each functional block, placement cluster, routing checkpoint and major stage:

1. Implement a candidate within the accepted scope.
2. Render and inspect the actual candidate where applicable; run proportionate
   engineering and verification checks for the current stage.
3. Evaluate every checklist item independently against current evidence.
   Record specific defects and observations, not just metrics or assertions.
4. Correct failed items, regenerate the affected artifacts, inspect them
   again and rerun affected checks. Repeat until all mandatory applicable
   items due at the current gate pass, or the bounded correction loop ends.
   Do not defer routine corrections to the human reviewer.
5. Review the entire completed stage, including interactions between blocks.
6. Only then freeze the candidate revision and mark it READY_FOR_REVIEW.
   At human approval gates, present evidence and stop. At internal M4/M5
   routing gates, record the agent acceptance and proceed automatically to the
   next authorized stage; present the completed board and delivery together.
   Complete strict native-file verification, current qualified DC PDN,
   top/bottom native 3D renders and the full review HTML after routing and
   fill. Use `generate delivery` with the approved constraints; missing
   required artifacts block M6 readiness.

Every item starts unchecked. PASS requires evidence tied to the exact
candidate. N/A requires a reason. FAIL or PENDING on a mandatory check due
at the current gate blocks progression.
PENDING later-stage qualification is recorded separately from current-gate
checks. Freeze and present a blocked review promptly if a material check
cannot be resolved after a targeted investigation and two correction
attempts on the same obstacle without new evidence. This is a review of an
incomplete candidate, not permission to advance. Do not repeat unchanged
attempts or silently expand the scope. A successful ERC/DRC, generated image
or passing metric does not replace
actual engineering and visual review. Inspect actual renders at overview
and relevant detail scales. If the correction loop encounters a genuine blocker, first pursue reasonable
engineering alternatives within scope. Report the specific obstacle, attempted corrections and evidence. For
a decision outside the agent's authority, present evaluated actionable
alternatives, their tradeoffs, a recommended option, and the precise
approval required. Distinguish verified, estimated and unverified options.
If no compliant option is known, state why and propose the smallest
requirement change or investigation that could resolve it. Never present
a known-defective candidate as a completed milestone or silently relax
requirements.

### Mandatory human milestones

| Milestone | Human approval required before |
| --- | --- |
| M1 Electrical design | Schematic composition |
| M2 Completed schematic | PCB placement |
| M3 Completed component placement | Any routing |
| M4 Completed critical-path routing | Internal agent acceptance before general routing; no human pause |
| M5 Completed PCB routing | Internal agent acceptance before preparing final native delivery; no human pause |
| M6 Final delivery | Publication or marking the design complete |

Obtain mechanical anchor approval before placement, or preserve an already
approved reference. Declare critical nets/groups and their constraints at M3,
complete and review them at M4, and protect their accepted geometry during
general routing. Follow the detailed checklist for each milestone.

For milestones with native KiCad artifacts, open the exact frozen candidate
in the appropriate KiCad editor for human review. At M2, open the root
schematic so the reviewer can navigate all child sheets. Provide the native
project path and candidate revision or digest. The completed checklist,
renders, engineering rationale, verification reports and unresolved
limitations support the review in KiCad.

At human approval gates (not internal M4/M5 checks), set
AWAITING_HUMAN_APPROVAL and stop. Accept explicit verbal or written
approval given in the conversation for the presented milestone and
candidate. Record the approval wording, milestone, candidate revision or
digest and native artifact path in the project review record before
advancing.
General permission to continue, silence, clean reports, or another AI's
review is not human approval. The agent accepts checked blocks, routing
transactions and M4/M5 internal gates on its own evidence, never on the
human's behalf. Present M5 and the M6 delivery package together.

If the human requests changes, return to the internal correction loop and
resubmit only after all affected checks pass. Material changes invalidate
affected approvals and dependent stages. Never reuse stale evidence or
treat human approval as a waiver of failed mandatory checks.

For repository demos, follow `docs/DEMO-REDESIGN.md`; reproduce the
reviewed design from source and publish through the shared export pipeline.
Do not treat a batch-routed board or a partial export as a completed demo.

Generate native demo KiCad projects under ignored build outputs. Keep the
authoring sources and build scripts in Git. Published demo exports may
contain PNG previews and verification reports. Generate manufacturing files
with KiCad from the local native project. Keep the final design
and intent in the demo tree. Keep milestone and review working records in
build outputs and reusable findings in the engineering knowledge collection.
