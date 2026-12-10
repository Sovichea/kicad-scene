# Symbol pins

## Engineering practice
Use the exact package pin map, electrical types, alternates and exposed-pad
requirements. Prefer a stock KiCad symbol whose pin names and numbers already
match the datasheet. When a custom symbol is unavoidable, place pins on the
100 mil grid, keep the datasheet names and numbers visible, assign the correct
electrical type, and mark no-connect or alternate functions explicitly.

Number every pin exactly as the footprint numbers its pads. Do not merge
distinct pins into an anonymous passive block, and do not hide pin numbers on
a multi-pin IC. If a manufacturer uses numeric and alphabetic pin names,
preserve both.

Apply the mandatory corner margin and rendered text clearance rules in
[symbol geometry](symbol-geometry.md) to every custom rectangular unit.
Pin count and grid compliance alone do not establish legibility.

### Functional names for multiplexed pins

A physical port identifier alone (such as PA00 or PC03) is not a sufficient
display name for a pin assigned a specific peripheral function in the
current design. For a project-local custom symbol, display both the
datasheet identity and the actual selected function, for example
`PA01 / SWCLK`, `PC00 / SPI_MOSI` or `PC03 / SPI_CS#` where the exact
device's pin-mux documentation and design intent support those assignments.
Use a concise consistent notation and preserve active-low polarity.
An unassigned or general-purpose GPIO may retain its port identifier.

For a reusable general-purpose library symbol, preserve the canonical
datasheet name and represent supported alternate functions using native
KiCad pin alternates where appropriate. Select the actual alternate in the
schematic when supported; otherwise use a project-local functional symbol
whose displayed name retains the original identity. Do not hard-code one
project's firmware mapping into a shared generic symbol. Do not enumerate
every possible mux function on the symbol face, guess functions from net
names, or rename physical pin numbers. For programmable pin functions,
verify the peripheral routing capability, package variant and intended
firmware assignment; distinguish a design-selected function from a fixed
silicon function. Preserve correct electrical types for the selected role.

Keep a compact mapping of physical pin number, datasheet pin name,
selected function, electrical type, and source/intent. The displayed
functional name must appear on the pin itself; adjacent net labels alone
do not satisfy this requirement. For named supply, clock, reset, RF and
dedicated interface pins, retain their meaningful datasheet names.
For multi-unit symbols, group by function and preserve the single physical
pin identity and correct unit assignment.

## Inspection and acceptance
Compare every pin against the datasheet and footprint. Run native ERC and
symbol-to-footprint parity, and inspect the symbol at a readable scale.
Check every assigned peripheral pin for a visible functional name and retained physical identity, compare selected functions with the verified mux map and schematic intent, and inspect every rendered unit for legibility. Confirm that a stock symbol was reused where one exists. For geometric
observations use targeted kicad-scene queries and native objects; electrical
conclusions require the appropriate independent evidence.

## Limits
A device family name is insufficient to establish pin compatibility. Stock
symbols can still have stale or simplified pin names; verify the exact
revision. Use exact component/interface specifications and fabrication
constraints; record numerical requirements with source and applicability.

## References
- [KiCad Eeschema documentation](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
- [KiCad symbol library format](https://dev-docs.kicad.org/en/file-formats/sexpr-symbol-lib/)
- [Agent Skills specification](https://agentskills.io/specification)
