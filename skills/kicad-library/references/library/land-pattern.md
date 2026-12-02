# Land pattern

## Engineering practice
Prefer the installed KiCad footprint when it matches the exact package,
pin count, pitch, body and assembly process. If no suitable stock footprint
exists, create a project-local footprint from the manufacturer land pattern.
Author footprint geometry in millimetres, keep pad numbers identical to the
symbol, and document the package drawing revision.

Do not invent a footprint by scaling a generic package. Verify pad size,
pitch, courtyard, paste and mask apertures, thermal pads and connector
mating geometry. For a stock footprint, check its library revision against
the chosen part rather than assuming the name is sufficient.

## Inspection and acceptance
Compare actual pad geometry to the package drawing and assembler limits. Run
native DRC, library lint and symbol-footprint parity. Confirm that a stock
footprint was reused where one exists, or that the custom footprint records
its source and revision. For geometric observations use targeted kicad-scene
queries and native objects; electrical conclusions require the appropriate
independent evidence.

## Limits
Body dimensions alone do not define pads. A stock footprint can target a
different process or package variant. Use exact component/interface
specifications and fabrication constraints; record numerical requirements
with source and applicability.

## References
- [KiCad footprint documentation](https://docs.kicad.org/10.0/en/pcbnew/pcbnew.html)
- [IPC-7351 land pattern guidance](https://www.ipc.org/)
- [Agent Skills specification](https://agentskills.io/specification)
