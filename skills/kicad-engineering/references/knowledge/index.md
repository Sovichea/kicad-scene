# Reusable engineering knowledge

Skills teach methods and workflows. This index preserves investigated
engineering facts, calculations, candidate choices, failures and evidence
for reuse in related designs. It is not a library of approved circuits.

| Record | Applicable tasks | Evidence status |
| --- | --- | --- |
| [EFR32FG25 915 MHz FSK](efr32fg25-fsk-radio.md) | Sub-GHz radio, direct supply, decoupling, RF matching, LDO/ferrite budgets, oscillator selection, QFN land patterns, SPI flash, Micro-B mating datum | Source findings, calculated estimates, lifecycle corrections, verified native schematic reproduction and proposed connector geometry. |

## Reuse and contribution protocol

- Consult this index before electrical design and when selecting analogous
  components, topologies, footprints or routing constraints. Load only
  relevant records.
- Compare exact MPN, variant, source revision, operating mode, voltage,
  current, temperature, frequency, stackup and fabrication assumptions.
  Recalculate for the current design and independently verify applicability.
- Distinguish source-stated requirements, calculations, tool checks,
  measurements, simulations, proposed values and unresolved findings.
  Never convert a candidate or geometric check into hardware qualification.
- After substantive engineering investigation, record reusable findings,
  source title/revision/section/URL, equations with units and inputs,
  component decisions, rejected approaches, actual verification evidence,
  applicability limits and unresolved questions. Update the relevant
  record and index even if the design is blocked.
- Preserve immutable links to underlying project review, intent and
  artifacts. Keep full approval records and design-specific sources with
  their projects. Do not copy vendor documents without permission.
- Explicitly supersede stale or incorrect knowledge. New designs must
  satisfy their own [execution checklist](../../../kicad-scene/references/checklist.md)
  and human milestones. Knowledge reuse cannot bypass approval.

Record template: title, scope, sources/revisions, findings by evidence
class, equations/worked examples, reusable checks, limits/open issues,
underlying evidence links.
