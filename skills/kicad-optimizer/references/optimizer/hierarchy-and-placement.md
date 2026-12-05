# hierarchy and placement

## Engineering practice

Use sheet-instance identity as the default placement grouping. Complete
the [manual mechanical placement gate](../../../kicad-layout/references/placement/mechanical.md):
all connectors and mounting holes require approved manual poses,
physical datums and mechanical keepouts. Keep them immutable. A fixed
flag is not proof of approval. Never move them for routing completion,
wirelength or congestion.

Distinguish engineer-constrained critical parts from flexible SMD parts.
Allow explicit bounded movement only in the intended region, reserve
pad escapes and prioritize function. Flexible pull resistors need not
crowd critical IC pins. Compare the unchanged control and authorized
poses using actual pad alignment and local route transactions. Preserve
original copper and prior connections; verify affected incident
connections according to scope. The historical V9 pose adapter is
separate; discover actual installed capabilities.

## Inspection and acceptance

Record the approved anchor manifest, intent, baseline, actual trial geometry, measured constraints and independent checks. Compare connector/mounting-hole poses and keepouts before accepting every candidate. Reject undeclared scope changes or missing required evidence; mark blocked cases explicitly.

## Limits

Project-specific engineering requirements and actual tool capabilities govern acceptance. This reference describes geometric workflow, not a normative electrical specification.

## References

- [Optimizer workflow](../../SKILL.md)
- [Agent Skills specification](https://agentskills.io/specification)
