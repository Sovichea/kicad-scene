# Gate drive

## Engineering practice
Place driver near switching device, keep gate/source-return loop low inductance, use specified Kelvin source, gate resistance and bootstrap layout.

## Inspection and acceptance
Check gate overshoot, ringing, switching loss and false turn-on under realistic parasitics. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Faster gate edges may increase EMI and stress; gate resistance is a tradeoff. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
