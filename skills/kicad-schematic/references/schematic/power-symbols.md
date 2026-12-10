# Power symbols

## Engineering practice
Use the stock `power:GND` and standard KiCad supply symbols, with instance values for named rails. Create a project-specific power symbol only when the stock symbol does not match the net. Use correct rail names and power flags only for actual power sources not recognized by ERC.

Place supply symbols above and ground symbols below the associated circuit
where practical. Align their connection anchors with the passive pin axis
for straight wiring; use common heights for equivalent parallel branches.
Reserve clearance around the full glyph and any visible value, not merely
its electrical anchor. Never let an unrelated wire pass through a power or
ground glyph. See [readability](readability.md) for spacing and alignment
rules and justified exceptions.

## Inspection and acceptance
Trace power drivers/sinks and run ERC. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Do not use flags to conceal undriven nets. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
