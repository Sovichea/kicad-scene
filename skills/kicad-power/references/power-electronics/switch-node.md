# Switch node

## Engineering practice
Limit high dv/dt copper consistent with current and heat constraints; avoid routing sensitive signals underneath/near it, follow required plane keepouts.

## Inspection and acceptance
Inspect actual copper area and coupling paths; evaluate parasitic capacitance, ringing and thermal performance. Use actual native geometry and relevant kicad-scene observations where applicable. Record numerical limits, inputs and evidence type.

## Limits
Removing reference copper can harm unrelated signals; do not do so indiscriminately. Exact device, product standard and process requirements take precedence.

## References and tool guidance
- [ADI AN-136 nonisolated power layout](https://www.analog.com/en/resources/app-notes/an-136.html)
- [ADI hot-loop parasitics](https://www.analog.com/en/resources/analog-dialogue/raqs/raq-issue-207.html)
