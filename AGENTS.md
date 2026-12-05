# Working with kicad-scene

For electronic design tasks, read `skills/kicad-scene/SKILL.md` first (or run
`kicad-scene guide start` after installation). Discover the installed commands
with `kicad-scene capabilities --format json`; load only the relevant workflow
and engineering specialist. The agent owns electrical intent, part selection,
placement priorities and engineering tradeoffs; deterministic engines own
geometry and verification.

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

For new designs and substantial redesigns, follow the mandatory execution
checklist in `skills/kicad-scene/references/checklist.md`. Maintain an evidence
record; stop and obtain explicit human approval of each milestone revision:
electrical design, completed schematic, placement, critical-path routing,
completed routing and final delivery. The agent reviews individual blocks
and route transactions; it cannot approve its own milestones. General
permission to continue is not milestone approval. Follow the stage acceptance gates
in `skills/kicad-scene/references/design.md`: review actual schematic
renders before placement, review engineering placement before routing,
and record each checkpoint decision before selecting the next connection.
For repository demos, follow `docs/DEMO-REDESIGN.md`; reproduce the
reviewed design from source and publish through the shared export pipeline.
Do not treat a batch-routed board or a partial export as a completed demo.
