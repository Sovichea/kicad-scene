# Readability

## Engineering practice

Reuse the installed KiCad symbol for the exact device before drawing a custom one. A custom IC symbol must keep datasheet pin names and numbers visible, use the 100 mil pin grid, and preserve electrical types. Do not collapse a multi-pin IC into an anonymous passive block. Footprints follow the same reuse rule; custom footprint geometry is authored in millimetres from the manufacturer drawing.

For a custom MCU or other multiplexed-pin IC, show the selected functional
role alongside the datasheet port identity on the pin itself (for example
a verified PA01 / SWCLK), not merely on a nearby net label. Follow
[functional pin naming](../../../kicad-library/references/library/symbol-pins.md)
and size the body to keep the names legible. General-purpose unused or
unassigned GPIOs may retain their canonical identifiers.

### Compose recognizable circuits

- Draw signal flow predominantly left to right and power flow from supply above toward ground below, unless a particular topology or symbol geometry warrants a different arrangement.
- Place regulator capacitors alongside input/output pins; align parallel capacitor branches. Stack divider and pull resistors vertically. Place oscillators, reset networks, termination and feedback near the pins they serve.
- Use direct wires for local connections. Prefer shared aligned rails and explicit junctions to repeated labels. Use power symbols and purposeful interfaces; labels must not obscure how a local circuit works.
- Use functional groups, not arbitrary rows of parts. Reserve larger whitespace between groups; keep the internal arrangement compact.

### Local spacing and wires

Treat the actual transformed symbol body, pin endpoints, pin text, and reference/value geometry as separate placement constraints. Align connected pin endpoints where feasible before routing. Avoid long straight wire runs, oversized loops, redundant bends and extensions that add no explanatory value.

As a starting visual preference (not an electrical or universal dimensional rule), try a free wire span of one to two 50 mil grid intervals between adjacent passive pin endpoints, then extend only as needed for clear junctions, pin escape, or readable fields. Larger symbols and multi-branch circuits may legitimately need more room. Compare total local wire length and block extents before and after refinement with unchanged symbol/text sizes. A reduction is beneficial only if circuit recognition and legibility remain intact; never exchange direct local wiring for labels merely to reduce length.

### Reference designators and values

- Anchor fields to the actual visible body outline after rotation, not the library origin or a uniform offset applied to all symbols.
- For horizontal passives, place fields above or below the body; for vertical passives, place them beside the body. For ICs, connectors, multi-unit symbols and asymmetric graphics, choose a clear nearby edge. Respect the visible LED arrows and other protruding graphics.
- Aim for a clear gap between the nearest text edge and body of approximately one text height or less when legible. Keep the pair compact, aligned, and unambiguously associated with its own symbol; avoid excessive line spacing. This is a visual heuristic, not a mandatory clearance.
- Keep text upright, clear of wires, pin labels, other fields, and block titles. Preserve consistent readable font sizes. Move fields or components instead of shrinking text.
- In the current optional authoring layer, electrical points use a 50 mil grid, while explicit fields may use a 12.5 mil grid. These are implementation capabilities, not requirements for other tools.

### Sheet composition

Choose A3 for sheets that need room for circuitry, labels or notes, and A4 for smaller sheets with adequate space. Do not stretch a small circuit to fill a page or shrink text to fit. Use unfilled dashed boxes for functional blocks on child sheets where useful and native hierarchical sheet symbols on the root.

## Inspection and acceptance

1. Render every touched sheet using the actual authored positions, orientations, fields and connections. Prefer the installed KiCad version for native plotting; identify a scene-generated SVG as such when native plotting is unavailable.
2. Inspect at page scale and at circuit-block scale. Check that local topology is immediately recognizable, wire lengths are justified, fields sit close to their bodies, and no wire crosses unrelated bodies or obscures text. Check alignment, junctions, label orientation, block margins and spacing.
3. Run scene lint/zoom/suggest where supported. Compare geometry with the baseline and check for new defects. Geometry or wire-length metrics alone do not establish visual acceptance.
4. Independently verify native serialized connectivity against approved intent, including no-connect identities and hierarchy; run native KiCad load, ERC and netlist parity where available. Record unavailable or failed checks explicitly.
5. Include actual SVG renders inline in the review when supported, using a same-SVG raster preview if necessary. Provide source SVG and native-file links as supplementary evidence. Do not claim visual inspection of a render that was not actually viewed.

## Limits
Clean drawing does not prove circuit correctness. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
