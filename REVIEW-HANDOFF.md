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
