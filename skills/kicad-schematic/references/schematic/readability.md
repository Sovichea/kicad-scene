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
- Use direct wires within each functional subsystem. Prefer shared aligned rails and explicit junctions to repeated labels within that circuit. Between coherent subsystems on the same sheet, prefer descriptive local net labels when direct wiring would create long routes, awkward placement or crossings. A sheet need not be a single physical wire island. Use power symbols and purposeful interfaces; labels must not obscure how a local circuit works.
- Use functional groups, not arbitrary rows of parts. Reserve larger whitespace between groups; keep the internal arrangement compact.

### Same-sheet subsystem interfaces

Partition by electrical function, not by arbitrary placement or a desire
to evade wire-length checks. A power sheet, for example, may contain a
battery-charger block with its battery and sensing circuitry, a source
selection/power-mux block, and a voltage-regulation block. Draw each
block's local series/shunt/feedback topology directly. Join the blocks
with short stubs and matching scoped labels such as VBAT and SYS_PWR
where those names match the verified nets; use standard power symbols
for shared rails as appropriate. Arrange blocks for reading order,
not to maintain a continuous wire across the sheet. Do not insert
extra hierarchical sheets merely to permit this separation. Verify
all interface nets and label scope in the native netlist. Declare the
actual block memberships in the reference record: the native audit
checks fragmentation within each block, so valid inter-block labels
need no exception.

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

A free span over four grid intervals (5.08 mm) in a simple adjacent two-terminal connection is a review trigger: try closer placement or explain the actual geometry/readability reason. This is a schematic visual heuristic, not an electrical limit or universal maximum. Measure between actual pin endpoints (one to two intervals is 1.27 to 2.54 mm), not symbol origins. Inspect the longest simple local paths and multi-bend connections; count each drawn segment once and distinguish full paths from individual segments so splitting a long wire cannot hide it. Reject avoidable long runs and internal empty space even when ERC passes. Do not split a logical circuit into arbitrary blocks to evade review.

### Clearance and alignment

- On the 50 mil (1.27 mm) schematic placement grid, reserve at least one
  grid interval of clear space as the default between unrelated visible
  bodies, wires, pin graphics, fields, labels and power-symbol graphics.
  Measure nearest visible edges, not symbol origins. Increase to two or
  more intervals where fields, parallel wires, junctions or dense branches
  would otherwise look crowded. This is a drafting target, not an electrical
  clearance rule; intentional pin connections, junctions and associated
  symbol fields are not unrelated objects.
- Never route through an unrelated component body, pin text, field or
  power/ground glyph. Avoid unrelated wires tangent to symbol edges or
  crossing at pin endpoints, junctions or glyphs. If a wire crossing is
  necessary, follow the preferred wiring conventions below, away from these
  features; show junction dots only where nets actually connect.
- Treat `TERMINAL_BODY`, `TERMINAL_TERMINAL`, `TERMINAL_PIN`, `WIRE_TERMINAL` and `TERMINAL_BLOCK_BORDER` findings as composition defects; correct them before visual acceptance. The SVG report emits separate `clearanceWarnings` and the native audit emits `clearance_warnings` for near spacing below one grid, including wires near symbol bodies, fields and terminal graphics. Apply this across the entire circuit, even when a wire connects to the nearby component, shares its net, or feeds a parallel branch. Only an actual pin/terminal contact is exempt; never exempt an entire net or connected symbol. Move the branch or component to preserve visible clearance along the route, not only at its endpoints. Review them at block scale; intentional connections and visually justified close placement are not electrical clearance violations.
- Plan positions and routing corridors together. Move components, enlarge
  local whitespace and reroute before accepting crowded wiring; compactness
  is subordinate to readability. Recheck fields after each move.
- Align series passives and their associated power/ground symbols on the
  same pin axis where practical; use straight connections without small
  doglegs. Align equivalent parallel branches by component centers (for
  matching geometry), corresponding pin rows, common rail levels and ground
  symbol anchor heights. Align supply symbols above and ground below their
  branches. Center a shared power/ground symbol on its rail or branch group
  when this improves clarity and leaves room for junctions and other wiring.
- Prefer recognizable divider, decoupling and pull-resistor arrangements:
  a vertical divider with a straight midpoint branch to a parallel filter
  capacitor, aligned lower terminals/ground symbols where practical; separate
  CC pull-down resistors from USB data routing and from each other's glyphs.
  Preserve topology and use a justified alignment exception if needed for
  clearer wiring; do not add bends solely to enforce alignment.

### Preferred wire topology and junction style

Use horizontal and vertical wires for all ordinary schematic connections. The only diagonal exception is a short symmetric unjoined 45-degree TX/RX crossover of complementary serial signals. No diagonal fanout, branch transitions or general signal crossings. These are schematic drawing conventions, not PCB routing rules.

- **Connected four-direction branches:** prefer two distinct three-way
  T-junctions on a shared straight rail rather than a single four-way
  junction. Place the two junction dots close but visibly separate on the
  electrical grid (start with one or two 50 mil intervals where legible).
  Stagger opposite branch endpoints when this produces a clearer compact
  arrangement. Do not add a long rail or excessive whitespace merely to
  separate junctions.
- **TX/RX exchanging vertical order:** when the serial pin mapping requires a crossover, use a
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

**Authoring capability:** `Sheet.connect()` retains diagonal serialization for import/edit and intentional TX/RX crossovers. The readability report and independent native schematic audit reject every other diagonal. The accepted X consists of two opposite 45-degree segments with identical bounds, at most four 50 mil intervals per axis, matching complementary TX/RX or TXD/RXD net names (same qualifier), distinct electrical nets and no attachment at the crossing. Otherwise use orthogonal routing.

### Mandatory SVG-first block composition sequence

Retrieve exact catalog objects and native definitions once and reuse them. Render selected units with `renderLibraryObject` and build an independent SVG plan from the actual renderings at a common physical scale, including transformed pin endpoints. Inspect and revise placement, orientations, wiring, fields and frames visually before writing `Sheet` calls. Keep planning SVGs under ignored `outputs/`; no generic placeholders or speculative coordinate loops. See the public `AUTHORING.md` schematic section for the planning recipe. The SVG plan is temporary and does not establish connectivity or acceptance.

1. Retrieve the actual symbol units and transform their body, pin endpoints
   and text geometry to the proposed orientations. Start with the principal
   IC, connector or functional signal path.
2. Place direct local networks outward from their served pins. Align
   endpoints, stack dividers and parallel branches, and use the minimum
   practical free span. Move or rotate the symbol before introducing long
   extensions. Add inter-block connections only after internal geometry
   is satisfactory. Prefer one straight segment when endpoints align, then
   the simplest necessary elbow or branch; preserve the preferred junction
   and crossover conventions above. Keep visible series chains, shunt
   branches, shared rails, feedback loops and RF paths where they explain
   the circuit. Add a descriptive block title and useful engineering notes
   before accepting the block.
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
5. Arrange reviewed block plans on the sheet with intentional inter-block
   whitespace. Inspect the full sheet plan, then implement it with `Sheet`.
   Verify the authored SVG and local geometry reports against the plan;
   correct discrepancies before serializing. Render and inspect every native
   sheet, correct directly in native files, replot, reconcile compose inputs,
   independently reproduce, and pass full native audit and electrical checks.

### Reference designators and values

- Anchor fields to the actual visible body outline after rotation, not the library origin or a uniform offset applied to all symbols.
- For horizontal passives, place fields above or below the body; for vertical passives, place them beside the body. Exception: the Value of a horizontal rectangular resistor may be centered inside its own body when readable. Minor outline overlap is permitted: the nominal fit clearance has a 0.15 mm tolerance, measured using stroke-aware text bounds. Keep text clear of pins and other objects; do not shrink text or rearrange a readable circuit to satisfy microscopic clearance differences. Keep Reference outside; vertical resistors and other components have no such exception. For ICs, connectors, multi-unit symbols and asymmetric graphics, choose a clear nearby edge. Respect the visible LED arrows and other protruding graphics.
- Aim for a clear gap between the nearest text edge and body of approximately one text height or less when legible. Keep the pair compact, aligned, and unambiguously associated with its own symbol; avoid excessive line spacing. This is a visual heuristic, not a mandatory clearance.
- Keep text upright, clear of wires, pin labels, other fields, and block titles. Preserve consistent readable font sizes. Move fields or components instead of shrinking text.
- In the current optional authoring layer, electrical points use a 50 mil grid, while explicit fields may use a 12.5 mil grid. These are implementation capabilities, not requirements for other tools.

### Sheet composition

Choose A4 for small sheets and A3 when circuitry, labels or notes genuinely need more space. Do not stretch a small circuit to fill a page or shrink text to fit. Compose compact circuits first, then arrange them on the sheet with intentional inter-block whitespace. The root schematic should communicate system interfaces and hierarchy, not duplicate child circuitry.

### Functional block titles and engineering notes

- Every coherent functional block must have a short, descriptive title (e.g. `Battery sense`, `Reset`, `USB protection`). Use native schematic text, not only a README or an external review note. On any sheet with multiple functional blocks, every declared block must have its own fitted native rectangle (`stroke` type `dash`, `fill` type `none`) enclosing its circuit, title and notes. Leave whitespace between frames; never enclose another declared block's components. An entire single-purpose sheet may serve as one block without a redundant outer frame. Related subcircuits may share a frame only when they form one declared functional block, with clear subheadings.
- Include at least one useful, concise note per functional block: explain its behavior or purpose, an important design choice, default state, calculation/assumption, PCB implementation constraint, test method or pending verification, as applicable. Prefer one to three short lines near the circuit, not repetitive component lists or generic filler. For a larger IC group, a nearby integration-notes panel is appropriate. Do not invent facts to satisfy the note requirement; identify unresolved facts as pending.
- Place notes within the block or immediately alongside it, with a clear association, readable consistent text, and no intersections with symbols, fields, wires, borders or labels. Keep titles visually distinct from notes and symbol fields. Reserve space for notes rather than elongating the electrical paths to fill it.
- Record verified values and sources when a note asserts a non-obvious requirement. Preserve qualifiers such as provisional, tune, calibrate or verify. Notes do not substitute for design intent, datasheet review, ERC or validation. Schematic wire length is a drawing property; PCB trace length, impedance, loop area and placement requirements must be stated separately where relevant.
- Use `Sheet.block()` and `Sheet.note()` for reproducible block titles, boundaries and native annotations. Use `compositionReport()` to inspect block note coverage and simple local path lengths after completing the sheet. Report metrics are advisory; they exclude branched or terminal-bearing paths and do not replace visual review. For older checkouts without `note()`, use a supported native text operation or scoped non-electrical edit, preserving reproducibility and connectivity. Do not silently omit notes or pretend a title is a note. If no safe path is available, mark G2a pending.

### Reference pattern: Custom OBD2 dongle (G7)

The [Custom OBD2 dongle demo](../../../../demo/custom-obd2-dongle/README.md) contains seven native schematic sheets in its `source/` directory. Generate the project and inspect the actual sheet renders using the demo instructions. The examples below describe drawing conventions visible in those sheets, not validated circuit designs or mandatory geometry.

| Native sheet / group | Pattern to reproduce in other designs |
| --- | --- |
| `status-test.kicad_sch` / Reset | Draw the input, R29, SW2 and ground in one short horizontal chain. The note explains that SW2 pulls EN low through R29. Do not route the chain around an oversized frame or label each element. |
| `status-test.kicad_sch` / Status LED and boot strap | Use a visible LED/resistor path, explicit shared junction and short branch to the interface. Note active-low behavior and the boot function near the circuit. |
| `status-test.kicad_sch` / CC termination, USB protection and VBUS bypass | Use compact repeated resistor branches, a local ESD device and direct shunt branches, with scoped labels between separate groups. Notes explain device-role Rd, short PCB ESD stubs and VBUS bleed/bypass only. |
| `automotive-power.kicad_sch` / Battery sense and buck | Draw the resistor chain and shunt filter as visible topology. Draw input bypass, bootstrap, inductor, output capacitor and feedback as a recognizable regulator circuit. Preserve informative feedback paths, but compact avoidable gaps. Notes identify the sensing point/calibration and regulator operating mode. |
| `obd-can.kicad_sch` / CAN transceiver, standby and protection | Keep transceiver, bypass and protection recognizable; notes identify connector-side TVS placement, provisional chassis bond, reset defaults and checks. Use scoped interface labels rather than sheet-spanning wires. |
| `gnss.kicad_sch`, `tpms.kicad_sch` / receiver and RF paths | Preserve the visible matching chain and shunt elements; document initial tuning choices, antenna constraints and pending hardware tuning. |
| `esp32h2-ble.kicad_sch` / MCU and integration notes | Keep pin-local reset and supply bypass associated with the MCU, use labels for remote interfaces, and document strap states, antenna clearance and cross-sheet relationships. |
| `custom-obd2-dongle.kicad_sch` / root | Use hierarchical sheet symbols for system interfaces rather than drawing every peripheral on the root. |

The reference is not a pixel template or a blanket approval of every wire length. Some of its power and feedback paths are relatively long; keep the explanatory topology but shorten any avoidable spans in new designs. Do not copy part values, signal names or physical constraints into unrelated designs.

## Inspection and acceptance

1. Render every touched sheet using the actual authored positions, orientations, fields and connections. Prefer the installed KiCad version for native plotting; identify a scene-generated SVG as such when native plotting is unavailable.
2. Inspect at page scale and at circuit-block scale. Check that local topology is immediately recognizable, wire lengths are justified, fields sit close to their bodies, and no wire crosses unrelated bodies or obscures text. Check alignment, junctions, label orientation, block margins and spacing. Identify the longest simple local paths, try compaction for avoidable spans, and verify each block title and engineering note in the final render. Record reasons for retained long paths or label-based local exceptions.
   Reject overlapping pin names, crowded unrelated wire/body or wire/text
   clearances, wires through power glyphs, and avoidable misalignment or
   doglegs in passive and power/ground branches. Review the actual visible
   edges at block scale, not just electrical endpoints.
3. Run scene lint/zoom/suggest where supported. Compare geometry with the baseline and check for new defects. Geometry or wire-length metrics alone do not establish visual acceptance.
4. Independently verify native serialized connectivity against approved intent, including no-connect identities and hierarchy; run native KiCad load, ERC and netlist parity where available. Record unavailable or failed checks explicitly.
5. Include actual SVG renders inline in the review when supported, using a same-SVG raster preview if necessary. Provide source SVG and native-file links as supplementary evidence. Do not claim visual inspection of a render that was not actually viewed.

## Limits
Clean drawing does not prove circuit correctness. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)

## Blocking frame and label geometry

Every unfilled dashed functional frame, even a single-block sheet, must
enclose complete symbol bodies and associated visible fields. Maintain at
least half a 50 mil grid (0.635 mm) between the frame and visible geometry,
including pin text, fields, notes, terminals and wiring; prefer one grid.
Do not let a frame cross a symbol, wire or label. Separate functional blocks
with labels instead of wires crossing their frames. Label glyph/text must
remain clear of all wires, including its own net; connect at the electrical
anchor and route away from the text. Never overlap labels. The native audit
blocks these defects even when ERC passes. A directly attached straight
outward pin escape is legitimate; other nearby same-net routes still require
clearance.
