# Reusable engineering knowledge

Skills teach methods and workflows. This index preserves investigated
engineering facts, calculations, candidate choices, failures and evidence
for reuse in related designs. It is not a library of approved circuits.

| Record | Applicable tasks | Evidence status |
| --- | --- | --- |
| [EFR32FG25 915 MHz FSK](efr32fg25-fsk-radio.md) | Sub-GHz radio, direct supply, decoupling, RF matching, LDO/ferrite budgets, oscillator selection, QFN mask web, SPI flash, connector placement, 3D models | Manufacturer references, design calculations, layout checks and native render model coverage. |
| [Passive ADC input filter](passive-adc-input-filter.md) | Divider loading, signal filtering, plane returns and branch replay | Circuit calculation and standalone KiCad project verification. |
| [LMR33630ADDA 24 V buck](lmr33630-dda-buck.md) | DDA switching converter, component screening, shaped power copper, thermal vias, feedback, reference layout and HSOP model | Datasheet, calculated estimates, historical netlist and verified native render model coverage. |
| [Uno linear regulator and USB layout](uno-linear-usb-layout.md) | LP2985, NCP1117, USB QFN, shield mechanical anchors, power polygon necks, footprint 3D models, silkscreen references | Manufacturer references, capacitor correction, mechanical findings, filled-copper measurements, DC PDN comparison, model coverage and populated-board label review. |
| [MB1381 reference layout and placement](mb1381-reference-layout.md) | Six-layer BGA escape, SDRAM termination topology, reference placement extraction, routing negotiation and quality benchmarks | Reproducible ODB++ placement extraction; historical routing reports; normalization and corpus integration pending. |
| [Protected external routing](external-routing-protection.md) | Fixed copper exchange, verified cleanup, reference pose adaptation | Native-verified six-layer Freerouting experiment; electrical qualification pending. |

| [G3 human layout review](g3-physical-layout-review.md) | Off-pad vias, solid exposed pads, ground via drops, silkscreen, pre-routing impedance and compact RF feeds | Manager review of a connected four-layer routing candidate; corrective design and automated enforcement pending. |

| [G4 fanout review](g4-fanout-review.md) | Dedicated ground vias, pad-normal escapes, orthogonal/45-degree geometry, centered thermal arrays | Manager review and measured geometric defect counts; board repair and stricter automated acceptance pending. |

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
  artifacts. Keep final design sources with their projects and store demo
  approval working records under ignored build outputs. Do not copy vendor documents without permission.
- Explicitly supersede stale or incorrect knowledge. New designs must
  satisfy their own [execution checklist](../../../kicad-scene/references/checklist.md)
  and human milestones. Knowledge reuse cannot bypass approval.

Record template: title, scope, sources/revisions, findings by evidence
class, equations/worked examples, reusable checks, limits/open issues,
underlying evidence links.
