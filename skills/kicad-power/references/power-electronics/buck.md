# Buck

## Engineering practice
Identify the discontinuous input commutation loop between local input capacitor and high/low-side switches; orient actual pins for compact loop, compact switch node and quiet feedback. Consult the exact device/package manufacturer layout before placement; use its critical relative placement, shaped power copper, return and thermal topology as the starting point. Document and qualify deviations; do not substitute generic trace routing or broad indiscriminate pours.

## Inspection and acceptance
Inspect pad/track/return geometry and evaluate ringing, ripple, thermal and stability with realistic models. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Inductor/output loop is not necessarily the primary high di/dt loop in a buck. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
