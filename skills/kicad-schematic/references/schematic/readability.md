# Readability

## Engineering practice
Align symbols, use functional flow and readable pin/field geometry; reduce
crossings where useful. Reuse the installed KiCad symbol for the exact device
before drawing a custom one. A custom IC symbol must keep datasheet pin names
and numbers visible, use the 100 mil pin grid, and preserve electrical types.
Do not collapse a multi-pin IC into an anonymous passive block. Footprints
follow the same reuse rule; custom footprint geometry is authored in
millimetres from the manufacturer drawing.

## Inspection and acceptance
Run scene lint/zoom/suggest and native ERC; inspect rendering selectively. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Clean drawing does not prove circuit correctness. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
