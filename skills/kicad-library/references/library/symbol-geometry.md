# Symbol geometry

## Engineering practice
Prefer the installed KiCad library symbol for the exact device. If a custom
symbol is genuinely required, use the KiCad 100 mil (2.54 mm) pin grid, 50 mil
or 100 mil pin lengths, functional groups and readable fields. Keep the body
outline and pin placement in mil-derived coordinates rather than arbitrary
millimetres. Name the symbol for its function and reference the exact MPN in
the value or description.

Show pin names and pin numbers for custom ICs and connectors unless a
documented stock-library convention (for example a two-pin resistor) hides
them. Do not replace named pins with anonymous `Passive` blocks. The
schematic must let a reviewer distinguish pin 1 from pin 8 and a power pin
from a signal pin without opening the datasheet.

## Inspection and acceptance
Check native symbol geometry, pin-pad parity, ERC and a selective schematic
render. Confirm that the symbol is the stock object or that the custom object
documents why no stock symbol was suitable. For geometric observations use
targeted kicad-scene queries and native objects; electrical conclusions
require the appropriate independent evidence.

## Limits
Stock autoplaced fields may be deliberate defaults. A clean symbol drawing
does not prove the pin map. Use exact component/interface specifications and
fabrication constraints; record numerical requirements with source and
applicability.

## References
- [KiCad Eeschema documentation](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
- [KiCad library conventions](https://docs.kicad.org/10.0/en/library_editor/library_editor.html)
- [Agent Skills specification](https://agentskills.io/specification)
