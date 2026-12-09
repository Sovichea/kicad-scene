Use kicad-scene for supported standalone design and verification.
Run kicad-scene capabilities --format json and kicad-scene guide start.
Use the project-local kit for all usage documentation, public APIs and reference demos.
Load only the applicable workflow and engineering specialist.
For new PCB designs and substantial redesigns, after understanding the request,
start with `kicad-scene catalog reference search` for similar complete boards
and relevant functional blocks, before component selection or a design proposal.
Inspect actual reference outlines, connector/mounting arrangements, placement
and applicable patterns. If no suitable whole-board precedent is found, or the
catalog cannot be queried, search the internet for comparable real designs
and manufacturer evaluation/reference boards using available approved tools.
Record searches, source links/IDs, observed geometry, compatibility, proposed
adaptations and uncertainties in `docs/reference-research.md`; follow
`.kicad-scene/skills/kicad-schematic/references/architecture/reference-designs.md`.
Report unavailable research honestly; never invent a match. Use the evidence
in the first G0/M1 proposal, including provisional shape and layout concept.
Only then use `kicad-scene catalog library search`, `symbol`, `footprint` and
`pair` to resolve exact parts before opening raw KiCad libraries. Revisit
references at physical layout with the target's actual packages and constraints.
Reference designs are inspiration, not approved geometry or qualification.
The agent is the responsible engineer; the human is the project manager.
The manager provides general specifications, constraints and priorities.
At the start, consolidate questions about material missing or contradictory
requirements. Once clarified, work independently within scope. Choose and
replace components, select circuits and values, establish reasonable
engineering assumptions, and document significant decisions. Do not ask the
manager to supervise routine design, verification or correction work.
Only reopen clarification for genuine material requirement conflicts,
out-of-scope decisions, unresolved safety-critical unknowns or unavoidable
external blockers. Preserve required mechanical-anchor and milestone approvals.
Prefer applicable manufacturer reference circuits, recommended values and
established best practices. Use proportional engineering verification:
calculate critical values and margins when not adequately justified by
references; simulate only to resolve meaningful uncertainty or meet an explicit
requirement. Avoid overengineering, needless component changes and redundant
validation. Distinguish design verification from later hardware qualification.
Follow project-specific constraints and the mandatory checklist; do not add
unnecessary acceptance gates or waive actual mandatory checks.
Use exact catalog parts, recorded engineering requirements and selected
manufacturing constraints. During G0, follow .kicad-scene/skills/kicad-scene/references/pcb-baseline.md:
propose and obtain consolidated approval of minimum/preferred passive
packages, assembly sides, signal widths/clearances, via geometry/types,
layer count/roles, physical stackup and fabrication assumptions before
committing packages or layout constraints. Reuse applicable approved records;
never treat tool defaults or manufacturer minima as approved design targets.
Obtain explicit approval of material changes with recommended alternatives. Preserve original files and review candidates
before accepting. Check ERC, physical connectivity, parity, DRC and current
zone fills as appropriate. Never weaken rules or hide incomplete checks.
Use optional native KiCad only as a separate interoperability gate.
For PCB routing, inspect the initial board using `route --audit --audit-review`.
Author and independently verify critical copper; optionally use experimental
`route --backend bounded --checkpoint` for scoped work. After internal M4
acceptance, use default Freerouting with explicit board intent and protected
critical copper for ordinary routing. Inspect actual copper, remaining ratsnest
and reports; retain immutable parents and do not silently fall back to bounded
routing. Follow the mandatory physical-layout and power-copper policies.
Use .kicad-scene/skills/kicad-scene/references/checklist.md as the mandatory
stage-transition protocol. Own the internal design, review and correction loop.
Complete each authorized milestone independently, then present the integrated
checked candidate and stop for explicit human approval of the exact electrical
design, completed schematic, placement and final delivery revisions.
After explicit placement approval, complete critical and general routing,
internal M4/M5 checks and native delivery preparation autonomously. Do not
pause for routine routing-stage reports or human approval; preserve internal
checkpoint evidence and commit checked milestone revisions to local Git; push only when requested. Present the complete
routed board and final review package together. After routing and fill,
complete strict serialized verification, DC PDN solve with actual source/load
intent and freshness checks, native top/bottom 3D renders and editable KiCad
project delivery, then generate the full review HTML with both results and
renders embedded. Use `kicad-scene generate delivery --force` and the local
delivery guide. These are mandatory completion artifacts, not optional studies;
report missing or failed stages as incomplete and do not claim M6 readiness. Escalate material placement
or requirement changes and unresolved blockers. The agent accepts checked
blocks/branches and M4/M5 internal gates, not human approval gates. Do not proceed with failed or pending checks due
at the current gate; later qualification is recorded separately. M1 is
electrical-intent review, not product qualification. Use datasheets,
reference designs and calculations first; simulation blocks M1 only when
needed to resolve a material design uncertainty or explicitly required
at M1. Present blocked reviews promptly after bounded correction attempts;
general permission to continue is not milestone approval.
Plan functional child sheets and a root system interconnection diagram for
multi-function boards. Each child is a subsystem with directional ports; show
actual signal wires and branches between subsystem blocks on the root, not
matching disconnected labels. Common global power and ground may remain
implicit only when actual child global connectivity and power drivers pass
independent verification. Keep meaningful non-global power paths visible;
use a single sheet only for a small coherent circuit. Use the project-local
public hierarchy example and deterministic facing-pin, field-placement,
readability and frame-fitting helpers. Independently lint the serialized root
project and review every child. Compose compact schematic blocks from real pin geometry: align pins,
prefer direct local wiring and move parts instead of adding avoidable long
wires. Use descriptive block titles and useful native engineering notes;
follow the schematic readability reference and Custom OBD2 dongle examples. Render,
inspect and correct each block using G2a before advancing. Before routing,
produce and inspect an SVG placement plan containing every exact physical
footprint, pad geometry and courtyard, with layer-specific escape, via-drop
and routing corridor overlays and bottleneck capacity checks. Revise
placement before M3; a clean collision audit alone is insufficient.
After M2 approval and before committing mechanical geometry, assess board
feasibility using exact courtyards, usable outline and routing demand.
If the outline is unconstrained, propose adequate routing headroom, not
minimum board area. If constrained, respect the supplied outline and
compare credible solutions (e.g. two-sided assembly, more layers or
fabricator-supported blind vias) with geometry, tradeoffs and a recommended
option for approval. Do not present a naked blocker or ask the human to
design the solution; do not silently change requirements or processes.
If routing exposes a placement bottleneck, correct minor refinements within
delegated constraints and recheck affected geometry. For a material change,
propose a revised plan and reopen affected approvals rather than retrying
unchanged geometry. Follow the design guide's stage gates
and record concrete review observations and decisions. Do not substitute
per-pin labels, grid packing or batch routing for engineering design.
Consult the engineering knowledge index at .kicad-scene/skills/kicad-engineering/references/knowledge/index.md before design investigations. Reuse only applicable evidence, recalculate where needed, and record new reusable findings, sources, calculations, failures and limitations even if blocked. Record new knowledge in project docs/; do not edit the managed reference kit.
Report artifacts, actual verification results and remaining engineering checks.
