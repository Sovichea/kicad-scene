# Netlist verification

## Engineering practice
Compare intended schematic connections with actual PCB pads and nets before/after edits.

## Inspection and acceptance
Run native parity, ERC, DRC and unconnected checks; inspect all categories. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Zero ordinary DRC violations does not imply parity. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
