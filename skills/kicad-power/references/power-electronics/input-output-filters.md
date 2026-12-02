# Input output filters

## Engineering practice
Design filters with source/load impedance, switching ripple, damping, startup and stability; keep dirty/clean routing apart.

## Inspection and acceptance
Evaluate conducted spectrum and impedance interaction, load transient and inrush. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Adding undamped LC can destabilize converter; simulation is not LISN compliance. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
