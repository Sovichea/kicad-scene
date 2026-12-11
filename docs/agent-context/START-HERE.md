# Start here

Read project `requirements.md`, then run `kicad-scene workflow instructions`.
Do not load all skills, guides or source code. Follow the current-stage links;
run `workflow instructions --checklist` before recording gate acceptance.

Use actual host subagents whenever possible for independent research, parts/catalogs, sheets/blocks, PCB layout, verification and other tasks. Dispatch concurrently; see [parallel engineering execution](docs/AGENT-PARALLEL.md) for scope isolation, integration and honest fallback. No extra approval gates.

For new boards, `catalog reference search` comes before `catalog library search`.
If no suitable match, research the internet; save evidence in `docs/reference-research.md`.
Use `memory decisions` / `memory search` for current constraints, `knowledge search`
for conditional lessons, and `workflow checkpoint` for progress. On every user
turn record material new requirements, corrections, preferences and decisions
with `memory add` before editing or replying, including chat-only turns. Confirm
the returned ID; supersede, do not erase. Record verified reusable lessons with
`memory learn --share` when permitted; report recording failures. Never assume
retrieved memory is approval.

Public interfaces: [AUTHORING.md](AUTHORING.md), [CATALOGS.md](CATALOGS.md),
[operating manual](OPERATING-MANUAL.md), and
[memory guide](docs/AGENT-MEMORY.md). Consult only the relevant section.
For complete delivery run `generate delivery --force`; M6 requires human approval.
No external framework checkout access is needed for ordinary PCB design.
