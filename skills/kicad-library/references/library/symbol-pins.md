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

## Inspection and acceptance
Compare every pin against the datasheet and footprint. Run native ERC and
symbol-to-footprint parity, and inspect the symbol at a readable scale.
Confirm that a stock symbol was reused where one exists. For geometric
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
