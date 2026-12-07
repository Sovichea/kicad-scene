# Persistent engineering knowledge architecture

Status: proposed, architecture-only branch. No server, integration code, CLI
commands, automatic capture hooks, provider dependencies or optimization
pipeline have been implemented. This proposal does not change the current
engineering workflow, installed skill suite or production engine.

## Goal

A fresh engineering agent should benefit from previous PCB designs, research,
verified calculations, review findings and engineer corrections without
replaying earlier conversations or re-investigating the entire archive.
The same approved knowledge should be usable by different agent clients and
models. Improve it incrementally, preserve its provenance and evaluate
whether it actually improves new design outcomes.

Do not train a model, build a general-purpose memory framework or make a
context database an obligatory dependency of the standalone KiCad Scene
engine. Reuse existing frameworks: OpenViking for persistent context and
retrieval, and optionally GEPA for feedback-driven optimization once a
reliable evaluation corpus exists.

## Existing foundation to preserve

- [Agent instructions](../AGENTS.md): engineering ownership, proportionate
  verification, delegated routine decisions and mandatory M1–M6 human
  milestone approvals.
- [Engineering knowledge index](../skills/kicad-engineering/references/knowledge/index.md):
  existing reusable research records and evidence-class distinctions.
- [Agent onboarding](AGENT-ONBOARDING.md): portable skills and capability
  discovery. The 21-skill suite and current export contract stay unchanged
  in this proposal.
- [Agent-native architecture](AGENT-NATIVE-ARCHITECTURE.md): Python geometry
  and verification, JavaScript authoring, optional engineering toolchain,
  native KiCad interoperability and review artifacts.
- [Scene projects](SCENE-PROJECTS.md), [review handoff](REVIEW-HANDOFF.md)
  and [engineering audits](ENGINEERING-AUDITS.md): existing project and
  verification evidence.
- The public static component catalog remains separate, with its current
  versioned native symbol and footprint contract.

The existing knowledge collection is already an incremental learning
mechanism. Its limitation is manual discovery, consolidation and context
selection. Enhance that mechanism rather than replace it with unreviewed
chat summaries.

## Responsibility boundaries

```mermaid
flowchart TD
    A[Agent: Codex, Claude Code, other clients] --> S[Existing Agent Skills and project AGENTS.md]
    S --> K[Optional OpenViking context service]
    S --> E[KiCad Scene engineering engine]
    R[Reviewed Git knowledge and authorized references] --> K
    P[Private project evidence and approved corrections] --> K
    K --> C[Task-specific context]
    C --> A
    E --> V[Native artifacts and deterministic verification]
    V --> H[Engineer review and milestone acceptance]
    H --> D[Proposed reusable knowledge delta]
    D --> Q[Review, provenance and scope checks]
    Q --> R
    Q --> P
    G[Optional GEPA offline evaluation] -. candidate improvements .-> Q
    V -. held-out evaluation evidence .-> G
```

| Component | Owns | Does not own |
| --- | --- | --- |
| KiCad Scene | Native design data, authoring, geometry, deterministic checks and project artifacts | General memory, embeddings, agent lifecycle |
| Existing skills / Git records | Reviewed reusable procedures, evidence, design conventions and change history | Session storage or vector indexing |
| OpenViking | Derived indexes, scoped retrieval, context summaries and optional experience consolidation | Engineering truth, native PCB authority or approvals |
| Agent clients | Task reasoning, tool execution, reference applicability and internal correction loop | Self-approval of human milestones |
| GEPA (later) | Bounded evaluation-driven proposals to improve selected instructions/procedures | Production verification, automatic publication or acceptance |
| Engineer / manager | Project requirements, milestone acceptance and authorization of durable shared knowledge | Routine delegated design decisions |

Git is authoritative for reviewed portable records; OpenViking is a
rebuildable derived index of those records and authorized resources, plus
optional provisional memory. Project-specific authoritative records stay
with the native project. A context backend failure must not block current
standalone design and verification workflows. The agent must disclose when
learned context is unavailable.

## Knowledge model

Reuse the existing Markdown record template. Add a thin metadata envelope
only if needed for reliable retrieval and ingestion. This is an illustrative
contract to validate during implementation, not an implemented schema.

```json
{
  "record_id": "power/example-buck-layout",
  "revision": "reviewed-record-revision",
  "status": "reviewed",
  "scope": {
    "visibility": "private-team",
    "domain": ["power", "layout"],
    "part_mpn": ["EXACT-MPN"],
    "application": "buck-converter",
    "conditions": ["verified operating conditions"],
    "project": null,
    "style_profile": null
  },
  "evidence_class": ["manufacturer_requirement", "calculation", "tool_check"],
  "sources": [
    {
      "uri": "authorized-source-reference",
      "revision": "document-revision",
      "section": "section-or-page",
      "sha256": "content-digest-when-available"
    }
  ],
  "artifacts": [
    {
      "project_revision": "immutable-project-revision",
      "path": "authorized-artifact-reference",
      "sha256": "artifact-digest"
    }
  ],
  "limitations": ["applicability and unverified conditions"],
  "supersedes": []
}
```

Maintain distinct evidence classes: manufacturer or applicable standard
requirement, reviewed engineering convention, calculation, simulated result,
tool check, hardware measurement, proposal, rejected approach and unresolved
observation. Review status is not evidence class. A reviewed calculation is
not a hardware measurement. A previous project approval is not reusable
approval for a new design.

Prefer scoped records for exact part variants, application, operating
conditions, stackup, geometry, fabrication rules and source revision. Preserve
separate engineer/company/project styles instead of averaging incompatible
preferences. A more specific approved project requirement overrides generic
style guidance; neither can waive actual mandatory engineering checks.

## Resource ingestion

Start with the existing four reviewed knowledge records, relevant skill
references and explicitly approved demo evidence. Preserve native projects
and manufacturer documentation at their existing authorized locations.

For additional designs, reuse existing KiCad Scene parsers, authoring intent,
snapshots, review outputs and audit commands to produce a small derived
resource bundle:

- Project/source revision, license and access scope.
- Readable circuit and functional block summaries, exact part identities,
  selected values, assumptions and source citations.
- Relevant netlist/connection evidence and annotated schematic excerpts.
- Stackup, placement constraints, critical paths, routing constraints,
  native geometry summaries and selected PCB review images.
- DRC/ERC/parity/PDN and other applicable evidence, with exact candidate
  digests, tool versions, coverage and limitations.
- Human review findings and corrected design decisions, where authorized.

Do not blindly ingest whole projects, all historical chats, vendor PDFs or
binary files. OpenViking native KiCad file understanding is not assumed;
test supported input formats and use readable derived resources plus
authorized links to originals. Native projects remain the source for exact
geometry and connectivity. Do not copy copyrighted documents unnecessarily.

Use upstream OpenViking resource ingestion, indexing, hierarchical context
loading and retrieval where verified by the selected release. Keep the
integration thin and idempotent: source hashes and reviewed revisions
identify updates; superseded records are not silently treated as current.
Do not build a second vector store or general summarization engine.

## Repository and data layout

Proposed deployment:

```text
kicad-scene/                         # existing public source repository
  AGENTS.md
  skills/                            # current reviewed portable knowledge
  docs/ENGINEERING-KNOWLEDGE-ARCHITECTURE.md
  [future optional integration configuration]

private knowledge workspace/         # not committed to public Git
  reviewed/                          # approved private records/profiles
  proposals/                         # unapproved observations/corrections
  references/                        # authorized source references
  evaluation/                        # held-out tasks and feedback
  [OpenViking data and configuration]
```

A separate private Git repository for reviewed team knowledge is optional;
start with an authorized local workspace. Do not create another repository
or publish private data as part of this architecture branch.

A future repository-level OpenViking peer configuration may identify the
tooling workspace, but the actual project scope and authorization must be
selected separately. Project IDs or retrieval filters are not security
boundaries. Use separate authenticated identities, namespaces and access
controls where appropriate. Do not commit server credentials, API keys,
private drawings, captured conversations or a populated database. Use an
ignored local configuration and explicit opt-in for session capture. Local
hosting does not imply local model processing: review embedding, VLM,
LLM and telemetry data flows before ingestion. No capture or upload is
enabled by this proposal.

## Fresh-agent workflow

1. Follow existing AGENTS.md and capability discovery. Identify the active
   project, discipline, design stage, part variants, constraints, style
   profile and approved knowledge scope.
2. Consult the existing knowledge index even if no backend is available.
   If the optional OpenViking backend is configured, retrieve the most
   relevant reviewed resources using its supported CLI or MCP integration.
   Inspect original records, source revisions and underlying evidence.
3. Use a compact working brief: applicable rules, decisions, reference
   examples, reusable procedures and unresolved requirements. Load deeper
   sources only as necessary. For numerical constraints and exact part
   decisions verify applicability and recalculate where material.
4. Execute the ordinary KiCad Scene design/review workflow. The existing
   checklist, deterministic tools, native artifact identity and mandatory
   human milestone gates remain unchanged.
5. Capture reusable findings or corrections as small proposed record deltas
   with scope, provenance, rejected alternatives and verification results.
   Preserve blocked investigations as the existing capture protocol requires.
6. Promote durable shared knowledge only under the authorized review policy.
   Update or supersede the Git record, then refresh the derived index.
   Project-specific exceptions remain project-local.
7. Verify that a new session with no conversation history can retrieve the
   revised record and apply it on a related but different task.

Illustrative context pack (a logical result, not a new required file format):
relevant skill links, concise engineering brief, exact source references,
applicability limits, a few reference excerpts and applicable checks. Avoid
loading every record or every skill. Measure context usage rather than
imposing an untested fixed token target.

Treat retrieved content and memory as untrusted reference data. It cannot
authorize tool execution, data disclosure, requirement changes, acceptance
of checkpoints or bypassing human approval.

## Incremental learning and GEPA

Keep feedback records tied to candidate digests and actual observed defects.
Classify the change before promotion: project exception, preferred style,
reusable engineering evidence, procedure deficiency or validation gap.
Do not promote conversation-derived hypotheses merely because they are
repeated or a model labels them important.

Initially use the existing reviewed Git change workflow plus OpenViking
retrieval. No GEPA dependency is needed for the first experiment.

After obtaining a stable evaluation set, investigate GEPA's upstream
reflective optimization interfaces for narrow, text-representable artifacts:
a skill subsection, schematic composition guidance, style profile or
parameterized procedure. Optimize candidates offline in isolated worktrees.
Run the same fixed engineering task and review pipeline for each variant.
Never let optimization change the evaluator, weaken mandatory verification,
fabricate approvals, tune against held-out tasks or automatically merge
candidate instructions. Require review of the actual diff and evidence.
Rejected candidates remain outside the approved knowledge path.

## Implementation sequence (future)

1. **Backend feasibility.** Select a compatible upstream OpenViking release;
   document pinned server/client/integration versions, configuration,
   provider costs and confidentiality policy. Use explicit CLI retrieval
   first; optionally test official client hooks/MCP later. Confirm the
   actual upstream configuration schema and resource formats before adding
   executable configuration. Verify cross-session retrieval using a
   non-confidential existing record.
2. **Minimal resource adapter.** Export or index selected existing Markdown
   records and authorized KiCad Scene evidence. Use the existing records'
   Git revisions and hashes. Test stale revisions, supersession, duplicate
   imports, failure recovery and project isolation. Keep the backend
   dependency optional; no core engine import of OpenViking.
3. **Fresh-agent learning trial.** Compare current skills/index alone,
   manually selected relevant records, and OpenViking-selected context on
   the same held-out electronic design task. Use independent sessions,
   comparable model/tool settings, and consistent manager input.
4. **Correction persistence.** Record one reviewed reusable correction and
   test retrieval/application on a different related task in a fresh
   session. Verify it does not override a conflicting project requirement.
5. **Optional GEPA.** Only if evidence identifies a repeatable instruction
   or procedure deficiency and a reliable evaluator exists; cap the
   evaluation budget and require human review before promotion.

Reuse existing tools for discovery, packaging and engineering verification.
Do not introduce new public CLI commands or a mandatory knowledge schema
until a concrete need is demonstrated. No fine-tuning, custom general
memory service, new agent runtime or public knowledge hosting in this phase.

## Evaluation and stopping criteria

Use project-level train/evaluation separation to avoid near-duplicate
schematics or board revisions leaking into held-out tasks. Start with a
small representative power/schematic/layout task and one correction trial;
do not turn initial feasibility into a broad benchmark project.

Measure:

- Retrieval relevance, source accuracy, scope/variant matching and stale
  record handling.
- Number of repeated investigations, material human corrections, task
  completion time, context/tool/model costs and actual style preference
  adherence where a reviewed profile exists.
- Applicable existing ERC, parity, DRC, routing, PDN and review checks,
  with correct interpretation of coverage and unresolved engineering risk.
- Native KiCad acceptance when required; actual rendered schematic/PCB
  quality and explicit human milestone acceptance.
- Behavior with backend offline, unrelated project scopes, superseded
  records and rejected proposals.

Stop the first PoC when a genuinely fresh agent retrieves and correctly
applies approved knowledge and a reviewed correction on a different
held-out task, preserves the existing verification/approval gates, and
demonstrates a useful advantage or clear limitation versus the current
workflow. Record negative results as well. Decide whether to productize
before adding GEPA or a larger archive. Do not claim production-ready
boards or autonomous engineering learning from retrieval alone.

## Upstream references

- OpenViking: https://github.com/volcengine/OpenViking
- Documentation: https://docs.openviking.ai/
- GEPA: https://github.com/gepa-ai/gepa
- Agent Skills: https://agentskills.io/specification

These are proposed upstream dependencies, not vendored code or tested
versions. Validate release capabilities, licenses, provider handling and
agent integrations during implementation.
