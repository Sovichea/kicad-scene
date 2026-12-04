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
