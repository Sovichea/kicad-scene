# Hierarchy

## Engineering practice
For multi-function boards, plan a root system overview and coherent child
sheets at electrical-intent review. Keep power, controller, interfaces and
other distinct functions in appropriate sheets; combine small related blocks
when that improves readability. Use a single sheet only for a genuinely small
coherent circuit, not because the authoring API is unfamiliar. Define child
ports and parent net identities explicitly; confirm scope and instance identity.

The root sheet is a system-level electrical interconnection diagram. Treat each
child sheet as a subsystem with named inputs, outputs and bidirectional ports.
Arrange related subsystems along signal flow (inputs left, outputs right where
appropriate). Connect inter-subsystem signals with actual root wires and explicit
branch junctions; do not replace the root diagram with disconnected sheet boxes
and matching labels. A single net name on a continuous wire is useful. Keep
root labels meaningful and use scalar ports or explicitly supported interfaces.
Common global supply rails and ground may be omitted from the root for clarity
when actual child power symbols/global nets establish the intended connectivity.
Show non-global, switched, isolated or otherwise informative power paths where
needed. Never globalize arbitrary signals to avoid routing. Verify all power
connections and drivers with ERC and the intended net partitions even when
no root power ports are drawn.

Use the installed public `composeHierarchy` helper and the project-local
`examples/schematic-composition/multi-sheet.mjs` example. The helper supports
one level of distinct child files. Explicit port directions, direct root wires,
fanout junctions and optional subsystem positions are supported; inspect the
root interconnect report and do not accept unresolved stubs or routing errors. Repeated and nested native hierarchies
require separate supported native-file workflows; do not claim that the JS
composer verifies them. The standalone ERC engine supports repeated instances.

## Inspection and acceptance
Inspect the root and every child SVG at readable scale. Run the native-file `lint`, strict `erc` and `netlist` on the complete root project, and compare all actual partitions to intent. Inspect scene index and native netlist across hierarchy. For geometric observations use targeted kicad-scene queries and native objects; electrical conclusions require the appropriate independent evidence.

## Limits
Proximity is not connectivity. Use exact component/interface specifications and fabrication constraints; record numerical requirements with source and applicability.

## References
- [C](https://docs.kicad.org/10.0/en/eeschema/eeschema.html)
