# Stage-aware context and engineering memory

## Normal operation (no additional service)

`kicad-scene new BOARD --start` creates a stable project ID, Git-tracked
`docs/workflow.json`, and a small AGENTS.md. Existing projects: update the
installation, then `kicad-scene context --refresh`. A legacy project's workflow
starts at G0 unless records are supplied; never infer approval from old files.
Modified legacy AGENTS.md bodies are preserved rather than guessed at.

On each session start or after compaction, run `kicad-scene workflow instructions`.
It returns only current-stage guidance, bounded active decisions and up to three
matching local advisory lessons (maximum 2,000 characters for lessons). `workflow
status` reports the recorded milestone and stale evidence; `workflow instructions
--checklist` reads the exact current gate, not the full manual. Common checklist
operating rules still apply. `workflow next` is read-only. The full documentation
is still in the kit, not in the initial prompt. `workflow checkpoint --summary
"..." --next "..." --blocker "..."` saves progress without accepting a gate.

Record completion only after running the actual required checks and obtaining
actual user approval where required. Example, after G0 checks and approval:

```sh
kicad-scene workflow complete G0 --revision <reviewed-candidate-id> --evidence docs/g0-review.md --approval "<actual user approval wording>"
```

`docs/reference-research.md` is also required for G0. M4/M5 are internal gates;
no `--approval`. The command checks stage order, evidence existence and hashes,
and requires approval wording at human gates. It cannot authenticate a user's
message or infer electrical correctness, and does not run design checks.
At M2, first pass `schematic-audit` against the actual native root and save `docs/schematic-audit.json`; `workflow complete M2` also requires `--schematic source/board.kicad_pro`. See [manufacturer-led composition](SCHEMATIC-REFERENCES.md).

`workflow reopen M2 --reason "Changed approved reset circuit"` invalidates M2
and all downstream acceptance records; history is retained. Commit these records
alongside checked designs. Use one writer per project; Git merge conflicts in
workflow state require manual review. Never fabricate records or skip gates.

## Corrections and continuous learning

Memory recording is a per-turn engineering responsibility, not an end-of-session
summary. On each user message, identify material new requirements, corrections,
preferences or decisions. Search for existing records and persist each new item
before design edits or the final response, even when the turn is discussion only.
Confirm the returned decision ID. Use the current stage or `all` for an instruction
that applies across stages; distinguish project-only scope from a general preference.
Use `--authority user` only for explicit user wording, `agent` for agent decisions,
and `verified` for actual checked findings. If no reason was stated, say so rather
than inventing one. Store only necessary wording and evidence; omit secrets and
confidential transcripts. Record significant engineering decisions or findings as
they occur, not only at gate acceptance. If storage fails or no active project
exists, report that limitation; do not claim the item was saved.

Record the actual correction before changing source or replying:

```sh
kicad-scene memory add --kind correction --stage M3 --authority user --text "Place U.FL on top edge" --reason "Avoid header interference" --source "Move the U.FL to the top edge so the cable clears the headers" --entity U.FL --entity headers
```

The command returns an ID such as `D-...`. Use `--supersedes D-...` when a newer
explicit instruction replaces it. An agent inference cannot supersede user
authority. `memory decisions --history` retains the audit trail. Use `memory
search "antenna placement"` before modifying placement. Store only necessary
engineering wording; keep secrets and confidential transcripts out of Git.

Once a correction is verified, distill its generalizable part as a separate
local lesson in the same working turn, when local cross-project storage is
permitted. An explicitly general user preference may be recorded as a preference
lesson immediately, without asserting technical verification. Do not promote
project-only choices or unverified engineering conclusions. Use a concise,
de-identified lesson and applicability conditions:

```sh
kicad-scene memory learn --source D-... --kind engineering --text "Prefer accessible board-edge U.FL placement; check cable exit and header clearance" --applies "When connector and RF layout allow; verify mechanical fit and mating clearance" --entity U.FL --entity headers --share
kicad-scene knowledge search "U.FL connector headers" --limit 5
```

`--share` explicitly permits local cross-project storage (not network transfer).
Use de-identified, conditional lessons only, not project names, coordinates,
secrets or full conversation. Native lessons are advisory and deduplicated by
normalized text/applicability. Tool procedures are bound to the provisioned kit
fingerprint; obsolete procedures are not returned after kit changes. Exact
keyword retrieval is built in, along with searchable current framework recipes.
`knowledge retire L-... --reason "..."` stops returning a bad lesson without
silently deleting history. Store lives in `~/.kicad-scene/memory/lessons/` or
`KICAD_SCENE_MEMORY_HOME`. This is not automatic conversation extraction; the
agent records structured lessons explicitly. Human decisions remain project-local.

## Optional OpenViking

Use the upstream OpenViking server, models and agent integration. No service or
model is installed by default. Install/configure it using its official guides:

- https://docs.openviking.ai/en/getting-started/02-quickstart
- https://docs.openviking.ai/en/agent-integrations/10-opencode
- https://docs.openviking.ai/en/configuration/02-client
- https://docs.openviking.ai/en/guides/10-prompt-guide

OpenCode 2.0.15+ is required by the current plugin; OpenCode 1.x uses the upstream
pinned 2026.11.26 release. Follow upstream instructions for Codex and Claude Code
and approve their hooks as applicable. Configure the upstream `ov` CLI and plugin
for the same server, account and user on every agent. Verify the server, embedding
and extraction model configuration using upstream diagnostics. Prefer a local
server and local models for confidential designs. Model providers may see data.

In a project, opt in explicitly:

```sh
kicad-scene memory openviking enable
# Only if you consent to sending conversation turns to your configured service:
kicad-scene memory openviking enable --capture
kicad-scene memory status
kicad-scene start
```

A tracked `.openviking/config.json` pins the stable peer ID and disables recall
and capture by default. Machine-local `.openviking/config.local.json` holds
consent, is ignored by Git, and preserves other local settings. The managed
launcher sets documented OpenViking environment variables for actor-only recall,
six results, capture consent and the peer. These bound item count, not tokens.
Other tools, manually launched agents, upstream overrides and server policies
may differ: inspect the upstream plugin doctor and test scope before sending
confidential data. Peer scopes are not tenant security boundaries. No API keys
are collected by kicad-scene. `memory openviking disable` disables future managed
recall/capture; it does not delete already stored remote data.

`kicad-scene memory openviking sync` explicitly imports managed public Markdown
only into a versioned user-private OpenViking resource. No design files, project
records or transcripts are uploaded by this command. Use the current version's
URI from the result when retrieving framework docs. Old resource versions may
remain on the server; the local kit and CLI are authoritative if a recalled
recipe disagrees. Generic OpenViking memories are advisory, never write approvals.

### Automatic cross-project engineering extraction

The upstream plugin handles automatic recall, capture, session commit and
extraction. For a self-managed server, an optional deployment schema is provided
in `docs/agent-context/openviking/engineering_experience.yaml`. Install it in
the server's configured `memory.custom_templates_dir` following the official
prompt guide (preserve existing custom templates); restart/reload as required.
It requests generalized, conditional engineering lessons in user-level memory
(`peer_enabled: false`), so later projects can retrieve them without sweeping
other peer-specific decisions. This is an extraction prompt, not a security
filter. Review outputs, use a dedicated account where appropriate, and do not
use with confidential discussions unless permitted. Do not automatically promote
server-generated candidates to authoritative native records. Native `memory add`
and `memory learn` remain the portable review mechanism.

Server/agent plugin compatibility, schema loading, actual automatic extraction,
recall scope, and token budgets must be qualified on a running installation.
No automated installation or global plugin configuration is attempted here.

## Qualification on a real agent installation

Measure the incremental context after the same blank agent initialization, not
the total context including system prompts and other MCP definitions. Record
actual tokenizer counts where available; byte counts are a separate proxy.
Run the same EFR32FG25 Wi-SUN Uno prompt with and without the adapter. Before
G0 research, confirm that the agent uses `workflow instructions`, searches the
reference catalog first and does not explore the framework checkout. During
placement, correct the U.FL position, record the reason and save a checkpoint.
Restart or switch agents; confirm the project-specific constraint remains active.
In a separate project with a new peer, verify that the general cable-clearance
lesson can be retrieved but the original top-edge constraint does not leak in.
Supersede the first decision and repeat. If using OpenViking, inspect the
actual peer and user-level extraction records, recall item counts and provider
configuration with upstream diagnostics; confirm the custom schema loaded.
Do not declare automatic learning qualified until these checks pass.
