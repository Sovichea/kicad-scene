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

### Native schematic drawing defaults

For new projects, use the standard KiCad schematic drawing setup: wire
thickness **6 mil (0.1524 mm)**, bus thickness **12 mil (0.3048 mm)**,
junction diameter **40 mil (1.016 mm)**. Store these values in
`.kicad_pro` under `schematic.drawing` (`default_wire_thickness`,
`default_bus_thickness`, `default_junction_size`, in mils). Use inherited
native wire/bus stroke width and junction diameter (`0`), not arbitrary
per-object overrides. Preserve the same ordinary schematic dimensions in
the Default net class (`wire_width: 6`, `bus_width: 12` in mils) when
writing native net settings, and inherit them in special classes unless a
deliberate visual exception is approved. These values are not PCB track
widths, clearances, or via dimensions.

Render the effective widths and junction diameter at actual symbol scale.
Do not thicken wires or shrink junctions to improve an SVG preview. For
existing projects preserve the owner's settings and explicit overrides
unless a change is approved. Where the standalone renderer cannot resolve
class-specific styling, disclose that limitation and prefer a native plot
for visual review. Check native project settings and object overrides at
M2 and preserve them through M6.

### Local spacing and wires

Treat the actual transformed symbol body, pin endpoints, pin text, and reference/value geometry as separate placement constraints. Align connected pin endpoints where feasible before routing. Avoid long straight wire runs, oversized loops, redundant bends and extensions that add no explanatory value.

As a starting visual preference (not an electrical or universal dimensional rule), try a free wire span of one to two 50 mil grid intervals between adjacent passive pin endpoints, then extend only as needed for clear junctions, pin escape, or readable fields. Larger symbols and multi-branch circuits may legitimately need more room. Compare total local wire length and block extents before and after refinement with unchanged symbol/text sizes. A reduction is beneficial only if circuit recognition and legibility remain intact; never exchange direct local wiring for labels merely to reduce length.

### Preferred wire topology and junction style

Use horizontal and vertical wires for normal local connections, with short
intentional 45-degree segments when they clarify a junction or signal
crossover. These are schematic drawing conventions, not PCB routing rules.

- **Connected four-direction branches:** prefer two distinct three-way
  T-junctions on a shared straight rail rather than a single four-way
  junction. Place the two junction dots close but visibly separate on the
  electrical grid (start with one or two 50 mil intervals where legible).
  Stagger opposite branch endpoints when this produces a clearer compact
  arrangement. Do not add a long rail or excessive whitespace merely to
  separate junctions.
- **Aligned opposite branches:** when keeping the symbols on a common axis
  improves composition (for example a pull-up resistor above a capacitor),
  use short opposed 45-degree transitions near the shared rail to reach
  two distinct T-junctions. Preserve straight vertical runs adjacent to
  symbol pins. Prefer the simpler staggered orthogonal form when alignment
  is not important.
- **Two signals exchanging vertical order:** when the logical pin mapping
  requires a crossover (for example TX to RX in both directions), use a
  compact symmetric X formed by two short 45-degree segments between
  horizontal runs. Keep both crossing wires continuous through the
  intersection: no junction, common endpoint, pin, label attachment or
  artificial segment split at the crossing. Keep junction dots and other
  wires away from the X. Do not join the two nets or change pin assignments
  just to avoid a necessary schematic crossing.
- Avoid ambiguous four-way intersections, unnecessary diagonal runs,
  zigzags, and multiple close crossings. An intentional connected four-way
  junction is a justified exception if separate T-junctions genuinely make
  the drawing worse. Every connected branch must have the correct native
  junction dot; unconnected crossings must have none.
- Use actual net identities and native connectivity, not the apparent
  shape alone. In a TX/RX example, endpoint names identify pin roles; do
  not introduce conflicting net labels merely to reproduce the illustration.

See [preferred wiring examples](wiring-conventions.svg) for the three
canonical visual forms. Inspect the actual rendered block against these
examples and independently verify its native netlist.

**Authoring capability:** the current `packages/authoring/schematic.mjs`
`Sheet.connect()` rejects diagonal segments; its point-on-segment and
crossing logic is also orthogonal-only. Do not bypass that validator or
pretend that diagonal authoring is supported. Use a verified native
authoring/editing path if available, with actual rendering, ERC and
netlist parity; otherwise use compact orthogonal equivalents (staggered
T-junctions and an unjoined orthogonal crossover) and disclose the style
fallback. This visual preference alone is not a milestone blocker.
Diagonal support requires explicit geometry/serialization/connectivity
tests, including a crossing without a junction and a diagonal branch
with a junction.

### Mandatory block composition sequence

1. Retrieve the actual symbol units and transform their body, pin endpoints
   and text geometry to the proposed orientations. Start with the principal
   IC, connector or functional signal path.
2. Place direct local networks outward from their served pins. Align
   endpoints, stack dividers and parallel branches, and use the minimum
   practical free span. Move or rotate the symbol before introducing long
   extensions. Add inter-block connections only after internal geometry
   is satisfactory.
3. Render the actual block SVG at a readable scale. Check body-to-body
   distances, wire spans relative to the bodies, field association and
   empty space inside loops. A wire much longer than nearby symbol bodies
   is a cue to test a more compact placement, not an automatic universal
   limit. Justify retained long spans by the topology or real geometry.
4. If the block looks stretched, create and inspect a compact alternative
   at identical symbol and text scale; compare the block extents and wire
   geometry. Retain the clearer arrangement, not merely the shortest
   total wire length. Do not enlarge the page, shrink fields or substitute
   per-pin labels to conceal poor geometry.
5. Only after passing the actual visual and connectivity checks, accept
   the block and advance. Arrange accepted blocks on the sheet with
   intentional inter-block whitespace, then recheck the full sheet.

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
