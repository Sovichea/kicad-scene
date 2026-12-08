# kicad-scene: Development Instructions and Validation Checkpoints

This is the saved development brief for the next implementation cycle. The
live status is tracked in [CHECKPOINT.md](CHECKPOINT.md); durable architecture
and decisions are in [DEVELOPMENT.md](DEVELOPMENT.md).

## 1. Objective

Evolve `kicad-scene` from a geometric inspection and linting tool into a reliable, token-efficient spatial reasoning engine for AI-assisted KiCad design.

The tool should progressively enable an agent to answer four questions:

1. What is wrong with the current design?
2. Where is sufficient space to place an object?
3. How can an existing geometric problem be corrected?
4. Will a proposed modification introduce problems before it is applied?

The existing proof of concept has demonstrated feasibility. This development cycle shall focus on reliability, actionable spatial queries, hypothetical evaluation, and measurable agent efficiency.

## 2. Architectural constraints

Preserve the following principles throughout implementation:

- KiCad files remain the single source of truth.
- The core engine remains read-only with respect to KiCad design files.
- Keep the Python runtime dependency set small and justified. Shapely is the
  only core runtime dependency added for canonical PCB geometry. NumPy and the
  routing kernel are optional routing dependencies.
- KiCad installation remains optional for core functionality.
- Do not duplicate KiCad's complete ERC or DRC engine.
- Use deterministic geometry rather than LLM reasoning wherever possible.
- Preserve existing CLI compatibility unless a change is explicitly justified.
- Keep agent-facing output compact by default.
- Treat full scene JSON as an internal representation and cache, not an ordinary LLM context.
- Make unsupported or approximate geometry explicitly identifiable.
- Do not introduce a mandatory MCP server, persistent daemon, or Rust rewrite. Optional native extensions are allowed when they are packaged, fail safely and keep unrelated functionality independent.
- Promote validated experiments into production when they meet the experiment promotion policy below. Production code is authoritative after promotion.

Review the existing implementation before starting. Reuse existing geometry, scene, selection, rule, and review modules rather than creating parallel implementations.

## Experiment promotion policy

An experiment may be promoted when:

1. Its technical feasibility has been demonstrated.
2. Its reusable responsibilities are understood.
3. Its supported scope is documented.
4. Its behavior is covered by regression tests.
5. Its dependencies are declared.
6. Its public interfaces are defined.
7. Its outputs have independent validation.
8. Its integration provides practical value.

Promotion means making a capability maintainable and accessible. It does not
mean declaring it universally complete.

A validated experiment may remain experimental when its practical value does
not justify production maintenance. Rejected or superseded prototypes and
their measured evidence stay with the tested revision in a dedicated research branch or archived artifact,
environment, provenance and historical status.

Production runtime code must not import from `experiments/`. Experiments may
consume production APIs. Once promoted, production code becomes authoritative
and future experiments should build on the production interfaces instead of
creating parallel implementations.

## 3. Phase 0: Establish the baseline

Before modifying the implementation, establish a reproducible baseline.

Run the existing test suite and available validation tools against:

- Existing unit-test fixtures.
- Maintained PCB demos and small native regression fixtures.
- KiCad demonstration corpus.
- Representative stock symbol and footprint libraries.

Record:

- Current Git revision.
- Python and KiCad versions.
- Test results.
- Parsed document and item counts.
- Findings by rule and severity.
- Parse errors and unsupported objects.
- Execution time and peak memory consumption.
- Estimated token consumption for existing CLI surfaces.

Preserve representative scene snapshots and review reports for regression comparison.

### Validation checkpoint V0

- All existing tests pass, or existing failures are documented.
- Baseline results are reproducible.
- Previously documented validation results are reproduced wherever the required source files and tools are available.
- Missing external projects or unavailable KiCad installations are explicitly reported.

Do not silently substitute unverified results for measured results.

## 4. Phase 1: Correctness and reliability

### 4.1 Project resolution

Improve project loading so that the requested project resolves to its corresponding schematic and PCB.

Requirements:

- Prefer files matching the `.kicad_pro` filename.
- Respect explicit project metadata where applicable.
- Correctly support schematic-only and PCB-only projects.
- Detect ambiguous project directories.
- Do not silently select an unrelated design.

### 4.2 Project rule awareness

Extract supported design constraints from the KiCad project configuration.

Apply the following precedence:

1. Explicit CLI overrides.
2. Supported project configuration.
3. Documented default values.

Report which configuration was used.

Do not claim support for arbitrary KiCad custom DRC rules. Delegate unsupported rules to native KiCad verification.

### 4.3 Geometry correctness

Address known limitations in the current geometry engine:

- Keepout intersections based on sampled points.
- Board outline checks based only on bounding rectangles.
- Rotated text and object collision approximations.
- Pad shape and layer applicability.
- Blind and buried via layer applicability.
- Copper objects crossing irregular board boundaries.
- Board cutouts and internal holes.

Use a two-stage collision detection approach:

- Broad phase: existing bounding boxes and spatial indexes.
- Narrow phase: shape-aware geometric intersection and distance calculations.

Use exact calculations where practical. Where approximation is necessary, document its error bounds or conservative behavior.

Do not replace existing working geometry indiscriminately.

### 4.4 Analysis completeness

Distinguish between:

- Successfully analyzed objects.
- Objects analyzed using approximate geometry.
- Unsupported objects.
- Parse failures.
- Incomplete documents.

A design with incomplete analysis must not be presented as fully verified.

Provide a strict automation mode with documented exit codes for violations, regressions, incomplete analysis, and execution failures.

### Validation checkpoint V1

Add regression fixtures covering at least the following:

| Test case | Expected behavior |
|---|---|
| Multiple PCB files in one directory | Correct project resolution or explicit ambiguity |
| Track crossing a keepout with endpoints outside | Intersection detected |
| Copper inside a board cutout | Boundary violation detected |
| Object outside a concave board outline | Boundary violation detected |
| Rotated objects with overlapping bounding boxes but separated geometry | No false collision |
| Objects on incompatible copper layers | No false copper collision |
| Missing or malformed schematic sheet | Incomplete analysis reported |
| Project-specific clearance | Correct constraint applied |
| Explicit CLI clearance override | CLI value takes precedence |

Acceptance criteria:

- All new regression tests pass.
- All existing tests continue to pass, except explicitly corrected expectations.
- No unexplained regression in previously validated geometry.
- Previously validated public-fixture geometry accuracy is preserved.
- Existing production regression findings remain consistent, except for justified corrections.
- Every changed finding is explained.

## 5. Phase 2: Scene and review reliability

### 5.1 Version the scene representation

Extend scene snapshots with metadata describing:

- Scene schema version.
- Tool version.
- Source file fingerprints.
- Effective rule configuration.
- Coordinate system and units.
- Analysis completeness.
- Geometry approximations.

Detect incompatible snapshots before comparison.

Maintain backward compatibility with existing snapshots where practical. Otherwise, provide an explicit incompatibility error.

### 5.2 Semantic change detection

Replace bounding-box-and-text-only change detection with a normalized semantic fingerprint.

Include relevant attributes such as:

- Primitive geometry.
- Position and orientation.
- Layer.
- Net.
- Text and visibility.
- Parent relationships.
- Pad and drill properties.

Ensure that semantically identical objects do not appear changed because of serialization differences.

Preserve stable finding IDs across ordinary movement and measurement changes.

### 5.3 Improve regression classification

Continue supporting:

- New.
- Worsened.
- Improved.
- Resolved.
- Unchanged.

Evaluate changes using rule-specific measurements and tolerances.

Ensure severity changes and changed rule requirements are not silently ignored.

Scoped reviews must continue reporting regressions outside the selected area.

### Validation checkpoint V2

Verify that:

- Moving an object preserves its identity where appropriate.
- Changing a net without moving an object is detected.
- Changing a layer without moving an object is detected.
- Changing primitive geometry while preserving its bounding box is detected.
- A worsening clearance retains the existing finding identity.
- A severity escalation is reported.
- Unchanged neighbours are included in affected-area review.
- Incompatible snapshot configurations are rejected or explicitly identified.
- Existing review fixtures continue to pass.

For the public changed-area fixtures, preserve the compact review behavior. Any substantial increase in output size must be justified by additional actionable information.

## 6. Phase 3: Spatial query interface

Introduce deterministic spatial queries using the existing scene representation and spatial indexes.

The initial interface should support three capabilities.

### 6.1 Nearest objects

Example interface:

```bash
kicad-scene nearest board.kicad_pcb \
    --ref U1 --layer F.Cu --limit 5
```

Return relevant objects ordered by geometric distance.

Support filtering by document, layer, object kind, reference, and net where applicable.

Report edge-to-edge distance rather than only center-to-center distance when shape geometry is available.

### 6.2 Distance measurement

Example interface:

```bash
kicad-scene distance board.kicad_pcb \
    --from U1.1 --to C1.2
```

Return:

- Object identities.
- Minimum geometric distance.
- Measurement units.
- Closest points where available.
- Geometry method or approximation status.

### 6.3 Available space

Example interface:

```bash
kicad-scene space board.kicad_pcb \
    --near U1 --radius 10 \
    --width 3 --height 2 \
    --layer F.SilkS
```

Return a limited number of candidate placement regions with:

- Candidate coordinates.
- Available dimensions.
- Minimum clearance.
- Relevant nearby obstacles.
- Ranking.

Support rectangular objects initially.

Use object-kind-aware obstacle policies. For example, silkscreen placement and component placement must not use identical occupancy rules.

A candidate must be checked against the applicable geometry rules before being described as valid.

Avoid exhaustive enumeration of every possible coordinate.

### Validation checkpoint V3

Create synthetic fixtures with known geometric solutions.

Verify that:

- Nearest-object ordering is correct.
- Distances match analytically calculated values within the declared numerical tolerance.
- Layer and object-kind filters work correctly.
- Available-space candidates do not intersect applicable obstacles.
- Required clearance is preserved.
- Candidates remain within the valid placement boundary.
- Impossible placement requests return no valid candidates.
- Results are deterministic across repeated runs.

Test against the maintained PCB demos and standalone regression fixtures.

Default query output should normally remain below 300 estimated tokens for five results. Provide expansion options when detailed geometry is needed.

## 7. Phase 4: Hypothetical placement evaluation

Implement a read-only `probe` operation.

This is the primary new capability of the development cycle.

Example interface:

```bash
kicad-scene probe board.kicad_pcb \
    --ref SW3 --at 25,40 --rotation 90
```

The engine shall:

1. Resolve the target object.
2. Create a temporary in-memory modification.
3. Transform the relevant geometry.
4. Identify affected objects and neighbouring geometry.
5. Evaluate applicable rules.
6. Compare findings against the original scene.
7. Return a compact regression report.
8. Discard the hypothetical modification.

Initially support:

- Schematic field translation.
- Silkscreen text translation and rotation.
- PCB footprint translation and rotation.

Transform all relevant child geometry consistently when moving a footprint, including pads, text, courtyard, and footprint artwork.

Do not automatically move tracks, vias, wires, or zones.

Explicitly report consequences that cannot be validated by the hypothetical scene, such as disconnected routing, electrical connectivity changes, or required zone refills.

Example output:

```text
probe SW3 at (25.00,40.00), rotation=90

new 1  worsened 0  resolved 2

PCB-TEXT-PAD
  SW3.Reference / F1.1
  silkscreen intersects pad

geometry: regression detected
connectivity: not evaluated
source files: unchanged
```

Do not imply electrical or manufacturing validity when only geometric rules have been evaluated.

### Validation checkpoint V4

The reference validation method is an independent, equivalent modification applied to a temporary copy of the KiCad design.

For every supported operation:

1. Evaluate the modification through `probe`.
2. Apply the equivalent modification to a temporary native design file.
3. Reload and lint the modified design.
4. Compare findings, affected objects, and measurements.

Test at least:

- A placement that resolves an existing collision.
- A placement that introduces a collision.
- A placement that worsens an existing clearance.
- A placement involving a previously unchanged neighbour.
- Footprint rotation.
- Intentional mechanical overhang.
- Movement close to a board boundary.
- A placement with no geometric regression.
- Movement of a routed footprint with connectivity consequences.

Acceptance criteria:

- Hypothetical findings agree with full reload-and-lint results for all supported test fixtures.
- Measurements agree within the declared rule-specific tolerances.
- Source file fingerprints remain unchanged.
- Unsupported operations fail explicitly.
- Repeated probes do not mutate the original in-memory scene.
- Probe output identifies validation limitations.

A correct full-scene implementation is acceptable initially. Introduce incremental evaluation only after profiling establishes its benefit.

## 8. Phase 5: Deterministic correction suggestions

Implement a limited `suggest` operation using the validated spatial query and probe capabilities.

Example:

```bash
kicad-scene suggest board.kicad_pcb \
    --finding 474a61e8b56f --limit 3
```

Initially support:

- Overlapping schematic fields.
- Silkscreen text collisions.
- Silkscreen text covering pads.
- Text extending outside a valid boundary.

Generate candidate transformations and rank them according to:

1. Absence of new or worsened supported findings.
2. Resolution of the target finding.
3. Minimum movement.
4. Preservation of readable alignment.
5. Sufficient geometric clearance.

Validate each candidate through the hypothetical evaluation engine.

Return a compact description and a machine-readable transformation. Do not apply the transformation to KiCad files.

Do not suggest reducing manufacturing constraints merely to eliminate findings.

Do not attempt automatic component placement optimization, routing, or RF layout correction in this phase.

### Validation checkpoint V5

- Every returned candidate resolves or explicitly improves its target finding.
- Candidates classified as valid introduce no new or worsened findings within the supported geometric checks.
- Applying a candidate to a temporary native design reproduces the predicted result.
- Candidates are consistently ranked across repeated runs.
- The tool explicitly reports when no valid correction exists.
- Suggestions preserve source files.

Use representative defects from both synthetic fixtures and real projects.

## 9. Phase 6: Optional native KiCad verification

Extend the existing verification interface with optional native KiCad CLI integration.

Example:

```bash
kicad-scene verify project.kicad_pro --native
```

Where supported, execute and parse:

- Schematic ERC.
- PCB DRC.
- Schematic-to-PCB parity checks.

Associate native findings with scene items using UUIDs or other reliable identifiers where available.

Keep native findings distinguishable from `kicad-scene` findings.

Allow the agent to inspect relevant scene geometry around native violations.

Requirements:

- Core functionality works without KiCad.
- Native tool discovery is configurable.
- Native verification failures are reported separately.
- Native and internal checks must not overwrite one another's results.

### Validation checkpoint V6

- Native verification correctly reports clean and intentionally defective designs.
- Results agree with direct `kicad-cli` execution.
- Missing KiCad installation produces an explicit diagnostic.
- Native findings with reliable identifiers resolve to the appropriate scene objects.
- Unmatched native findings remain visible.
- No regression in standalone operation.

## 10. Phase 7: Agent workflow benchmark

The final benchmark must measure practical agent effectiveness, not only scene extraction accuracy.

Compare three workflows:

- A: Native KiCad files and KiCad CLI.
- B: Existing `kicad-scene` lint, zoom, and review workflow.
- C: Improved `kicad-scene` with spatial queries, probe, and suggestions.

Use identical starting designs and task specifications.

Where AI agents are used, keep the model, reasoning configuration, and task instructions consistent. Repeat trials sufficiently to distinguish systematic improvements from model variability.

Representative tasks:

- Resolve overlapping schematic labels.
- Correct silkscreen text covering a pad.
- Relocate a connector without introducing geometric regressions.
- Find a valid location for a PCB reference label.
- Correct a footprint placement issue.
- Evaluate a proposed component rotation.

Record:

| Metric | Measurement |
|---|---|
| Task success | Requested modification completed correctly |
| Remaining defects | Independent final validation |
| Regressions | New or worsened findings |
| Input tokens | Actual model usage when available |
| Output tokens | Actual model usage when available |
| Tool calls | Total calls per task |
| Design iterations | Number of source modifications |
| Execution time | End-to-end task duration |
| Tool execution time | Time spent in the scene engine |
| Peak memory | Runtime resource consumption |

Where actual model token counts are unavailable, report estimated tokens separately.

Never present an estimated token reduction as measured model usage.

### Validation checkpoint V7

The proposed target is:

- All deterministic acceptance fixtures pass.
- No increase in remaining supported geometric defects compared with the existing workflow.
- No reduction in task success rate attributable to the new functionality.
- At least 30% fewer source-edit iterations for tasks directly supported by probe and suggestions.
- At least 30% less agent review context for those tasks, measured consistently.
- No unexplained performance regression greater than 20% in the existing workflow on the same environment.

These are engineering targets, not previously demonstrated results.

If the targets are not met, report the measured outcomes, identify the bottlenecks, and recommend whether to revise or defer the feature.

## 11. Implementation workflow

Complete one phase at a time.

For each phase:

1. Inspect the relevant existing implementation.
2. Define the intended behavior and acceptance fixtures.
3. Implement the smallest sufficient change.
4. Run targeted tests.
5. Run the complete regression suite.
6. Execute the relevant validation checkpoint.
7. Record results and limitations.
8. Create a focused Git commit.

Use concise conventional commit messages consistent with the repository's existing style.

Examples:

```text
fix: resolve project files deterministically
fix: detect copper intersections with keepout polygons
feat: version scene snapshots
feat: add spatial distance queries
feat: evaluate hypothetical placements
feat: suggest verified text corrections
test: validate hypothetical placement parity
docs: record agent workflow benchmarks
```

Do not proceed past a failed mandatory correctness checkpoint without resolving the failure or documenting an explicit scope decision.

## 12. Documentation and deliverables

Update the following files as appropriate:

- `README.md`: capabilities, CLI examples, installation, and limitations.
- `VALIDATION.md`: measured results, environments, reproducible commands, and acceptance checkpoints.
- `CHANGELOG.md`: user-facing changes.
- `tests/`: regression and acceptance fixtures.
- `tools/`: reproducible validation and benchmarking utilities.

Provide a final development report containing:

- Implemented capabilities.
- Validation checkpoint results.
- Baseline versus final measurements.
- Known false positives and false negatives.
- Unsupported geometry and operations.
- Performance and token-consumption results.
- Remaining limitations.
- Release readiness assessment.

Keep generated benchmark artifacts outside version control unless they are necessary reproducible fixtures.

## 13. Explicitly deferred work

Do not implement the following during this development cycle:

- Full connectivity solver.
- Automatic PCB routing.
- Automatic schematic generation.
- Full component placement optimization.
- Replacement KiCad DRC engine.
- Web-based editor or visualizer.
- Mandatory MCP runtime.
- Persistent background service.
- Rust or C++ rewrite.
- Machine-learning-based geometry interpretation.
- Manufacturing or RF performance certification.

These may be evaluated separately after the current scope is complete.

## 14. Definition of done

The development cycle is complete when:

- Existing capabilities remain functional.
- Known high-priority correctness issues within the defined scope are addressed.
- Scene snapshots support reliable semantic comparison.
- Spatial queries return validated geometric information.
- Hypothetical modifications predict supported geometric findings correctly.
- Correction suggestions are verified before being returned.
- Optional native KiCad verification works independently.
- Validation results and limitations are documented.
- The agent workflow benchmark has been completed or its unavailable prerequisites are explicitly documented.

Once these objectives are achieved, freeze the implementation scope and prepare the next release.

Do not continue adding features or refining numerical accuracy indefinitely. Further development must be justified by demonstrated engineering needs or benchmark results.

The intended outcome is a reliable spatial intelligence layer that helps AI agents understand, evaluate, and correct KiCad designs while preserving KiCad as the authoritative design environment.

## Research-driven optimizer development

Whenever optimizer development exposes a material limitation, investigate
applicable manufacturer application notes, engineering guidance, and relevant
routing research before choosing the next algorithmic change. Record the
sources, applicability, constraints, and what the implementation actually
borrows in the relevant engine documentation. Treat research-inspired
heuristics as hypotheses until measured on unchanged fixtures. Preserve failed
experiments and the best verified checkpoint; never relax acceptance rules or
invent manual routing guidance to improve a synthetic benchmark. Publish each
verified optimizer checkpoint to main with regression evidence; keep an
inferior experimental PCB separate from the best verified board. Synthetic test
fixtures do not require production-design milestone approvals.
