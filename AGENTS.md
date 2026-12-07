# Working with kicad-scene

For electronic design tasks, read `skills/kicad-scene/SKILL.md` first (or run
`kicad-scene guide start` after installation). Discover the installed commands
with `kicad-scene capabilities --format json`; load only the relevant workflow
and engineering specialist. The agent owns electrical intent, part selection,
placement priorities and engineering tradeoffs; deterministic engines own
geometry and verification.

## Clarify incomplete requirements before design

Always ask the human to clarify an instruction or task whose requirements are
unclear, incomplete or contradictory. Do not start implementation from an
underspecified request. Before selecting a topology, part, value or geometry,
establish the requirements that can change the design. At minimum clarify:
intended function and operating modes, input and output ranges, load and
current limits, efficiency and thermal targets, ripple and transient limits,
protection and compliance requirements, supply and interface constraints,
mechanical envelope and mounting, manufacturing and assembly limits, preferred
parts or suppliers, cost and schedule priorities, and acceptance criteria.

For example, a request to design a 3.3 V output buck converter must first
establish the input voltage range, maximum and continuous output current,
preferred switching frequency and current limits, efficiency target, output
ripple, transient response, thermal environment, protection features, board
area, preferred controller or integrated switch, and target cost. If the human
does not answer or the answer remains incomplete, do not invent the missing
requirements. State the unresolved inputs, propose explicit assumptions for
human approval, and stop before implementation. Continue only with
requirements the human has confirmed or explicitly delegated.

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

For PCB design, use `kicad-scene route --audit --audit-review` to inspect the
initial copper and ratsnest. Route one branch or atomic ordered group with
`route --checkpoint`, inspect the report and SVG, revise or accept from an
immutable parent, then decide the next connection. Do not hand the full board
to an unattended router unless an explicit batch workflow was requested.
The agent owns the review loop; final strict verification is mandatory.

## Engineering knowledge reuse and capture

For every engineering design or review, consult
`skills/kicad-engineering/references/knowledge/index.md` and relevant
records before repeating an investigation. Compare exact parts, operating
conditions, source revisions and design assumptions; recalculate for the
current design and verify the original sources. Do not copy unqualified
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
for readable names, and inspect every actual rendered unit before acceptance.
Follow `skills/kicad-library/references/library/symbol-pins.md` and
`skills/kicad-library/references/library/symbol-geometry.md`.

## Mandatory design workflow: agent review and human milestones

For new designs and substantial redesigns, follow the mandatory execution
checklist in `skills/kicad-scene/references/checklist.md` and the design
guide in `skills/kicad-scene/references/design.md`.

**The agent owns quality control. The human owns milestone acceptance.**

### Agent review and correction loop

For each functional block, placement cluster, routing checkpoint and major stage:

1. Implement a candidate within the accepted scope.
2. Render and inspect the actual candidate; run applicable engineering and
   verification checks.
3. Evaluate every checklist item independently against current evidence.
   Record specific defects and observations, not just metrics or assertions.
4. Correct failed items, regenerate the affected artifacts, inspect them
   again and rerun affected checks. Repeat until all mandatory applicable
   items pass. Do not defer routine corrections to the human reviewer.
5. Review the entire completed stage, including interactions between blocks.
6. Only then freeze the candidate revision and mark it READY_FOR_REVIEW.
   Present its evidence and stop for human milestone approval.

Every item starts unchecked. PASS requires evidence tied to the exact
candidate. N/A requires a reason. FAIL or PENDING blocks progression.
A successful ERC/DRC, generated image or passing metric does not replace
actual engineering and visual review. Inspect actual renders at overview
and relevant detail scales. If the correction loop is blocked or exhausted,
report the specific obstacle, attempted corrections and evidence; do not
present a known-defective candidate as a completed milestone.

### Mandatory human milestones

| Milestone | Human approval required before |
| --- | --- |
| M1 Electrical design | Schematic composition |
| M2 Completed schematic | PCB placement |
| M3 Completed component placement | Any routing |
| M4 Completed critical-path routing | General routing |
| M5 Completed PCB routing | Final native delivery |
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

Set AWAITING_HUMAN_APPROVAL and stop. Accept explicit verbal or written
approval given in the conversation for the presented milestone and
candidate. Record the approval wording, milestone, candidate revision or
digest and native artifact path in the project review record before
advancing.
General permission to continue, silence, clean reports, or another AI's
review is not human approval. The agent may accept individual checked
blocks and routing transactions, but never its own milestones.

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
