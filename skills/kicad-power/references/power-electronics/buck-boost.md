# Buck boost

## Engineering practice
For the actual inverting or noninverting topology, map current paths for each operating mode, including transitions between buck/boost; cluster switches and relevant capacitors.

## Inspection and acceptance
Validate startup, mode changes, stress/ripple and high di/dt loops in each mode. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
One layout rule cannot cover all buck-boost topologies. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
