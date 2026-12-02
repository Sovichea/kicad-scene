# Feedback and compensation

## Engineering practice
Place feedback/compensation near control pins; sense specified output location and quiet reference, away from switching copper and inductor field.

## Inspection and acceptance
Model loop gain/phase, transient response and pickup; inspect sense route. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Feedback is not a generic power trace; compensation depends on converter and load. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
