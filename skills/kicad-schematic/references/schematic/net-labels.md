# Net labels

## Engineering practice
Use clear names, polarity, active-low notation and intentional local/global/hierarchical scope.

Draw the topology of each functional subsystem with direct wires first. Same-sheet interfaces between coherent subsystems are a preferred use of local net labels when they improve readability; they do not require an uninterrupted physical wire or a separate hierarchical sheet. Labels and hierarchical ports belong at real functional interfaces, remote IC signals, repeated supply domains or distant groups where an explicit wire would make the sheet harder to read. Use the narrowest correct scope and keep label stubs short. Do not label each pin of a resistor chain, divider, reset circuit, local filter or feedback network instead of drawing the circuit. A net name on a continuous wire is fine when it helps identify a test or interface node. A label-based break inside a functional circuit must have a concrete readability or topology reason; never use it to avoid moving a component or to reduce a wire-length metric. Power symbols may represent distributed rails and ground without drawing long return wires. See [readability](readability.md).

## Inspection and acceptance
Compare netlist, scene labels and scoped diff after rename. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Do not rename solely to silence parity. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
