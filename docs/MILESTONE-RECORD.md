# Revision-bound milestone records

Use the deterministic record validator alongside the engineering checklist.
A record is an integrity check, not a source of human consent. Record actual
human approval only after the human has reviewed the exact candidate.

Store a JSON file with `schema: "kicad-scene-milestones/1"` and `entries` in
consecutive order G0, M1, M2, M3, M4, M5, M6. Each entry contains:

- `stage`: milestone identifier; `previous_revision`: prior revision or null.
- `artifacts`: object mapping relative paths (under the ledger directory) to
  SHA-256 of exact file bytes. Preserve frozen review files, never reuse a
  mutable working path for an approved artifact.
- `checks`: object mapping required check-family identifiers (see
  `kicad_scene.milestones.REQUIRED`) to `{ "status": "PASS", "evidence":
  ["relative/artifact"] }`. Include additional checks due at the stage. N/A
  requires an allowed check and a concrete reason. Later qualification is
  recorded separately; it is not a fabricated current-stage pass.
- M3 and M4 also contain `board` (frozen constraint-bound `pcb-geometry/1`
  artifact), `critical_nets`, and `protected_layers` arrays. Use `route
  --prepare` to obtain the constraint-bound placement snapshot. Explicitly
  list all nets needed during critical routing, including required return
  vias. M4 uses the same placement and critical scope. Record an empty
  critical list only after classification and human approval.
- `revision`: SHA-256 of canonical compact sorted-key JSON of the entry
  excluding `revision` and `approval` (`milestones.revision(entry)`).
- `approval`: actual `decision: "APPROVED"`, `revision` equal to the frozen
  candidate, `approver`, `response_source` and `quote` of the human decision.

For every stage, run the record validator before the next authorized action:

```sh
python -m kicad_scene.milestones review/ledger.json --before placement
```

Supported actions: electrical, schematic, placement, critical-routing,
general-routing, delivery, publication. Nonzero exit is a blocker. Correct or
reopen the affected approval and all dependent approvals; do not alter old
records or generate fictitious approval evidence.

For production routing checkpoints in the approval-controlled workflow:

```sh
kicad-scene route placed.json --checkpoint --intent critical-intent.json \
  --milestone-ledger review/ledger.json --routing-phase critical \
  -o critical-candidate.json --report critical-report.json
```

`critical` requires G0 through M3, with only declared critical nets in scope.
`general` requires M4 and explicit protection of its critical nets. Both
compare the actual resolved placement and constraint state to M3 and check
that protected copper is preserved before writing a candidate. This augments,
not replaces, authoritative checkpoint DRC. Existing standalone commands
remain callable for isolated diagnostics and legacy flows. Do not mistake
absence of the optional guard for an approved production milestone.

Limitations: check-family presence and evidence hashes are deterministic;
engineering correctness of evidence and human identity are not authenticated.
The record is not a cryptographic signature or access-control boundary. Raw
commands are deliberately available for diagnostic work. Use an external
trusted approval authority if security enforcement is required.
