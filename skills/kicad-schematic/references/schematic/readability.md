# Readability

## Engineering practice
Align symbols, use functional flow and readable pin/field geometry; reduce
crossings where useful. Reuse the installed KiCad symbol for the exact device
before drawing a custom one. A custom IC symbol must keep datasheet pin names
and numbers visible, use the 100 mil pin grid, and preserve electrical types.
Do not collapse a multi-pin IC into an anonymous passive block. Footprints
follow the same reuse rule; custom footprint geometry is authored in
millimetres from the manufacturer drawing.

Choose A3 for sheets that need room for circuitry, labels or notes, and A4 for
smaller sheets with adequate space. Keep whitespace rather than shrinking the
drawing to fit. Use unfilled dashed boxes for functional blocks on child sheets
and native hierarchical sheet symbols on the root.

## Inspection and acceptance
Render every touched sheet with the installed KiCad version. Review the complete
page for layout and alignment before zooming into dense areas, then fix
overlaps, wires crossing text, inconsistent orientation and unnecessary gaps.
Run scene lint/zoom/suggest and native ERC; inspect rendering selectively. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Clean drawing does not prove circuit correctness. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
