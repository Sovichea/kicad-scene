# power regions

## Engineering practice

Set source/load identities, mode-dependent branch currents, copper thickness and temperature, drop budgets and protected converter nodes. Use [intentional shaped power polygons](../../../kicad-layout/references/routing/power-polygons.md) with independent, nonuniform boundaries, suitable local expansions and legal necks. Do not enforce uniform polygon width or eliminate an electrically qualified constriction merely for appearance. Evaluate actual conducting geometry and preserve designer-owned topology. Check geometry and model DC loss, including shared trunks. Record ideal-ground or assumed load limitations. Use the PI and power skills for external transient and electrical verification. Current V6.1 is additive polygon synthesis and a provisional DC mesh, not a universal power-plane engine.

## Inspection and acceptance

Record the relevant intent, baseline, actual trial geometry, measured constraints and independent checks. Reject undeclared scope changes or missing required evidence; mark blocked cases explicitly.

## Limits

Project-specific engineering requirements and actual tool capabilities govern acceptance. This reference describes geometric workflow, not a normative electrical specification.

## References

- [Optimizer workflow](../../SKILL.md)
- [Agent Skills specification](https://agentskills.io/specification)
