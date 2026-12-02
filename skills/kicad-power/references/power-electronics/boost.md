# Boost

## Engineering practice
Identify switch-off commutation path through switch, rectifier and output capacitor; minimize its loop and keep high dv/dt copper away from feedback.

## Inspection and acceptance
Trace current in both switch states, inspect local output cap/return and model switching overshoot. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Do not apply buck hot-loop geometry unchanged to boost. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
