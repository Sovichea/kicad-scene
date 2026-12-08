# Component selection

## Engineering practice
Select exact MPN and package using ratings, bias, aging, tolerance, temperature and procurement evidence. Before committing packages for a new PCB design, use the approved [project PCB technology baseline](../../../kicad-scene/references/pcb-baseline.md). Respect minimum and preferred passive sizes (state imperial/metric), assembly sides and process. If a smaller package is necessary, propose justified alternatives and obtain explicit exception approval. Do not select the smallest package merely to reduce board area.

## Inspection and acceptance
Compare effective values and operating margins at corners; check suffix and footprint. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
No universal derating percentage. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
