# hierarchy and placement

## Engineering practice

Use sheet-instance identity as the default placement grouping. Keep anchors locked, allow explicit bounded movement only within the intended region, reserve pad escapes and prioritize components according to function. Flexible pull resistors need not crowd critical IC pins. Use pad alignment and local trial routing. A proposed pose is not accepted until every incident connection is restored. The current V9 pose adapter supports explicitly listed flexible front-SMD poses, rejects plated/ground-bearing unsupported moves and has not accepted an actual component move on CT200h.

## Inspection and acceptance

Record the relevant intent, baseline, actual trial geometry, measured constraints and independent checks. Reject undeclared scope changes or missing required evidence; mark blocked cases explicitly.

## Limits

Project-specific engineering requirements and actual tool capabilities govern acceptance. This reference describes geometric workflow, not a normative electrical specification.

## References

- [Optimizer workflow](../../SKILL.md)
- [Agent Skills specification](https://agentskills.io/specification)
