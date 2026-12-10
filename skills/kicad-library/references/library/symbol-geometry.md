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

### Corner margins and adjacent-side clearance

For every custom rectangular symbol unit, keep the centerline of the
outermost pin on each populated edge at least one full symbol pin-grid
interval (100 mil / 2.54 mm) from either body corner, measured along that
edge from the pin root. Never place a pin directly at a corner. This is a
minimum, not a sufficient text-clearance guarantee. Increase the margins
and body dimensions in grid increments until the actual rendered pin names,
physical numbers and strokes on adjacent sides do not overlap each other
or the body outline. In particular, reserve the inward extent of horizontal
side-pin names before placing top/bottom pin names near those corners.
Check opposing names and neighboring pins as well. Preserve font size and
pin identity; redistribute pins or split functional units if necessary.
Apply these checks to each unit and body style, including used rotations
and mirrors. Do not silently modify stock symbols; report stock defects
and justify any project-local replacement.

### Functional label typography

Use the [symbol pin naming rules](symbol-pins.md). Size the body from the
longest required pin labels on opposing sides, not from the pin count
alone. Put names inside the body and physical numbers outside for ordinary
custom rectangular IC symbols. Use a positive pin-name offset (for example
20 mil / 0.508 mm) and readable consistent type (start with 50 mil /
1.27 mm names and 40–50 mil numbers). These are custom-symbol starting
points, not global overrides of stock definitions. Enlarge the body or
split into meaningful units rather than shrinking text, truncating names
or letting opposite labels overlap. Leave space for pin number, name,
body edge and neighboring fields. Inspect the actual rendered symbols in
the schematic at normal reading scale.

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
