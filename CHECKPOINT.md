# Checkpoint

## Status

| checkpoint | state | evidence |
| --- | --- | --- |
| V0 baseline | **complete** | `DEVELOPMENT.md`, `outputs/baseline/` |
| V1 correctness | **complete** | `tests/test_project.py`, `test_project_rules.py`, `test_geometry_regressions.py`, `test_analysis.py` |
| V2 scene/review | **complete** | `tests/test_snapshot.py`, `test_semantic_change.py`, `test_review.py` |
| V3 spatial queries | **complete** | `src/kicad_scene/spatial.py`, `tests/test_spatial.py` |
| V4 probe | **complete** | `src/kicad_scene/probe.py`, `tests/test_probe.py`, `tools/probe_parity.py` |
| V5 suggestions | **complete** | `src/kicad_scene/suggestion.py`, `tests/test_suggestion.py` |
| V6 native verification | **complete** | `src/kicad_scene/native.py`, `tests/test_native.py`, demo 0/0, CT200h association on a dirty tree |
| V7 agent benchmark | **partial / deferred** | deterministic query benchmark complete; AI trials need a separate model harness; see `BENCHMARK.md` |

## Current revision

- Base revision at start: `ea5da01`
- Implementation checkpoint commits: `336dfdb` (project/board), `28b721e`
  (scene/review), `218932d` (spatial/probe/suggest/native), `4b3c73a` (CLI),
  `7a94bf5` (tests), `27ef587` (validation/benchmark/docs), `c8623f7` and
  `abe57c2` (analysis/native fixes), `5ac9f34` (benchmark scope).
- Working tree is clean; branch is `main`.
- KiCad 10.0.8; Python 3.12.10; `pcbnew` 10.0.8.
- CT200h checkout remains dirty (`kicad/ct200h-dongle.kicad_pcb`); its geometry
  accuracy and native checks were measured against the current working tree.

## Test and validation evidence

| check | result |
| --- | --- |
| full unit suite | **128 passed** |
| CT200h geometry | 374/374 visible pins; 347 pads at 0.000 mm; 95 refs at 0.008685 mm (current externally modified tree) |
| CT200h text overlaps | 3/3, no extras or misses |
| CT200h native verification | ERC 0; native DRC reports violations and UUID association on the externally modified tree. A clean snapshot earlier in the cycle reported 0/0. |
| BRD4270B ERC/DRC | **0 / 0** |
| BRD4270B internal findings | 0 errors/warnings; 2 intentional edge-connector overhang infos |
| KiCad demos stress | 89/89 loaded; 663,753 items; 17,416 findings; 1 known corrupt fixture |
| stock symbols | 223/223 loaded; 1,251,569 items; 50,036 findings |
| stock footprints | 155/155 loaded; 1,121,990 items; 29,954 findings |
| probe parity | C12 translation and 90° rotation match native pcbnew findings exactly |

## Implemented capabilities

### V1 correctness

- Deterministic project resolution: explicit top-level sheet, project-stem
  match, single candidate, or explicit ambiguity error. Schematic-only and
  PCB-only projects work.
- Project rule extraction with precedence CLI > `.kicad_pro` > defaults.
  Supported: default netclass clearance, copper edge, hole clearance,
  hole-to-hole, minimum drill, minimum text height/thickness. Custom
  netclasses and `.kicad_dru` are reported as unsupported.
- Board outline loops: ordered Edge.Cuts, outer/hole classification, concave
  outlines, cutouts, open-outline fallback.
- Shape-aware keepout checks, including tracks crossing with endpoints outside.
- Layer-aware copper checks; blind/buried via layer spans parsed.
- Rotated text narrow phase using separating-axis tests.
- Analysis completeness (`scene.analysis()`), incomplete/approximate status,
  and strict exit codes: 0 clean, 1 violations, 2 execution/configuration,
  3 incomplete analysis, 4 regressions.

### V2 scene and review

- Snapshot schema `kicad-scene/2` with tool version, coordinate system,
  source fingerprints, effective rules, analysis completeness and
  approximations.
- Legacy snapshots load with an explicit warning; unsupported schema is
  rejected.
- Semantic item fingerprints cover primitives, position/orientation, layer,
  net, text, visibility, parent, pad/drill metadata.
- `diff` and changed-reference review use semantic fingerprints.
- Stable finding IDs survive measurement changes; variants keep distinct
  stacked-pin findings separate.
- Requirement changes are classified through compliance margin, not ignored.
- Rule/version changes across snapshots are warned; incompatible units are
  rejected.

### V3 spatial queries

- `nearest`: shape-aware edge distance, layer/kind/net/document filters.
- `distance`: shape-aware distance, units, method, approximation flag and
  closest points where available.
- `space`: deterministic grid candidates, board boundary/cutout checks,
  object-kind-aware obstacles, fixed clearance, obstacle labels and ranking.
- Default outputs are below 300 estimated tokens for five results.

### V4 probe

- Read-only in-memory clone; source files never written.
- Translation and rotation of PCB footprints/symbols with children (pads,
  fields, silk, courtyard, artwork) transformed consistently.
- Schematic field and silkscreen text translation/rotation.
- Finding delta via `review`; connectivity and zone refill explicitly
  reported as not evaluated.
- Native parity harness `tools/probe_parity.py`.

### V5 suggestions

- Text/field translation candidates validated through probe.
- Only candidates that remove the target finding and add no new/worsened
  error/warning are returned.
- Deterministic ranking by movement and axis alignment.
- No constraint changes, routing or component-placement optimization.

### V6 native verification

- `verify --native` runs `kicad-cli sch erc` and `kicad-cli pcb drc` when
  available.
- Native findings stay separate from internal findings.
- UUID association to scene items; unmatched findings remain visible.
- Missing KiCad produces an explicit diagnostic and exit code 2.
- Core commands still work without KiCad.

## Next actionable step

1. Review and push the V0–V6 checkpoint commits.
2. Run the V7 AI-agent benchmark if a stable model/harness is available.
   Otherwise record the deterministic query benchmark and explicitly defer
   the 30% iteration/context targets.
3. Update the final release report and freeze scope.

## Blockers and scope decisions

- No full connectivity solver; probe reports connectivity as unevaluated.
- No zone refill or routing model.
- Native verification needs `kicad-cli`; internal checks are independent.
- The CT200h source is externally owned and currently dirty; measurements are
  labelled working-tree results.
- V7 model trials are not part of the local tool; actual model token usage
  cannot be measured here.
