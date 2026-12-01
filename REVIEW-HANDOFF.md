# Changed-area review handoff

Prioritize a compact review of new and worsened findings around edited components. The existing `diff before.json after.json` command already lists changed items and new or resolved finding IDs. Extend that workflow so a reviewer can also see geometry that worsened under the same finding ID and focus on the area affected by the edit.

## Recommended behavior

- Classify findings as new, worsened, improved, resolved, or unchanged. Use rule-specific measurements where available. For a clearance rule, a smaller measured clearance is worse. For an overlap rule, a larger overlap is worse. Use an explicit tolerance for rounding noise and show the before and after values with units.
- Support filtering by sheet, layer or reference. For moved items, consider both the old and new footprints of the affected area. Include unchanged neighbors that participate in new or worsened findings. Keep a project-wide summary so a scoped review still surfaces regressions elsewhere.
- Lead with new and worsened findings and summarize the rest by count. Keep the default output short and allow the reviewer to expand the affected items and raw geometry. Preserve the existing standalone lint report for reviewing all findings.
- Keep intentional mechanical overhangs visible as information. Allow a reviewer to identify a known overhang by reference and distinguish it from a new pad or copper clearance failure.

## PCB example and acceptance checks

The CT200h parking-disconnect change at `6d8070c` added SW3, a left-edge slide switch with intentional actuator overhang. During iteration the board briefly had an SW3 mounting hole clipping H1 silkscreen and an SW3 contact pad clipping F1 silkscreen. Existing thermal drills and unrelated schematic text warnings were also in the project-wide report. A changed-area review centered on SW3 should show those nearby regressions during the iteration, then show their resolution after the labels move. It should leave the actuator overhang visible as information.

Use small before and after fixtures to verify that an unchanged finding ID with worse geometry is reported, a moved part can introduce a finding against an unchanged neighbor, and movement clears findings at the old location. Verify that unrelated regressions remain visible in the project-wide summary. Compare the focused text output against the full lint output on the same design using the existing token estimate.

Use the scene to guide review and keep KiCad ERC and DRC as independent checks. Render a small 3D view only where physical fit or actuator orientation needs visual confirmation.

## Implementation status

Implemented in `src/kicad_scene/review.py` and the `review` CLI command.

- `Finding.id` is now stable across measurement changes and item movement; the
  message is excluded, and findings without UUIDs fall back to their box.
- `review` classifies new, worsened, improved, resolved and unchanged with
  rule-specific measurements, explicit tolerances and before/after units.
- `--sheet`, `--layer`, `--ref` and `--changed` scope the review. Reference
  scope unions the old and new item boxes, and details retain unchanged
  neighbours that participate in a finding.
- Output leads with new and worsened findings, summarizes the rest by count,
  and always reports project-wide regressions outside the scope. `--expand`
  lists the remaining statuses; `--geometry` adds raw item boxes.
- `--known-overhang REF` labels an accepted mechanical overhang. A clearance
  finding on the same reference is still reported as a regression.
- `--tokens` compares the focused text with the full lint text using the
  existing estimate.

Acceptance fixtures are in `tests/fixtures/review/` and exercised by
`tests/test_review.py`. The CT200h `6d8070c` review is recorded in
`VALIDATION.md`; it measures 71 focused tokens against 1,491 full-lint tokens
(4.8%).

```powershell
kicad-scene review before.json after.json --ref SW3 --known-overhang SW3 --tokens
kicad-scene review before.json after.json --changed --known-overhang SW3
```
