# Current sensing

## Engineering practice
Use actual shunt force/sense geometry, differential balanced routing and appropriate common-mode/filter/protection; keep high-current copper out of sense voltage.

## Inspection and acceptance
Calculate shared resistance error and worst-case power, inspect Kelvin pad endpoints. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Low-side and high-side common-mode/fault conditions differ. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
