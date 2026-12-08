# power regions

## Engineering practice

Set source/load identities, mode-dependent branch currents, copper thickness and temperature, drop budgets and protected converter nodes. Follow the [power copper policy](../../../kicad-layout/references/routing/power-polygons.md): prefer intentional shaped polygons where beneficial; retain adequately sized, reasonably uniform wide tracks in simple corridors. Use hybrid geometry when appropriate, and do not convert satisfactory tracks solely because they carry power. Prefer stable useful cross-section in open corridors and the widest practical pad connection; narrow only for an identifiable engineering purpose. Do not require globally uniform widths or eliminate necessary, electrically qualified constrictions merely for appearance. Do reject avoidable pinches and boundary oscillations even if electrically legal. Evaluate actual conducting geometry and preserve designer-owned topology. Check geometry and model DC loss, including shared trunks. Record ideal-ground or assumed load limitations. Use the PI and power skills for external transient and electrical verification. Current V6.1 is additive polygon synthesis and a provisional DC mesh, not a universal power-plane engine.

## Inspection and acceptance

For each significant local width minimum, inspect the actual authored and filled geometry, nearby obstacles, reserved signal/return corridors and downstream current. Compare a locally widened or simplified alternative when feasible. Centerline buffering, grid steps and Boolean clipping are candidate-generation techniques, not acceptance criteria. Prefer simpler horizontal/vertical/45-degree authored boundaries under the project angle policy, retaining exact native pad/clearance geometry. Assess voltage drop, current crowding, boundary complexity, occupied routing space and reference continuity together; do not maximize copper area indiscriminately. Record a concrete reason for each retained constriction. Roll back changes that compromise scope, connectivity, clearances or protected geometry.

Record the relevant intent, baseline, actual trial geometry, measured constraints and independent checks. Reject undeclared scope changes or missing required evidence; mark blocked cases explicitly.

## Limits

Project-specific engineering requirements and actual tool capabilities govern acceptance. This reference describes geometric workflow, not a normative electrical specification.

## References

- [Optimizer workflow](../../SKILL.md)
- [Agent Skills specification](https://agentskills.io/specification)
